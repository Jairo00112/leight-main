"""Database connection helpers for ControlGate v2."""

import config
from utils.time_utils import app_now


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
