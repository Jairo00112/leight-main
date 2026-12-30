import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils.db_utils import get_mysql_connection


def main():
    migration_path = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "001_v2_system_alerts.sql"
    )
    migration = migration_path.read_text(encoding="utf-8").strip()
    if not migration:
        raise RuntimeError("La migración v2 está vacía.")

    conn = get_mysql_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(migration)
        conn.commit()
        print("Migración v2 de alertas aplicada correctamente.")
    except Exception:
        conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("No se pudo aplicar la migración v2: {}".format(error), file=sys.stderr)
        raise SystemExit(1)
