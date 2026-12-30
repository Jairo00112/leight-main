import getpass
import logging
import sys
from pathlib import Path

from werkzeug.security import generate_password_hash

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config
from mysql.connector.errors import Error as MySQLError
from utils.db_utils import get_mysql_connection


def main():
    try:
        conn = get_mysql_connection()
    except MySQLError as error:
        if config.MYSQLHOST.lower().endswith(".railway.internal"):
            raise SystemExit(
                "El host configurado ({}) es privado y no resuelve desde tu "
                "PC. Configura MYSQLHOST y MYSQLPORT con el host y puerto "
                "públicos TCP de Railway.".format(config.MYSQLHOST)
            ) from error
        raise SystemExit(
            "No se pudo conectar a MySQL en {}:{}; verifica host, puerto y "
            "acceso TCP público.".format(config.MYSQLHOST, config.MYSQLPORT)
        ) from error

    cursor = None
    try:
        full_name = input("Nombre completo del administrador: ").strip()
        email = input("Correo de inicio de sesión: ").strip().lower()
        organization_name = input("Nombre exacto de la organización: ").strip()
        if not full_name or not email or not organization_name:
            raise ValueError("Nombre, correo y organización son obligatorios.")

        password = getpass.getpass("Nueva contraseña (mínimo 12 caracteres): ")
        confirmation = getpass.getpass("Confirma la contraseña: ")
        if len(password) < 12:
            raise ValueError("La contraseña debe tener al menos 12 caracteres.")
        if password != confirmation:
            raise ValueError("Las contraseñas no coinciden.")

        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT id FROM organizations
               WHERE name = %s AND is_active = 1""",
            (organization_name,),
        )
        organizations = cursor.fetchall()
        if len(organizations) != 1:
            raise ValueError(
                "Se esperaba exactamente una organización activa con ese nombre."
            )
        organization_id = organizations[0]["id"]

        cursor.execute(
            "SELECT id, organization_id FROM operators WHERE email = %s FOR UPDATE",
            (email,),
        )
        operator = cursor.fetchone()
        password_hash = generate_password_hash(password)
        if operator:
            if operator["organization_id"] != organization_id:
                raise ValueError(
                    "Ese correo ya existe en otra organización; no se modificó."
                )
            cursor.execute(
                """UPDATE operators
                   SET assigned_site_id = NULL, assigned_door_id = NULL,
                       full_name = %s, password_hash = %s,
                       role = 'ADMIN', is_active = 1
                   WHERE id = %s AND organization_id = %s""",
                (full_name, password_hash, operator["id"], organization_id),
            )
            action = "actualizada"
        else:
            cursor.execute(
                """INSERT INTO operators
                   (organization_id, full_name, email, password_hash, role, is_active)
                   VALUES (%s, %s, %s, %s, 'ADMIN', 1)""",
                (organization_id, full_name, email, password_hash),
            )
            action = "creada"
        conn.commit()
        print("Credencial de administrador {} correctamente.".format(action))
    except Exception:
        conn.rollback()
        logging.exception("No se pudo provisionar la credencial de administrador")
        raise
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
