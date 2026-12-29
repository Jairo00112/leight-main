import logging

from flask import flash, render_template, session

from auth.auth import login_required
from models.controlgate import get_dashboard_data


@login_required
def dashboard():
    stats = {
        "inside_count": 0,
        "entries_today": 0,
        "denied_today": 0,
        "people_inside": [],
        "doors": [],
    }
    try:
        stats = get_dashboard_data(
            session["organization_id"], session.get("site_id"),
            session.get("door_id"),
        )
    except Exception:
        logging.exception("Error cargando el dashboard de ControlGate v2")
        flash("No fue posible consultar los datos actuales de la sede.", "danger")
    return render_template("dashboard.html", estadisticas=stats)
