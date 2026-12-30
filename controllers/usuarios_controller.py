import logging
import re

from flask import flash, render_template, request, redirect, url_for, session

from auth.auth import login_required, permiso_requerido
from auth.permissions import (
    VER_USUARIOS, CREAR_USUARIOS, EDITAR_USUARIOS, CAMBIAR_ESTADO_USUARIOS,
)
from models.database import Database


ROLES_V2 = ("ADMIN", "SUPERVISOR", "HOST", "GUARD")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _load_assignment_options(cursor, organization_id):
    cursor.execute(
        """SELECT id, name FROM sites
           WHERE organization_id = %s AND is_active = 1 ORDER BY name""",
        (organization_id,),
    )
    sites = cursor.fetchall()
    cursor.execute(
        """SELECT dz.id, dz.name, dz.site_id, s.name AS site_name
           FROM doors_zones dz JOIN sites s ON s.id = dz.site_id
           WHERE s.organization_id = %s AND s.is_active = 1 AND dz.is_active = 1
           ORDER BY s.name, dz.name""",
        (organization_id,),
    )
    return sites, cursor.fetchall()


def _validated_assignment(cursor, organization_id, role, site_value, door_value):
    site_id = int(site_value) if site_value else None
    door_id = int(door_value) if door_value else None
    if site_id is not None:
        cursor.execute(
            "SELECT id FROM sites WHERE id = %s AND organization_id = %s AND is_active = 1",
            (site_id, organization_id),
        )
        if cursor.fetchone() is None:
            raise ValueError("La sede seleccionada no pertenece a la organización.")
    if door_id is not None:
        cursor.execute(
            """SELECT id FROM doors_zones
               WHERE id = %s AND site_id = %s AND is_active = 1""",
            (door_id, site_id),
        )
        if site_id is None or cursor.fetchone() is None:
            raise ValueError("La puerta debe pertenecer a la sede seleccionada.")
    if role != "ADMIN" and site_id is None:
        raise ValueError("Asigne una sede a los operadores que no son ADMIN.")
    if role == "GUARD" and door_id is None:
        raise ValueError("Asigne una puerta al operador GUARD.")
    if role != "GUARD":
        door_id = None
    return site_id, door_id


@login_required
@permiso_requerido(VER_USUARIOS)
def listar_usuarios():
    buscar = request.args.get("buscar", "").strip()
    rol = request.args.get("rol", "").strip()
    estado = request.args.get("estado", "").strip()
    if rol and rol not in ROLES_V2:
        flash("Seleccione un rol válido.", "warning")
        rol = ""
    if estado not in ("", "activo", "inactivo"):
        flash("Seleccione un estado válido.", "warning")
        estado = ""

    conn = Database().conectar()
    if not conn:
        flash("Error de conexión a la base de datos.", "danger")
        return render_template(
            "usuarios/listar.html", usuarios=[], roles=ROLES_V2,
            buscar=buscar, rol_seleccionado=rol, estado_seleccionado=estado,
        )
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        query = """SELECT id, full_name AS nombre, email AS correo, role AS rol_nombre,
                          IF(is_active = 1, 'activo', 'inactivo') AS estado,
                          created_at AS fecha_creacion
                   FROM operators WHERE organization_id = %s"""
        params = [session["organization_id"]]
        if rol:
            query += " AND role = %s"
            params.append(rol)
        if estado:
            query += " AND is_active = %s"
            params.append(1 if estado == "activo" else 0)
        if buscar:
            query += " AND (full_name LIKE %s OR email LIKE %s)"
            pattern = "%" + buscar + "%"
            params.extend((pattern, pattern))
        query += " ORDER BY id"
        cursor.execute(query, tuple(params))
        usuarios = cursor.fetchall()
        return render_template(
            "usuarios/listar.html", usuarios=usuarios, roles=ROLES_V2,
            buscar=buscar, rol_seleccionado=rol, estado_seleccionado=estado,
        )
    except Exception:
        logging.exception("Error listando operadores MySQL v2")
        flash("Error al cargar los operadores.", "danger")
        return render_template(
            "usuarios/listar.html", usuarios=[], roles=ROLES_V2,
            buscar=buscar, rol_seleccionado=rol, estado_seleccionado=estado,
        )
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


@login_required
@permiso_requerido(CREAR_USUARIOS)
def agregar_usuario():
    conn = Database().conectar()
    if not conn:
        flash("Error de conexión a la base de datos.", "danger")
        return redirect(url_for("listar_usuarios"))
    cursor = None
    sites = []
    doors = []
    try:
        cursor = conn.cursor(dictionary=True)
        sites, doors = _load_assignment_options(cursor, session["organization_id"])
        if request.method == "POST":
            name = request.form.get("nombre", "").strip()
            email = request.form.get("correo", "").strip().lower()
            password = request.form.get("contrasena", "")
            role = request.form.get("rol_id", "")
            estado = request.form.get("estado", "activo")
            active = estado == "activo"
            if (not name or len(name) > 150 or not EMAIL_PATTERN.fullmatch(email)
                    or len(email) > 150 or role not in ROLES_V2
                    or estado not in ("activo", "inactivo") or len(password) < 12):
                flash(
                    "Verifique nombre, correo, rol y estado. La contraseña debe tener al menos 12 caracteres.",
                    "warning",
                )
                return render_template(
                    "usuarios/agregar.html", roles=ROLES_V2, sites=sites, doors=doors
                )
            site_id, door_id = _validated_assignment(
                cursor, session["organization_id"], role,
                request.form.get("assigned_site_id"),
                request.form.get("assigned_door_id"),
            )
            cursor.execute(
                """INSERT INTO operators
                   (organization_id, assigned_site_id, assigned_door_id,
                    full_name, email, password_hash, role, is_active)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    session["organization_id"], site_id, door_id, name, email,
                    Database.hash_contrasena(password), role, int(active),
                ),
            )
            conn.commit()
            flash("Operador creado exitosamente.", "success")
            return redirect(url_for("listar_usuarios"))
        return render_template(
            "usuarios/agregar.html", roles=ROLES_V2, sites=sites, doors=doors
        )
    except ValueError as error:
        conn.rollback()
        flash(str(error), "warning")
        return render_template(
            "usuarios/agregar.html", roles=ROLES_V2, sites=sites, doors=doors
        )
    except Exception:
        conn.rollback()
        logging.exception("Error creando operador MySQL v2")
        flash("No fue posible crear el operador; verifique que el correo no exista.", "danger")
        return redirect(url_for("agregar_usuario"))
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


@login_required
@permiso_requerido(EDITAR_USUARIOS)
def editar_usuario(id):
    conn = Database().conectar()
    if not conn:
        flash("Error de conexión a la base de datos.", "danger")
        return redirect(url_for("listar_usuarios"))
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        org_id = session["organization_id"]
        cursor.execute(
            """SELECT id, assigned_site_id, assigned_door_id, full_name AS nombre,
                      email AS correo, role AS rol_id,
                      IF(is_active = 1, 'activo', 'inactivo') AS estado
               FROM operators WHERE id = %s AND organization_id = %s""",
            (id, org_id),
        )
        usuario = cursor.fetchone()
        if not usuario:
            flash("Operador no encontrado.", "warning")
            return redirect(url_for("listar_usuarios"))
        sites, doors = _load_assignment_options(cursor, org_id)

        if request.method == "POST":
            name = request.form.get("nombre", "").strip()
            email = request.form.get("correo", "").strip().lower()
            role = request.form.get("rol_id", "")
            estado = request.form.get("estado", "activo")
            active = estado == "activo"
            password = request.form.get("contrasena", "")
            if (not name or len(name) > 150 or not EMAIL_PATTERN.fullmatch(email)
                    or len(email) > 150 or role not in ROLES_V2
                    or estado not in ("activo", "inactivo")):
                flash("Verifique el nombre, correo, rol y estado.", "warning")
                return render_template(
                    "usuarios/editar.html", usuario=usuario, roles=ROLES_V2,
                    sites=sites, doors=doors,
                )
            if request.form.get("cambiar_contrasena") and len(password) < 12:
                flash("La nueva contraseña debe tener al menos 12 caracteres.", "warning")
                return render_template(
                    "usuarios/editar.html", usuario=usuario, roles=ROLES_V2,
                    sites=sites, doors=doors,
                )
            site_id, door_id = _validated_assignment(
                cursor, org_id, role, request.form.get("assigned_site_id"),
                request.form.get("assigned_door_id"),
            )
            if id == session["operator_id"] and (role != "ADMIN" or not active):
                flash("No puedes desactivar ni quitar el rol ADMIN de tu propia cuenta.", "warning")
                return redirect(url_for("editar_usuario", id=id))
            cursor.execute(
                """SELECT COUNT(*) AS total FROM operators
                   WHERE organization_id = %s AND role = 'ADMIN' AND is_active = 1
                     AND id <> %s""",
                (org_id, id),
            )
            other_admins = cursor.fetchone()["total"]
            if usuario["rol_id"] == "ADMIN" and usuario["estado"] == "activo" \
                    and (role != "ADMIN" or not active) and other_admins == 0:
                flash("La organización debe conservar al menos un administrador activo.", "warning")
                return redirect(url_for("editar_usuario", id=id))

            values = [site_id, door_id, name, email, role, int(active)]
            password_sql = ""
            if request.form.get("cambiar_contrasena"):
                password_sql = ", password_hash = %s"
                values.append(Database.hash_contrasena(password))
            values.extend((id, org_id))
            cursor.execute(
                """UPDATE operators SET assigned_site_id = %s, assigned_door_id = %s,
                          full_name = %s, email = %s, role = %s, is_active = %s""" +
                password_sql + " WHERE id = %s AND organization_id = %s",
                tuple(values),
            )
            conn.commit()
            flash("Operador actualizado exitosamente.", "success")
            return redirect(url_for("listar_usuarios"))
        return render_template(
            "usuarios/editar.html", usuario=usuario, roles=ROLES_V2,
            sites=sites, doors=doors,
        )
    except ValueError as error:
        conn.rollback()
        flash(str(error), "warning")
        return redirect(url_for("editar_usuario", id=id))
    except Exception:
        conn.rollback()
        logging.exception("Error actualizando operador MySQL v2")
        flash("No fue posible actualizar el operador.", "danger")
        return redirect(url_for("listar_usuarios"))
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


@login_required
@permiso_requerido(CAMBIAR_ESTADO_USUARIOS)
def cambiar_estado_usuario(id):
    if id == session["operator_id"]:
        flash("No puedes desactivar tu propia cuenta.", "warning")
        return redirect(url_for("listar_usuarios"))
    conn = Database().conectar()
    if not conn:
        flash("Error de conexión a la base de datos.", "danger")
        return redirect(url_for("listar_usuarios"))
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        org_id = session["organization_id"]
        cursor.execute(
            """SELECT role, is_active FROM operators
               WHERE id = %s AND organization_id = %s""",
            (id, org_id),
        )
        operator = cursor.fetchone()
        if not operator:
            flash("Operador no encontrado.", "warning")
            return redirect(url_for("listar_usuarios"))
        if operator["role"] == "ADMIN" and operator["is_active"]:
            cursor.execute(
                """SELECT COUNT(*) AS total FROM operators
                   WHERE organization_id = %s AND role = 'ADMIN' AND is_active = 1""",
                (org_id,),
            )
            if cursor.fetchone()["total"] <= 1:
                flash("La organización debe conservar al menos un administrador activo.", "warning")
                return redirect(url_for("listar_usuarios"))
        cursor.execute(
            """UPDATE operators SET is_active = NOT is_active
               WHERE id = %s AND organization_id = %s""",
            (id, org_id),
        )
        conn.commit()
        flash("Estado del operador actualizado.", "success")
    except Exception:
        conn.rollback()
        logging.exception("Error cambiando estado del operador MySQL v2")
        flash("No fue posible cambiar el estado del operador.", "danger")
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()
    return redirect(url_for("listar_usuarios"))
