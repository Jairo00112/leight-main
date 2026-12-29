import sqlite3
import logging
from utils.db_utils import get_connection
import hashlib
import hmac
from datetime import datetime
import config
from typing import Any, Dict, cast, Optional
from werkzeug.security import check_password_hash, generate_password_hash


class Database:
    def __init__(self, db_config: Optional[dict] = None):
        self.config = db_config or {'database': str(config.DATABASE_PATH)}

    def conectar(self):
        """Establecer conexión con la base de datos SQLite local."""
        try:
            return get_connection()
        except sqlite3.Error:
            logging.exception("Error al conectar con SQLite (%s)", self.config.get('database'))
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
    """Obtener todos los permisos de un usuario basado en su rol"""
    from flask import has_request_context, session
    if (has_request_context() and session.get("organization_id")
            and session.get("operator_id") == usuario_id):
        return _permisos_rol_controlgate(session.get("role"))

    db = Database()
    conn = db.conectar()
    if not conn:
        return []
    
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT p.nombre, p.modulo 
            FROM usuarios u
            JOIN roles r ON u.rol_id = r.id
            JOIN rol_permisos rp ON r.id = rp.rol_id
            JOIN permisos p ON rp.permiso_id = p.id
            WHERE u.id = %s AND u.estado = 'activo'
        """, (usuario_id,))
        permisos = cursor.fetchall()
        # Forzar tipo dict para el analizador estático y permitir indexación por claves
        permisos = [cast(Dict[str, Any], p) for p in permisos] if permisos else []
        return [f"{p['modulo']}.{p['nombre']}" for p in permisos]
    except sqlite3.Error:
        logging.exception("Error al obtener permisos")
        return []
    finally:
        try:
            if cursor is not None:
                cursor.close()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass

def tiene_permiso(usuario_id, permiso_requerido):
    """Verificar si un usuario tiene un permiso específico"""
    permisos = obtener_permisos_usuario(usuario_id)
    return permiso_requerido in permisos


def _permisos_rol_controlgate(role):
    permisos = {
        "ADMIN": (
            "dashboard.ver_dashboard",
            "visitantes.ver_visitantes", "visitantes.crear_visitantes",
            "visitantes.editar_visitantes", "visitantes.eliminar_visitantes",
            "visitantes.cambiar_estado_visitantes", "visitantes.generar_credenciales",
        ),
        "SUPERVISOR": (
            "dashboard.ver_dashboard", "visitantes.ver_visitantes",
        ),
        "HOST": (
            "dashboard.ver_dashboard", "visitantes.ver_visitantes",
            "visitantes.crear_visitantes", "visitantes.editar_visitantes",
        ),
        "GUARD": (
            "dashboard.ver_dashboard", "visitantes.ver_visitantes",
            "visitantes.crear_visitantes",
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
    if 'usuario_id' not in session:
        return None
    
    db = Database()
    conn = db.conectar()
    if not conn:
        return None
    
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT u.*, r.nombre as rol_nombre, r.descripcion as rol_descripcion
            FROM usuarios u 
            JOIN roles r ON u.rol_id = r.id 
            WHERE u.id = %s AND u.estado = 'activo'
        """, (session['usuario_id'],))
        
        usuario = cursor.fetchone()
        if usuario:
            # Forzar tipo dict para el analizador estático y permitir asignaciones
            usuario = cast(Dict[str, Any], usuario)
            usuario['permisos'] = obtener_permisos_usuario(usuario.get('id'))
        return usuario
    except Exception as e:
        print(f"Error al obtener usuario actual: {e}")
        return None
    finally:
        try:
            if cursor is not None:
                cursor.close()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass
