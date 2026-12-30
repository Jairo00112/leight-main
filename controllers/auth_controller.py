import logging

from flask import flash, redirect, render_template, request, session, url_for
from auth.auth import (
    esta_bloqueado,
    registrar_intento_login,
    resetear_intentos_login,
)
from models.database import Database
from models.controlgate import get_operator_by_email


def login():
    if request.method == "POST":
        email = request.form.get("correo", "").strip()
        password = request.form.get("contrasena", "")
        if not email or not password:
            flash("Ingrese su correo electrónico y contraseña.", "warning")
            return render_template("login.html"), 400
        client_ip = request.remote_addr or "unknown"

        if esta_bloqueado(client_ip):
            flash("Demasiados intentos fallidos. Espere 15 minutos.", "danger")
            return render_template("login.html")

        try:
            operator = get_operator_by_email(email)
            password_matches = bool(
                operator
                and Database.verificar_contrasena(
                    password, operator["password_hash"]
                )
            )
        except Exception:
            logging.exception("No fue posible autenticar el operador")
            flash("Error de conexión con el servidor.", "danger")
            return render_template("login.html"), 503

        if not password_matches:
            registrar_intento_login(client_ip)
            flash("Credenciales incorrectas.", "danger")
            return render_template("login.html")

        resetear_intentos_login(client_ip)
        session.clear()
        session["operator_id"] = operator["id"]
        session["usuario_id"] = operator["id"]
        session["organization_id"] = operator["organization_id"]
        session["site_id"] = operator["assigned_site_id"]
        session["door_id"] = operator["assigned_door_id"]
        session["role"] = operator["role"]
        session["usuario_nombre"] = operator["full_name"]
        session["operator_email"] = operator["email"]
        session["usuario_rol"] = operator["role"]
        session["organization_name"] = operator["organization_name"]
        session["organization_logo_url"] = operator["logo_url"]
        session["organization_primary_color"] = operator["primary_color"]
        if request.form.get("recordar"):
            session.permanent = True

        flash("Bienvenido, {}".format(operator["full_name"]), "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html")


def logout():
    session.clear()
    flash("Sesión cerrada exitosamente.", "info")
    return redirect(url_for("login"))
