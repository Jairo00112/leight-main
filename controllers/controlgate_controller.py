import csv
from functools import wraps
from io import BytesIO, StringIO
import logging

from flask import (
    abort, jsonify, make_response, render_template, request, session,
)
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from models.controlgate import (
    get_occupancy,
    lookup_person,
    process_scan,
    quick_exit,
)


ACCESS_ROLES = ("ADMIN", "SUPERVISOR", "GUARD")


def _api_required(roles=None):
    def decorator(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            if not session.get("operator_id") or not session.get("organization_id"):
                return jsonify({"error": "Autenticación requerida."}), 401
            if roles and session.get("role") not in roles:
                return jsonify({"error": "No tiene permisos para esta operación."}), 403
            return function(*args, **kwargs)
        return wrapped
    return decorator


@_api_required()
def lookup_person_api():
    doc_number = request.args.get("doc", "").strip()
    if not doc_number:
        return jsonify({"error": "El parámetro doc es obligatorio."}), 400
    try:
        person = lookup_person(session["organization_id"], doc_number)
        if not person:
            return jsonify({"found": False})
        return jsonify({"found": True, **person})
    except Exception:
        logging.exception("Error consultando persona para autocompletado")
        return jsonify({"error": "No fue posible consultar la persona."}), 503


@_api_required(ACCESS_ROLES)
def access_scan_api():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": "El cuerpo de la solicitud debe ser un objeto JSON."}), 400
    code = str(data.get("code", "")).strip()
    direction = str(data.get("direction", "")).upper()
    door_id = data.get("door_id")
    if not code or direction not in ("IN", "OUT"):
        return jsonify({"error": "Se requieren code y direction (IN u OUT)."}), 400
    try:
        door_id = int(door_id)
    except (TypeError, ValueError):
        return jsonify({"error": "door_id debe ser un entero."}), 400

    try:
        result, status = process_scan(
            session["organization_id"], session["operator_id"],
            session.get("site_id"), session.get("door_id"),
            code, door_id, direction,
        )
        return jsonify(result), status
    except Exception:
        logging.exception("Error al procesar el escaneo de acceso")
        return jsonify({"error": "No fue posible registrar el evento de acceso."}), 503


@_api_required(ACCESS_ROLES)
def quick_exit_api(person_id):
    try:
        exited = quick_exit(
            session["organization_id"], session["operator_id"],
            session.get("site_id"), session.get("door_id"), person_id,
        )
        if not exited:
            return jsonify({"error": "La persona no está dentro o no hay una puerta activa."}), 409
        return jsonify({"success": True, "person_id": person_id})
    except Exception:
        logging.exception("Error al registrar salida rápida")
        return jsonify({"error": "No fue posible registrar la salida."}), 503


def evacuacion():
    if not session.get("operator_id") or not session.get("organization_id"):
        abort(401)
    try:
        occupancy = get_occupancy(
            session["organization_id"], session.get("site_id")
        )
    except Exception:
        logging.exception("Error consultando ocupación en vivo")
        abort(503)
    return render_template("evacuacion.html", occupancy=occupancy)


@_api_required()
def occupancy_csv():
    try:
        occupancy = get_occupancy(
            session["organization_id"], session.get("site_id")
        )
    except Exception:
        logging.exception("Error exportando ocupación a CSV")
        return jsonify({"error": "No fue posible exportar la ocupación."}), 503

    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["Sede", "Nombre", "Tipo de documento", "Documento",
         "Tipo de persona", "Empresa", "Hora de ingreso"]
    )
    for row in occupancy:
        writer.writerow([
            row.get("site_name", ""), row["full_name"], row["doc_type"],
            row["doc_number"], row["person_type"], row["company_name"] or "",
            row["last_entry_time"],
        ])
    response = make_response("\ufeff" + output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = (
        'attachment; filename="ocupacion_actual.csv"'
    )
    return response


@_api_required()
def occupancy_pdf():
    try:
        occupancy = get_occupancy(
            session["organization_id"], session.get("site_id")
        )
    except Exception:
        logging.exception("Error exportando ocupación a PDF")
        return jsonify({"error": "No fue posible exportar la ocupación."}), 503

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=landscape(A4), title="Ocupación actual"
    )
    data = [["Nombre", "Documento", "Tipo", "Empresa", "Ingreso"]]
    data.extend([
        [
            row["full_name"],
            "{} {}".format(row["doc_type"], row["doc_number"]),
            row["person_type"],
            row["company_name"] or "",
            str(row["last_entry_time"]),
        ]
        for row in occupancy
    ])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#3A506B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    document.build([
        Paragraph("Evacuación / Ocupación en Vivo (SG-SST)",
                  getSampleStyleSheet()["Title"]),
        table,
    ])
    buffer.seek(0)
    response = make_response(buffer.read())
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = (
        'attachment; filename="ocupacion_actual.pdf"'
    )
    return response
