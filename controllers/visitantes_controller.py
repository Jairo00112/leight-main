import base64
from io import BytesIO
import logging
import re

import qrcode
from flask import (
    abort, flash, redirect, render_template, request, send_file, session, url_for,
)

from auth.auth import login_required, permiso_requerido
from auth.permissions import (
    CAMBIAR_ESTADO_VISITANTES, CREAR_VISITANTES, EDITAR_VISITANTES, VER_VISITANTES,
)
from models.controlgate import (
    get_active_credential,
    get_person,
    list_people,
    lookup_person,
    register_person,
    toggle_person_status,
    update_person,
)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@login_required
@permiso_requerido(VER_VISITANTES)
def listar_visitantes():
    if not session.get("organization_id"):
        abort(401)
    estado = request.args.get("estado", "activo")
    if estado not in ("", "activo", "inactivo"):
        flash("Seleccione un estado válido.", "warning")
        estado = "activo"
    buscar = request.args.get("buscar", "").strip()
    try:
        visitantes = list_people(session["organization_id"], estado, buscar)
    except Exception:
        logging.exception("Error cargando personas de la organización")
        flash("Error al cargar la lista de personas.", "danger")
        visitantes = []
    return render_template(
        "visitantes/listar.html", visitantes=visitantes,
        estado_seleccionado=estado, buscar=buscar,
    )


@login_required
@permiso_requerido(VER_VISITANTES)
def buscar_visitante():
    doc_number = request.args.get("doc", request.args.get("identificacion", "")).strip()
    if not doc_number:
        return {"found": False}
    try:
        person = lookup_person(session["organization_id"], doc_number)
        if not person:
            return {"found": False}
        return {"found": True, **person}
    except Exception:
        logging.exception("Error consultando persona para autocompletado")
        abort(503)


@login_required
@permiso_requerido(VER_VISITANTES)
def descargar_qr_credencial(codigo):
    try:
        credential = get_active_credential(session["organization_id"], codigo)
    except Exception:
        logging.exception("Error consultando la credencial QR")
        abort(503)
    if not credential:
        abort(404)

    image = qrcode.make(credential["credential_code"])
    output = BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return send_file(
        output, mimetype="image/png", as_attachment=True,
        download_name="credencial-visitante.png",
    )


@login_required
@permiso_requerido(CREAR_VISITANTES)
def agregar_visitante():
    form_data = {
        "doc_type": request.form.get("doc_type", "CC").strip(),
        "doc_number": request.form.get("identificacion", "").strip(),
        "full_name": request.form.get("nombre", "").strip(),
        "phone": request.form.get("telefono", "").strip(),
        "email": request.form.get("email", "").strip(),
        "company_name": request.form.get("empresa", "").strip(),
        "person_type": request.form.get("person_type", "OCCASIONAL_VISITOR").strip(),
        "item_type": request.form.get("item_type", "").strip(),
        "brand_model": request.form.get("brand_model", "").strip(),
        "serial_number": request.form.get("serial_number", "").strip(),
        "generate_credential": request.form.get("generar_credencial") == "si",
    }

    qr_image = None
    credential_code = None
    if request.method == "POST":
        if request.form.get("consentimiento") != "on":
            flash("El consentimiento informado es obligatorio.", "warning")
        elif not all((
            form_data["doc_number"], form_data["full_name"],
            form_data["doc_type"] in ("CC", "CE", "TI", "PASSPORT", "NIT"),
            form_data["person_type"] in (
                "EMPLOYEE", "CONTRACTOR", "FREQUENT_VISITOR", "OCCASIONAL_VISITOR",
            ),
        )) or (
            len(form_data["doc_number"]) > 30
            or len(form_data["full_name"]) > 150
            or len(form_data["phone"]) > 30
            or len(form_data["email"]) > 150
            or (form_data["email"] and not EMAIL_PATTERN.fullmatch(form_data["email"]))
            or len(form_data["company_name"]) > 150
            or len(form_data["item_type"]) > 80
            or len(form_data["brand_model"]) > 100
            or len(form_data["serial_number"]) > 100
        ):
            flash("Verifique los datos obligatorios del registro.", "warning")
        else:
            try:
                _, credential_code = register_person(
                    form_data, session["organization_id"], session["operator_id"],
                    request.remote_addr,
                )
                if credential_code:
                    image = qrcode.make(credential_code)
                    output = BytesIO()
                    image.save(output, format="PNG")
                    qr_image = base64.b64encode(output.getvalue()).decode("ascii")
                flash("Persona registrada y consentimiento guardado.", "success")
            except Exception:
                logging.exception("Error registrando persona y consentimiento")
                flash("No fue posible guardar el registro. Verifique los datos.", "danger")

    return render_template(
        "visitantes/agregar.html", form_data=form_data,
        qr_image=qr_image, credential_code=credential_code,
    )


@login_required
@permiso_requerido(EDITAR_VISITANTES)
def editar_visitante(id):
    if request.method == "POST":
        data = {
            "doc_type": request.form.get("doc_type", "").strip(),
            "doc_number": request.form.get("identificacion", "").strip(),
            "full_name": request.form.get("nombre", "").strip(),
            "phone": request.form.get("telefono", "").strip(),
            "email": request.form.get("email", "").strip(),
            "company_name": request.form.get("empresa", "").strip(),
        }
        if (data["doc_type"] not in ("CC", "CE", "TI", "PASSPORT", "NIT")
                or not data["doc_number"] or len(data["doc_number"]) > 30
                or not data["full_name"] or len(data["full_name"]) > 150
                or len(data["phone"]) > 30 or len(data["email"]) > 150
                or (data["email"] and not EMAIL_PATTERN.fullmatch(data["email"]))
                or len(data["company_name"]) > 150):
            flash("Verifique el tipo de documento, identificación y nombre.", "warning")
            try:
                visitante = get_person(session["organization_id"], id)
            except Exception:
                logging.exception("Error consultando persona para edición")
                abort(503)
            if not visitante:
                abort(404)
            visitante.update({
                "doc_type": data["doc_type"],
                "identificacion": data["doc_number"],
                "nombre": data["full_name"],
                "telefono": data["phone"],
                "email": data["email"],
                "empresa": data["company_name"],
            })
            return render_template("visitantes/editar.html", visitante=visitante), 400
        try:
            if update_person(session["organization_id"], id, data):
                flash("Persona actualizada exitosamente.", "success")
            else:
                flash("Persona no encontrada.", "warning")
            return redirect(url_for("listar_visitantes"))
        except Exception:
            logging.exception("Error actualizando persona")
            flash("No fue posible actualizar la persona.", "danger")

    try:
        visitante = get_person(session["organization_id"], id)
    except Exception:
        logging.exception("Error consultando persona para edición")
        abort(503)
    if not visitante:
        abort(404)
    return render_template("visitantes/editar.html", visitante=visitante)


@login_required
@permiso_requerido(CAMBIAR_ESTADO_VISITANTES)
def cambiar_estado_visitante(id):
    try:
        changed = toggle_person_status(session["organization_id"], id)
    except Exception:
        logging.exception("Error cambiando estado de la persona")
        flash("No fue posible cambiar el estado.", "danger")
        return redirect(url_for("listar_visitantes"))
    flash(
        "Estado actualizado." if changed else "Persona no encontrada o bloqueada.",
        "success" if changed else "warning",
    )
    return redirect(url_for("listar_visitantes"))
