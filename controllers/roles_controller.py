import logging

from flask import flash, render_template, session

from auth.auth import login_required, permiso_requerido
from auth.permissions import GESTIONAR_ROLES
from models.database import Database


ROLE_DESCRIPTIONS = {
    "ADMIN": "Administración completa de la organización.",
    "SUPERVISOR": "Consulta de accesos, alertas y reportes.",
    "HOST": "Registro y actualización de personas en la sede asignada.",
    "GUARD": "Registro de entradas y salidas en la puerta asignada.",
}


@login_required
@permiso_requerido(GESTIONAR_ROLES)
def listar_roles():
    conn = Database().conectar()
    if not conn:
        flash("Error de conexión a la base de datos.", "danger")
        return render_template("roles/listar.html", roles=[])
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT role AS nombre, COUNT(*) AS total_usuarios
               FROM operators
               WHERE organization_id = %s
               GROUP BY role""",
            (session["organization_id"],),
        )
        counts = {row["nombre"]: row["total_usuarios"] for row in cursor.fetchall()}
        roles = [
            {
                "nombre": role,
                "descripcion": ROLE_DESCRIPTIONS[role],
                "total_usuarios": counts.get(role, 0),
            }
            for role in ROLE_DESCRIPTIONS
        ]
        return render_template("roles/listar.html", roles=roles)
    except Exception:
        logging.exception("Error cargando roles v2")
        flash("No fue posible consultar los roles.", "danger")
        return render_template("roles/listar.html", roles=[])
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()
