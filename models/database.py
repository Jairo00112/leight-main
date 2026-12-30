import logging
from utils.db_utils import get_mysql_connection
import hashlib
import hmac
import config
from typing import Optional
from werkzeug.security import check_password_hash, generate_password_hash


class Database:
    def __init__(self, db_config: Optional[dict] = None):
        self.config = db_config or {
            "host": config.MYSQLHOST,
            "port": config.MYSQLPORT,
            "database": config.MYSQLDATABASE,
        }

    def conectar(self):
        """Establecer conexión con la base de datos MySQL v2."""
        try:
            return get_mysql_connection()
        except Exception:
            logging.exception(
                "Error al conectar con MySQL (%s:%s/%s)",
                self.config.get("host"),
                self.config.get("port"),
                self.config.get("database"),
            )
            return None
    
    @staticmethod
    def hash_contrasena(contrasena):
        """Store passwords using Werkzeug's salted password hashing."""
        return generate_password_hash(contrasena)
    
    @staticmethod
    def verificar_contrasena(contrasena, hash_almacenado):
        """Verify current password hashes and legacy unsalted SHA-256 hashes."""
        if hash_almacenado.startswith(('pbkdf2:', 'scrypt:')):
            return check_password_hash(hash_almacenado, contrasena)
        legacy_hash = hashlib.sha256(contrasena.encode()).hexdigest()
        return hmac.compare_digest(legacy_hash, hash_almacenado)

    @staticmethod
    def usa_hash_heredado(hash_almacenado):
        return not hash_almacenado.startswith(('pbkdf2:', 'scrypt:'))

def obtener_permisos_usuario(usuario_id):
    """Return permissions for the authenticated v2 operator's fixed role."""
    from flask import has_request_context, session
    if (has_request_context() and session.get("organization_id")
            and session.get("operator_id") == usuario_id):
        return _permisos_rol_controlgate(session.get("role"))
    return []

def tiene_permiso(usuario_id, permiso_requerido):
    """Verificar si un usuario tiene un permiso específico"""
    permisos = obtener_permisos_usuario(usuario_id)
    return permiso_requerido in permisos


def _permisos_rol_controlgate(role):
    permisos = {
        "ADMIN": (
            "dashboard.ver_dashboard", "visitantes.ver_visitantes",
            "visitantes.crear_visitantes", "visitantes.editar_visitantes",
            "visitantes.eliminar_visitantes", "visitantes.cambiar_estado_visitantes",
            "visitantes.generar_credenciales", "acceso.control_acceso",
            "acceso.ver_registro_accesos", "usuarios.ver_usuarios",
            "usuarios.crear_usuarios", "usuarios.editar_usuarios",
            "usuarios.cambiar_estado_usuarios", "alertas.ver_alertas",
            "alertas.crear_alertas", "alertas.eliminar_alertas",
            "reportes.ver_reportes", "reportes.generar_reportes",
            "reportes.exportar_reportes", "configuracion.gestionar_roles",
        ),
        "SUPERVISOR": (
            "dashboard.ver_dashboard", "visitantes.ver_visitantes",
            "acceso.ver_registro_accesos", "alertas.ver_alertas",
            "reportes.ver_reportes", "reportes.generar_reportes",
            "reportes.exportar_reportes",
        ),
        "HOST": (
            "dashboard.ver_dashboard", "visitantes.ver_visitantes",
            "visitantes.crear_visitantes", "visitantes.editar_visitantes",
        ),
        "GUARD": (
            "dashboard.ver_dashboard", "visitantes.ver_visitantes",
            "visitantes.crear_visitantes", "acceso.control_acceso",
            "acceso.ver_registro_accesos",
        ),
    }
    return list(permisos.get(role, ()))

def obtener_usuario_actual():
    """Obtener información del usuario actual desde la sesión"""
    from flask import session
    if session.get("organization_id") and session.get("operator_id"):
        return {
            "id": session["operator_id"],
            "nombre": session.get("usuario_nombre", ""),
            "correo": session.get("operator_email", ""),
            "rol_nombre": session.get("role", ""),
            "rol_descripcion": session.get("role", ""),
            "organization_id": session["organization_id"],
            "site_id": session.get("site_id"),
            "door_id": session.get("door_id"),
            "role": session.get("role"),
            "permisos": _permisos_rol_controlgate(session.get("role")),
        }
    return None
