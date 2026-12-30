import logging

from flask import flash, jsonify, render_template, session

from auth.auth import login_required
from models.controlgate import get_dashboard_data, get_dashboard_metrics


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


@login_required
def dashboard_metrics():
    organization_id = session.get("organization_id")
    if not organization_id:
        return jsonify({"error": "Organización no disponible."}), 403
    try:
        metrics = get_dashboard_metrics(organization_id, session.get("site_id"))
    except Exception:
        logging.exception("Error actualizando las métricas del dashboard")
        return jsonify({"error": "No fue posible actualizar las métricas."}), 503
    return jsonify(metrics)
