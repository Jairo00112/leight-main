import logging

from flask import flash, render_template, request, redirect, url_for, session

from auth.auth import login_required, permiso_requerido
from auth.permissions import CONTROL_ACCESO, VER_REGISTRO_ACCESOS
from models.controlgate import (
    get_dashboard_data,
    list_access_events,
    process_scan,
    quick_exit,
)
from utils.time_utils import parse_date_input


@login_required
@permiso_requerido(CONTROL_ACCESO)
def control_acceso():
    try:
        stats = get_dashboard_data(
            session["organization_id"], session.get("site_id"),
            session.get("door_id"),
        )
    except Exception:
        logging.exception("Error cargando puertas disponibles para registrar acceso")
        flash("No fue posible consultar las puertas activas.", "danger")
        return render_template("acceso/control.html", doors=[])

    doors = stats["doors"]
    if request.method == "POST":
        code = request.form.get("codigo", "").strip()
        direction = {"entrada": "IN", "salida": "OUT"}.get(
            request.form.get("tipo", "")
        )
        door_id = session.get("door_id") or request.form.get("door_id")
        try:
            door_id = int(door_id)
        except (TypeError, ValueError):
            flash("Seleccione una puerta válida.", "warning")
            return render_template("acceso/control.html", doors=doors), 400
        if not code or not direction:
            flash("Ingrese el código y el tipo de movimiento.", "warning")
            return render_template("acceso/control.html", doors=doors), 400

        try:
            result, status = process_scan(
                session["organization_id"], session["operator_id"],
                session.get("site_id"), session.get("door_id"),
                code, door_id, direction,
            )
        except Exception:
            logging.exception("Error procesando acceso en MySQL v2")
            flash("No fue posible registrar el acceso.", "danger")
        else:
            if status >= 400:
                flash(result.get("reason") or "Puerta no válida.", "warning")
            elif result["approved"]:
                flash(
                    "Acceso registrado para {}.".format(result["person"]),
                    "success",
                )
            else:
                flash(
                    "Acceso denegado: {}".format(result.get("reason") or result["result"]),
                    "warning",
                )
        return redirect(url_for("control_acceso"))

    return render_template("acceso/control.html", doors=doors)


@login_required
@permiso_requerido(CONTROL_ACCESO)
def registrar_salida_rapida(visitante_id):
    try:
        exited = quick_exit(
            session["organization_id"], session["operator_id"],
            session.get("site_id"), session.get("door_id"), visitante_id,
        )
    except Exception:
        logging.exception("Error registrando salida rápida en MySQL v2")
        flash("No fue posible registrar la salida.", "danger")
        return redirect(url_for("dashboard"))
    if exited:
        flash("Salida registrada con la hora del servidor.", "success")
    else:
        flash("La persona ya no figura dentro o no hay una puerta activa.", "warning")
    return redirect(url_for("dashboard"))


@login_required
@permiso_requerido(VER_REGISTRO_ACCESOS)
def listar_accesos():
    fecha_desde = request.args.get("fecha_desde", "").strip()
    fecha_hasta = request.args.get("fecha_hasta", "").strip()
    tipo = request.args.get("tipo", "")
    autorizado = request.args.get("autorizado", "")
    if tipo not in ("", "entrada", "salida"):
        flash("Seleccione un tipo de movimiento válido.", "warning")
        tipo = ""
    if autorizado not in ("", "si", "no"):
        flash("Seleccione un valor válido para el filtro de autorización.", "warning")
        autorizado = ""
    direction = {"entrada": "IN", "salida": "OUT"}.get(tipo)
    approved = {"si": "yes", "no": "no"}.get(autorizado)

    try:
        start_date = parse_date_input(fecha_desde) if fecha_desde else None
        end_date = parse_date_input(fecha_hasta) if fecha_hasta else None
        if start_date and end_date and end_date < start_date:
            raise ValueError("La fecha final debe ser igual o posterior a la inicial.")
        fecha_desde = start_date.isoformat() if start_date else ""
        fecha_hasta = end_date.isoformat() if end_date else ""
        accesos = list_access_events(
            session["organization_id"], session.get("site_id"),
            start_date, end_date, direction, approved,
        )
    except ValueError as error:
        flash(str(error), "warning")
        accesos = []
        fecha_desde = ""
        fecha_hasta = ""
    except Exception:
        logging.exception("Error cargando historial de accesos de MySQL v2")
        flash("Error al cargar el historial de accesos.", "danger")
        accesos = []

    return render_template(
        "acceso/listar.html",
        accesos=accesos,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        tipo_seleccionado=tipo,
        autorizado_seleccionado=autorizado,
    )
