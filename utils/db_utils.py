"""SQLite connection helpers for the application's embedded database."""
import sqlite3
from pathlib import Path

import config
from utils.time_utils import app_now


def _now_local_naive():
    return app_now().replace(tzinfo=None)


class DictCursor:
    def __init__(self, cursor):
        self._cursor = cursor

    def execute(self, query, params=()):
        query = query.replace("%s", "?")
        self._cursor.execute(query, params)
        return self

    def fetchone(self):
        row = self._cursor.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(row) for row in self._cursor.fetchall()]

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def close(self):
        self._cursor.close()


class SQLiteConnection:
    def __init__(self, path: Path):
        self._connection = sqlite3.connect(
            str(path),
            detect_types=sqlite3.PARSE_DECLTYPES,
            timeout=30,
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 30000")
        self._connection.create_function(
            "NOW", 0, lambda: _now_local_naive().strftime("%Y-%m-%d %H:%M:%S")
        )
        self._connection.create_function("CURDATE", 0, lambda: app_now().strftime("%Y-%m-%d"))

    def cursor(self, dictionary=False):
        return DictCursor(self._connection.cursor())

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()


def get_connection():
    """Open a connection to the persistent SQLite database."""
    database_path = Path(config.DATABASE_PATH)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    return SQLiteConnection(database_path)


def get_mysql_connection():
    """Open a connection to the configured ControlGate v2 MySQL database."""
    import mysql.connector

    connection = mysql.connector.connect(
        host=config.MYSQLHOST,
        port=config.MYSQLPORT,
        user=config.MYSQLUSER,
        password=config.MYSQLPASSWORD,
        database=config.MYSQLDATABASE,
        charset="utf8mb4",
        use_unicode=True,
    )
    offset = app_now().strftime("%z")
    if not offset:
        from datetime import datetime
        offset = datetime.now().astimezone().strftime("%z")
    mysql_offset = "{}:{}".format(offset[:3], offset[3:])
    try:
        cursor = connection.cursor()
        cursor.execute("SET time_zone = %s", (mysql_offset,))
        cursor.close()
    except Exception:
        connection.close()
        raise
    return connection
