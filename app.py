from flask import Flask, abort, jsonify, render_template, request, session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from auth.auth import obtener_usuario_actual
from controllers import (
    auth_controller, dashboard_controller, visitantes_controller, 
    acceso_controller, usuarios_controller, alertas_controller, 
    reportes_controller, roles_controller
)
from controllers import controlgate_controller
import os
import secrets
import config

app = Flask(__name__)
app.config.from_object(config)
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["100 per minute"],
)
limiter.init_app(app)

# Context processor para inyectar usuario actual en todas las plantillas
@app.context_processor
def inject_user():
    return {
        'usuario_actual': obtener_usuario_actual(),
        'csrf_token': csrf_token,
        'company_name': session.get('organization_name', config.COMPANY_NAME),
        'organization_name': session.get('organization_name'),
        'company_logo_url': session.get('organization_logo_url', config.COMPANY_LOGO_URL),
        'company_primary_color': session.get(
            'organization_primary_color', config.COMPANY_PRIMARY_COLOR
        ),
    }


def csrf_token():
    token = session.get('_csrf_token')
    if token is None:
        token = secrets.token_urlsafe(32)
        session['_csrf_token'] = token
    return token


@app.before_request
def protect_post_requests():
    if request.method == 'POST':
        submitted_token = (
            request.form.get('csrf_token', '')
            or request.headers.get('X-CSRFToken', '')
            or request.headers.get('X-CSRF-Token', '')
        )
        expected_token = session.get('_csrf_token', '')
        if not expected_token or not secrets.compare_digest(submitted_token, expected_token):
            if request.is_json:
                return jsonify({'error': 'Token CSRF inválido o ausente.'}), 400
            abort(400, description='Token CSRF inválido o ausente.')


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault(
        "Referrer-Policy", "strict-origin-when-cross-origin"
    )
    return response


@app.errorhandler(429)
def limite_de_solicitudes_excedido(error):
    if request.path.startswith("/api/"):
        response = jsonify({
            "error": "Demasiadas solicitudes. Inténtalo de nuevo más tarde."
        })
    else:
        response = app.make_response(
            "Demasiadas solicitudes. Inténtalo de nuevo más tarde."
        )
    response.status_code = 429
    retry_after = error.get_response().headers.get("Retry-After")
    if retry_after:
        response.headers["Retry-After"] = retry_after
    return response


# Nota: no forzamos session.permanent aquí para no sobrescribir la preferencia del usuario

# ==================== RUTAS DE AUTENTICACIÓN ====================
app.add_url_rule('/', view_func=auth_controller.login, methods=['GET', 'POST'])
app.add_url_rule(
    '/login',
    view_func=limiter.limit("8 per minute")(auth_controller.login),
    endpoint='login_limited',
    methods=['GET', 'POST'],
)
app.add_url_rule('/logout', view_func=auth_controller.logout, methods=['POST'])

# ==================== RUTAS DEL DASHBOARD ====================
app.add_url_rule('/dashboard', view_func=dashboard_controller.dashboard)
app.add_url_rule(
    '/api/dashboard/metrics',
    view_func=dashboard_controller.dashboard_metrics,
    endpoint='dashboard_metrics',
    methods=['GET'],
)
app.add_url_rule('/evacuacion', view_func=controlgate_controller.evacuacion)
app.add_url_rule(
    '/api/people/lookup',
    view_func=limiter.limit("60 per minute")(
        controlgate_controller.lookup_person_api
    ),
    endpoint='api_people_lookup', methods=['GET'],
)
app.add_url_rule(
    '/api/access/scan',
    view_func=limiter.limit("60 per minute")(
        controlgate_controller.access_scan_api
    ),
    endpoint='api_access_scan', methods=['POST'],
)
app.add_url_rule(
    '/api/access/quick-exit/<int:person_id>',
    view_func=controlgate_controller.quick_exit_api,
    endpoint='api_quick_exit', methods=['POST'],
)
app.add_url_rule(
    '/api/occupancy/export.csv', view_func=controlgate_controller.occupancy_csv,
    endpoint='occupancy_csv', methods=['GET'],
)
app.add_url_rule(
    '/api/occupancy/export.pdf', view_func=controlgate_controller.occupancy_pdf,
    endpoint='occupancy_pdf', methods=['GET'],
)

# ==================== RUTAS DE VISITANTES ====================
app.add_url_rule('/visitantes', view_func=visitantes_controller.listar_visitantes)
app.add_url_rule('/visitantes/buscar', view_func=visitantes_controller.buscar_visitante)
app.add_url_rule(
    '/visitantes/credencial/<codigo>/qr',
    view_func=visitantes_controller.descargar_qr_credencial,
)
app.add_url_rule('/visitantes/agregar', view_func=visitantes_controller.agregar_visitante, methods=['GET', 'POST'])
app.add_url_rule('/visitantes/editar/<int:id>', view_func=visitantes_controller.editar_visitante, methods=['GET', 'POST'])
app.add_url_rule(
    '/visitantes/estado/<int:id>',
    view_func=visitantes_controller.cambiar_estado_visitante,
    methods=['POST'],
)

# ==================== RUTAS DE CONTROL DE ACCESO ====================
app.add_url_rule('/control_acceso', view_func=acceso_controller.control_acceso, methods=['GET', 'POST'])
app.add_url_rule(
    '/accesos/salida/<int:visitante_id>',
    view_func=acceso_controller.registrar_salida_rapida,
    methods=['POST'],
)
app.add_url_rule('/accesos', view_func=acceso_controller.listar_accesos)

# ==================== RUTAS DE USUARIOS ====================
app.add_url_rule('/usuarios', view_func=usuarios_controller.listar_usuarios)
app.add_url_rule('/usuarios/agregar', view_func=usuarios_controller.agregar_usuario, methods=['GET', 'POST'])
app.add_url_rule('/usuarios/editar/<int:id>', view_func=usuarios_controller.editar_usuario, methods=['GET', 'POST'])
app.add_url_rule(
    '/usuarios/estado/<int:id>',
    view_func=usuarios_controller.cambiar_estado_usuario,
    methods=['POST'],
)

# ==================== RUTAS DE ROLES ====================
app.add_url_rule('/roles', view_func=roles_controller.listar_roles)

# ==================== RUTAS DE ALERTAS ====================
app.add_url_rule('/alertas', view_func=alertas_controller.listar_alertas)
app.add_url_rule('/alertas/crear', view_func=alertas_controller.crear_alerta, methods=['GET', 'POST'])
app.add_url_rule(
    '/alertas/eliminar/<int:id>',
    view_func=alertas_controller.eliminar_alerta,
    methods=['POST'],
)

# ==================== RUTAS DE REPORTES ====================
app.add_url_rule('/reportes', view_func=reportes_controller.generar_reporte, methods=['GET', 'POST'])
app.add_url_rule('/reportes/ver', view_func=reportes_controller.ver_reporte)
app.add_url_rule('/reportes/exportar/csv', view_func=reportes_controller.exportar_reporte_csv)
app.add_url_rule('/reportes/exportar/pdf', view_func=reportes_controller.exportar_reporte_pdf)
app.add_url_rule('/reportes/estadisticas', view_func=reportes_controller.reporte_estadisticas)

# ==================== MANEJO DE ERRORES ====================
@app.errorhandler(404)
def pagina_no_encontrada(error):
    return render_template('errors/404.html'), 404

@app.errorhandler(403)
def acceso_denegado(error):
    return render_template('errors/403.html'), 403

@app.errorhandler(500)
def error_interno(error):
    app.logger.error("Error interno del servidor: %s", error)
    return render_template('errors/500.html'), 500

if __name__ == '__main__':
    app.run(debug=config.DEBUG, host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
