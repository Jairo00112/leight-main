import logging

from flask import flash, render_template, request, redirect, url_for, session

from auth.auth import login_required, permiso_requerido
from auth.permissions import VER_ALERTAS, CREAR_ALERTAS, ELIMINAR_ALERTAS
from models.controlgate import (
    create_alert,
    delete_alert,
    list_alerts,
    list_people,
)
from utils.db_utils import get_mysql_connection
from utils.time_utils import parse_date_input


@login_required
@permiso_requerido(VER_ALERTAS)
def listar_alertas():
    nivel = request.args.get("nivel", "").strip()
    fecha_desde = request.args.get("fecha_desde", "").strip()
    fecha_hasta = request.args.get("fecha_hasta", "").strip()
    if nivel not in ("", "alto", "medio", "bajo"):
        flash("Seleccione un nivel de alerta válido.", "warning")
        nivel = ""
    severity = {"alto": "HIGH", "medio": "MEDIUM", "bajo": "LOW"}.get(nivel)
    try:
        start_date = parse_date_input(fecha_desde) if fecha_desde else None
        end_date = parse_date_input(fecha_hasta) if fecha_hasta else None
        if start_date and end_date and end_date < start_date:
            raise ValueError("La fecha final debe ser igual o posterior a la inicial.")
        fecha_desde = start_date.isoformat() if start_date else ""
        fecha_hasta = end_date.isoformat() if end_date else ""
        alertas, estadisticas = list_alerts(
            session["organization_id"], severity,
            start_date, end_date,
        )
    except ValueError as error:
        flash(str(error), "warning")
        alertas, estadisticas = [], {}
        fecha_desde = ""
        fecha_hasta = ""
    except Exception:
        logging.exception("Error cargando alertas de MySQL v2")
        flash("Error al cargar las alertas.", "danger")
        alertas, estadisticas = [], {}
    return render_template(
        "alertas/listar.html",
        alertas=alertas,
        estadisticas=estadisticas,
        nivel_seleccionado=nivel,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )


@login_required
@permiso_requerido(CREAR_ALERTAS)
def crear_alerta():
    if request.method == "POST":
        description = request.form.get("descripcion", "").strip()
        severity = request.form.get("nivel", "").upper()
        person_id = request.form.get("visitante_id") or None
        if (not description or len(description) > 255
                or severity not in ("HIGH", "MEDIUM", "LOW")):
            flash("Verifique la descripción y el nivel de la alerta.", "warning")
            return redirect(url_for("crear_alerta"))
        try:
            create_alert(
                session["organization_id"], description, severity,
                session["operator_id"], int(person_id) if person_id else None,
            )
        except (TypeError, ValueError):
            flash("La persona seleccionada no es válida.", "warning")
            return redirect(url_for("crear_alerta"))
        except Exception:
            logging.exception("Error creando alerta en MySQL v2")
            flash("No fue posible guardar la alerta.", "danger")
            return redirect(url_for("crear_alerta"))
        flash("Alerta creada exitosamente.", "success")
        return redirect(url_for("listar_alertas"))

    try:
        visitantes = list_people(session["organization_id"], "activo", "")
    except Exception:
        logging.exception("Error cargando personas para la alerta")
        flash("No fue posible cargar las personas.", "danger")
        visitantes = []
    return render_template("alertas/crear.html", visitantes=visitantes)


@login_required
@permiso_requerido(ELIMINAR_ALERTAS)
def eliminar_alerta(id):
    try:
        deleted = delete_alert(session["organization_id"], id)
    except Exception:
        logging.exception("Error eliminando alerta de MySQL v2")
        flash("No fue posible eliminar la alerta.", "danger")
        return redirect(url_for("listar_alertas"))
    flash(
        "Alerta eliminada." if deleted else "Alerta no encontrada.",
        "success" if deleted else "warning",
    )
    return redirect(url_for("listar_alertas"))


def crear_alerta_automatica(descripcion, nivel="medio", usuario_id=None,
                            visitante_id=None):
    severity = {"alto": "HIGH", "medio": "MEDIUM", "bajo": "LOW"}.get(
        str(nivel or "").lower()
    )
    if not descripcion or not severity or not usuario_id:
        logging.error("No se creó alerta automática: faltan datos válidos de v2.")
        return False
    conn = None
    cursor = None
    try:
        conn = get_mysql_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT organization_id FROM operators WHERE id = %s AND is_active = 1",
            (usuario_id,),
        )
        operator = cursor.fetchone()
        if not operator:
            logging.error("No se creó alerta automática: operador v2 no encontrado.")
            return False
        create_alert(
            operator["organization_id"], descripcion, severity,
            usuario_id, visitante_id,
        )
        return True
    except Exception:
        logging.exception("Error creando alerta automática en MySQL v2")
        return False
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()
