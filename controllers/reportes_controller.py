import csv
import io
import logging

from flask import (
    flash, render_template, request, redirect, url_for, session, send_file,
)

from auth.auth import login_required, permiso_requerido
from auth.permissions import VER_REPORTES, GENERAR_REPORTES, EXPORTAR_REPORTES
from models.controlgate import (
    get_access_report_statistics,
    get_general_report_statistics,
    get_report_access_events,
)
from utils.pdf_utils import generar_pdf_reporte
from utils.time_utils import app_now, parse_date_input


def _report_period():
    params = session.get("reporte_params")
    if not isinstance(params, dict) or params.get("tipo") not in ("diario", "mensual"):
        return None
    try:
        start = parse_date_input(params["fecha_inicio"])
        end = parse_date_input(
            params.get("fecha_fin") or params["fecha_inicio"]
        )
    except (KeyError, TypeError, ValueError):
        return None
    if params["tipo"] == "diario":
        end = start
    elif end < start or (end - start).days > 30:
        return None
    return params["tipo"], start, end


@login_required
@permiso_requerido(GENERAR_REPORTES)
def generar_reporte():
    if request.method == "POST":
        tipo = request.form.get("tipo", "")
        fecha_inicio = request.form.get("fecha_inicio", "")
        fecha_fin = request.form.get("fecha_fin") or fecha_inicio
        formato = request.form.get("formato", "html")
        if tipo not in ("diario", "mensual") or formato not in ("html", "csv", "pdf"):
            flash("Seleccione un tipo y formato de reporte válidos.", "warning")
            return redirect(url_for("generar_reporte"))
        try:
            start = parse_date_input(fecha_inicio)
            end = start if tipo == "diario" else parse_date_input(fecha_fin)
        except ValueError as error:
            flash(str(error), "warning")
            return redirect(url_for("generar_reporte"))
        if tipo == "diario":
            end = start
        elif end < start or (end - start).days > 30:
            flash("El rango debe ser válido y no puede superar 31 días.", "warning")
            return redirect(url_for("generar_reporte"))

        session["reporte_params"] = {
            "tipo": tipo,
            "fecha_inicio": start.isoformat(),
            "fecha_fin": end.isoformat(),
        }
        if formato == "csv":
            return redirect(url_for("exportar_reporte_csv"))
        if formato == "pdf":
            return redirect(url_for("exportar_reporte_pdf"))
        return redirect(url_for("ver_reporte"))

    today = app_now().strftime("%Y-%m-%d")
    first_day = app_now().replace(day=1).strftime("%Y-%m-%d")
    return render_template(
        "reportes/generar.html", hoy=today, primer_dia_mes=first_day
    )


@login_required
@permiso_requerido(VER_REPORTES)
def ver_reporte():
    period = _report_period()
    if not period:
        flash("Configure nuevamente los parámetros del reporte.", "warning")
        return redirect(url_for("generar_reporte"))
    tipo, start, end = period
    try:
        accesses = get_report_access_events(
            session["organization_id"], session.get("site_id"), start, end
        )
        statistics = get_access_report_statistics(
            session["organization_id"], session.get("site_id"), start, end
        )
    except Exception:
        logging.exception("Error generando reporte de MySQL v2")
        flash("No fue posible generar el reporte.", "danger")
        return redirect(url_for("generar_reporte"))
    return render_template(
        "reportes/ver.html",
        accesos=accesses,
        estadisticas=statistics,
        tipo=tipo,
        fecha_inicio=start.isoformat(),
        fecha_fin=end.isoformat(),
        now=app_now(),
    )


def _load_export_rows():
    period = _report_period()
    if not period:
        return None
    _, start, end = period
    accesses = get_report_access_events(
        session["organization_id"], session.get("site_id"), start, end
    )
    return period, accesses


@login_required
@permiso_requerido(EXPORTAR_REPORTES)
def exportar_reporte_csv():
    try:
        report = _load_export_rows()
    except Exception:
        logging.exception("Error exportando CSV desde MySQL v2")
        flash("No fue posible exportar el reporte.", "danger")
        return redirect(url_for("generar_reporte"))
    if not report:
        flash("Configure nuevamente los parámetros del reporte.", "warning")
        return redirect(url_for("generar_reporte"))
    (tipo, start, end), accesses = report
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Fecha/Hora", "Visitante", "Identificación", "Empresa",
        "Tipo", "Autorizado", "Operador", "Resultado", "Motivo",
    ])
    for event in accesses:
        writer.writerow([
            event["fecha_hora"].strftime("%Y-%m-%d %H:%M:%S"),
            event["visitante"] or "N/A",
            event["identificacion"] or "N/A",
            event["empresa"] or "N/A",
            event["tipo"].capitalize(),
            "Sí" if event["autorizado"] else "No",
            event["guardia"] or "Sistema",
            event["result"],
            event["reason"] or "",
        ])
    filename = "reporte_accesos_{}_{}_{}.csv".format(
        tipo, start.isoformat(), end.isoformat()
    )
    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        download_name=filename,
        as_attachment=True,
        mimetype="text/csv",
    )


@login_required
@permiso_requerido(EXPORTAR_REPORTES)
def exportar_reporte_pdf():
    try:
        report = _load_export_rows()
    except Exception:
        logging.exception("Error exportando PDF desde MySQL v2")
        flash("No fue posible exportar el reporte.", "danger")
        return redirect(url_for("generar_reporte"))
    if not report:
        flash("Configure nuevamente los parámetros del reporte.", "warning")
        return redirect(url_for("generar_reporte"))
    (tipo, start, end), accesses = report
    try:
        pdf_content = generar_pdf_reporte(
            accesses, tipo, start.isoformat(), end.isoformat(),
            "Reporte de Accesos - {}".format(tipo.capitalize()),
        )
    except Exception:
        logging.exception("Error generando PDF del reporte")
        flash("No fue posible generar el archivo PDF.", "danger")
        return redirect(url_for("generar_reporte"))
    return send_file(
        io.BytesIO(pdf_content),
        download_name="reporte_accesos_{}_{}_{}.pdf".format(
            tipo, start.isoformat(), end.isoformat()
        ),
        as_attachment=True,
        mimetype="application/pdf",
    )


@login_required
@permiso_requerido(VER_REPORTES)
def reporte_estadisticas():
    try:
        statistics, accesses_by_day, frequent_visitors = get_general_report_statistics(
            session["organization_id"], session.get("site_id")
        )
    except Exception:
        logging.exception("Error consultando estadísticas de MySQL v2")
        flash("No fue posible cargar las estadísticas.", "danger")
        return render_template(
            "reportes/estadisticas.html", estadisticas={},
            accesos_7_dias=[], visitantes_frecuentes=[],
        )
    return render_template(
        "reportes/estadisticas.html",
        estadisticas=statistics,
        accesos_7_dias=accesses_by_day,
        visitantes_frecuentes=frequent_visitors,
    )
