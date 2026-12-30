import os
import re
import secrets
from datetime import timedelta
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(exist_ok=True)
IS_PRODUCTION = (
    os.environ.get("FLASK_ENV", "").strip().lower() == "production"
    or bool(os.environ.get("RAILWAY_ENVIRONMENT_NAME", "").strip())
)

def _load_secret_key():
    environment_key = os.environ.get("SECRET_KEY", "").strip()
    if environment_key:
        return environment_key
    if IS_PRODUCTION:
        raise RuntimeError(
            "SECRET_KEY es obligatorio en producción. "
            "Configúrelo en las variables del servicio."
        )

    key_path = INSTANCE_DIR / ".secret_key"
    try:
        with key_path.open("x", encoding="utf-8") as key_file:
            key_file.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return key_path.read_text(encoding="utf-8").strip()


SECRET_KEY = _load_secret_key()
DEBUG = os.environ.get("FLASK_DEBUG", "").strip().lower() in {
    "1", "true", "yes", "on",
}
MAX_CONTENT_LENGTH = 5 * 1024 * 1024

PERMANENT_SESSION_LIFETIME = timedelta(hours=24)
SESSION_COOKIE_SECURE = (
    IS_PRODUCTION
)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

MYSQLHOST = os.environ.get("MYSQLHOST", "127.0.0.1")
MYSQLPORT = int(os.environ.get("MYSQLPORT", "3306"))
MYSQLUSER = os.environ.get("MYSQLUSER", "root")
MYSQLPASSWORD = os.environ.get("MYSQLPASSWORD", "")
MYSQLDATABASE = os.environ.get("MYSQLDATABASE", "railway")

HORARIOS_ACCESO = {
    "hora_inicio": "08:00",
    "hora_fin": "18:00",
}

APP_TIMEZONE = os.environ.get("APP_TIMEZONE", "America/Bogota")
DURACION_CREDENCIAL_HORAS = 8
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_TIME = 15
DEMO_MODE = os.environ.get("DEMO_MODE", "false").lower() == "true"
COMPANY_NAME = os.environ.get("COMPANY_NAME", "Control de Acceso")
COMPANY_LOGO_URL = os.environ.get("COMPANY_LOGO_URL", "")
requested_brand_color = os.environ.get("COMPANY_PRIMARY_COLOR", "#3A506B")
COMPANY_PRIMARY_COLOR = (
    requested_brand_color
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", requested_brand_color)
    else "#3A506B"
)
