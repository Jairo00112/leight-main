"""Verify that the MySQL v2 schema and application migration are installed."""
import sys

from utils.db_utils import get_mysql_connection


REQUIRED_TABLES = {
    "organizations",
    "sites",
    "doors_zones",
    "operators",
    "people",
    "consents",
    "credentials",
    "access_rules",
    "visitor_items",
    "access_events",
    "v_current_occupancy",
    "system_alerts",
}


def verify_database():
    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(
            """SELECT table_name FROM information_schema.tables
               WHERE table_schema = DATABASE()"""
        )
        installed = {row[0] for row in cursor.fetchall()}
        missing = sorted(REQUIRED_TABLES - installed)
        if missing:
            raise RuntimeError(
                "Faltan tablas o vistas v2: {}. Importa control_gatev2.sql y "
                "ejecuta migrations/001_v2_system_alerts.sql.".format(
                    ", ".join(missing)
                )
            )
        print("Esquema ControlGate v2 verificado correctamente.")
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


if __name__ == "__main__":
    try:
        verify_database()
    except Exception as error:
        print("No se pudo verificar MySQL v2: {}".format(error), file=sys.stderr)
        raise SystemExit(1)
