"""Initialize the embedded SQLite database and optional demo records."""
import os
import sqlite3
from datetime import timedelta
from pathlib import Path

import config
from utils.time_utils import app_now
from werkzeug.security import generate_password_hash


ROLE_PERMISSIONS = {
    "administrador": None,
    "guardia": (
        "ver_dashboard", "ver_visitantes", "crear_visitantes", "editar_visitantes",
        "cambiar_estado_visitantes", "generar_credenciales", "control_acceso",
        "ver_registro_accesos", "ver_alertas", "crear_alertas",
    ),
    "recepcion": (
        "ver_dashboard", "ver_visitantes", "crear_visitantes", "editar_visitantes",
        "generar_credenciales", "control_acceso", "ver_alertas", "crear_alertas",
    ),
    "supervisor": (
        "ver_dashboard", "ver_visitantes", "ver_registro_accesos", "ver_usuarios",
        "ver_alertas", "ver_reportes", "generar_reportes", "exportar_reportes",
    ),
}

PERMISSIONS = (
    ("ver_dashboard", "Permite ver el dashboard principal", "dashboard"),
    ("ver_visitantes", "Permite ver la lista de visitantes", "visitantes"),
    ("crear_visitantes", "Permite crear nuevos visitantes", "visitantes"),
    ("editar_visitantes", "Permite editar visitantes existentes", "visitantes"),
    ("eliminar_visitantes", "Permite eliminar visitantes", "visitantes"),
    ("cambiar_estado_visitantes", "Permite activar/desactivar visitantes", "visitantes"),
    ("generar_credenciales", "Permite generar credenciales para visitantes", "visitantes"),
    ("control_acceso", "Permite registrar entradas y salidas", "acceso"),
    ("ver_registro_accesos", "Permite ver el historial de accesos", "acceso"),
    ("ver_usuarios", "Permite ver la lista de usuarios", "usuarios"),
    ("crear_usuarios", "Permite crear nuevos usuarios", "usuarios"),
    ("editar_usuarios", "Permite editar usuarios existentes", "usuarios"),
    ("eliminar_usuarios", "Permite eliminar usuarios", "usuarios"),
    ("cambiar_estado_usuarios", "Permite activar/desactivar usuarios", "usuarios"),
    ("asignar_roles", "Permite asignar roles a usuarios", "usuarios"),
    ("ver_alertas", "Permite ver alertas", "alertas"),
    ("crear_alertas", "Permite crear alertas", "alertas"),
    ("editar_alertas", "Permite editar alertas", "alertas"),
    ("eliminar_alertas", "Permite eliminar alertas", "alertas"),
    ("ver_reportes", "Permite ver reportes", "reportes"),
    ("generar_reportes", "Permite generar nuevos reportes", "reportes"),
    ("exportar_reportes", "Permite exportar reportes a PDF/CSV", "reportes"),
    ("gestionar_roles", "Permite gestionar roles", "configuracion"),
    ("gestionar_permisos", "Permite gestionar permisos", "configuracion"),
    ("configurar_sistema", "Permite configurar parámetros del sistema", "configuracion"),
)

DEMO_USERS = (
    ("Administrador Principal", "admin@controlacceso.com", "admin123", "administrador"),
    ("Guardia de Seguridad", "guardia@controlacceso.com", "guardia123", "guardia"),
    ("Recepcionista", "recepcion@controlacceso.com", "recepcion123", "recepcion"),
    ("Supervisor", "supervisor@controlacceso.com", "supervisor123", "supervisor"),
)


def _password_hash(password):
    return generate_password_hash(password)


def initialize_database():
    """Create schema, roles, permissions, and first-run accounts if missing."""
    database_path = Path(config.DATABASE_PATH)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    schema_path = Path(__file__).resolve().parent / "control_acceso_3.sql"

    with sqlite3.connect(str(database_path)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(schema_path.read_text(encoding="utf-8"))
        visitor_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(visitantes)")
        }
        if "telefono" not in visitor_columns:
            connection.execute("ALTER TABLE visitantes ADD COLUMN telefono TEXT")

        for role, description in (
            ("administrador", "Administrador completo del sistema"),
            ("guardia", "Personal de seguridad que gestiona accesos"),
            ("recepcion", "Personal de recepción con permisos limitados"),
            ("supervisor", "Supervisor con permisos de visualización y reportes"),
        ):
            connection.execute(
                "INSERT OR IGNORE INTO roles (nombre, descripcion) VALUES (?, ?)",
                (role, description),
            )

        for name, description, module in PERMISSIONS:
            connection.execute(
                "INSERT OR IGNORE INTO permisos (nombre, descripcion, modulo) VALUES (?, ?, ?)",
                (name, description, module),
            )

        for role, permission_names in ROLE_PERMISSIONS.items():
            role_id = connection.execute(
                "SELECT id FROM roles WHERE nombre = ?", (role,)
            ).fetchone()[0]
            if permission_names is None:
                permission_rows = connection.execute(
                    "SELECT id FROM permisos"
                ).fetchall()
            else:
                placeholders = ",".join("?" for _ in permission_names)
                permission_rows = connection.execute(
                    f"SELECT id FROM permisos WHERE nombre IN ({placeholders})",
                    permission_names,
                ).fetchall()
            connection.executemany(
                "INSERT OR IGNORE INTO rol_permisos (rol_id, permiso_id) VALUES (?, ?)",
                ((role_id, row[0]) for row in permission_rows),
            )

        if config.DEMO_MODE:
            users = DEMO_USERS
        elif os.environ.get("ADMIN_EMAIL") and os.environ.get("ADMIN_PASSWORD"):
            users = ((
                os.environ.get("ADMIN_NAME", "Administrador"),
                os.environ["ADMIN_EMAIL"],
                os.environ["ADMIN_PASSWORD"],
                "administrador",
            ),)
        else:
            users = ()

        for name, email, password, role in users:
            role_id = connection.execute(
                "SELECT id FROM roles WHERE nombre = ?", (role,)
            ).fetchone()[0]
            connection.execute(
                """INSERT OR IGNORE INTO usuarios
                   (nombre, correo, contrasena, rol_id, estado)
                   VALUES (?, ?, ?, ?, 'activo')""",
                (name, email, _password_hash(password), role_id),
            )

        if config.DEMO_MODE:
            demo_visitors = (
                ("Valentina Rojas", "DEMO-1001", "Servicios Andinos", "Mantenimiento"),
                ("Andrés Gómez", "DEMO-1002", "Logística Norte", "Entrega de documentos"),
                ("Camila Torres", "DEMO-1003", "Visitante", "Reunión administrativa"),
                ("Santiago Herrera", "DEMO-1004", "Redes Integrales", "Soporte técnico"),
            )
            connection.executemany(
                """INSERT OR IGNORE INTO visitantes
                   (nombre, identificacion, empresa, motivo, estado)
                   VALUES (?, ?, ?, ?, 'activo')""",
                demo_visitors,
            )

            access_count = connection.execute(
                "SELECT COUNT(*) FROM accesos"
            ).fetchone()[0]
            if access_count == 0:
                visitor_ids = {
                    row[1]: row[0]
                    for row in connection.execute(
                        "SELECT id, identificacion FROM visitantes WHERE identificacion LIKE 'DEMO-%'"
                    )
                }
                guard_id = connection.execute(
                    "SELECT id FROM usuarios WHERE correo = ?",
                    ("guardia@controlacceso.com",),
                ).fetchone()[0]
                now = app_now().replace(tzinfo=None)
                inside_id = visitor_ids["DEMO-1001"]
                completed_id = visitor_ids["DEMO-1002"]

                connection.executemany(
                    """INSERT OR IGNORE INTO credenciales
                       (visitante_id, codigo, estado, fecha_expiracion)
                       VALUES (?, ?, 'activa', ?)""",
                    (
                        (inside_id, "DEMO-V1001", now + timedelta(hours=8)),
                        (completed_id, "DEMO-V1002", now - timedelta(hours=1)),
                    ),
                )
                connection.executemany(
                    """INSERT INTO accesos
                       (usuario_id, visitante_id, tipo, autorizado, fecha_hora)
                       VALUES (?, ?, ?, 1, ?)""",
                    (
                        (guard_id, inside_id, "entrada", now - timedelta(minutes=35)),
                        (guard_id, completed_id, "entrada", now - timedelta(hours=2)),
                        (guard_id, completed_id, "salida", now - timedelta(hours=1)),
                    ),
                )
                connection.execute(
                    """INSERT INTO alertas
                       (descripcion, nivel, usuario_id, visitante_id, fecha)
                       VALUES (?, 'medio', ?, ?, ?)""",
                    (
                        "Revisión programada de mantenimiento en curso",
                        guard_id,
                        inside_id,
                        now - timedelta(minutes=20),
                    ),
                )

        connection.commit()


if __name__ == "__main__":
    initialize_database()
    print(f"Base SQLite inicializada en: {config.DATABASE_PATH}")
