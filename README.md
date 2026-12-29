# ControlGate

Aplicación Flask para control de acceso multi-organización y multi-sede. El flujo
principal usa el esquema MySQL `controlgate_v2` descrito en
[`control_gatev2.sql`](./control_gatev2.sql).

## Desarrollo local

Requiere Python 3.8 o superior y MySQL 8.0+. Crea la base de datos importando
`control_gatev2.sql`, instala dependencias y configura las variables de entorno:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:MYSQLHOST = "127.0.0.1"
$env:MYSQLPORT = "3306"
$env:MYSQLUSER = "controlgate"
$env:MYSQLPASSWORD = "<contraseña local>"
$env:MYSQLDATABASE = "controlgate_v2"
$env:SECRET_KEY = "<clave aleatoria larga>"
py run.py
```

Inicia sesión con un operador activo de `operators`; la cuenta debe pertenecer a
una organización activa. El SQL de esquema solo crea la organización demo, sede y
puertas iniciales, no crea contraseñas de operadores.

## Configuración

- `SECRET_KEY`: clave para firmar las sesiones. Si no está definida, se genera y
  persiste una clave local en `instance/.secret_key`; en producción configúrala
  como secreto del servicio.
- `MYSQLHOST`, `MYSQLPORT`, `MYSQLUSER`, `MYSQLPASSWORD`, `MYSQLDATABASE`:
  conexión a MySQL. La base predeterminada es `controlgate_v2`.
- `FLASK_DEBUG`: activa debug únicamente con `true`; déjalo desactivado en
  producción.
- `FLASK_ENV=production`: fuerza el atributo `Secure` de las cookies de sesión.
  Las cookies también son `HttpOnly` y `SameSite=Lax`.
- `APP_TIMEZONE`: zona horaria IANA para fechas de la aplicación; predeterminada
  `America/Bogota`.

No uses las credenciales de una base de datos real en el código ni las subas al
repositorio. El `Procfile` inicia Gunicorn con dos workers y cuatro threads por
worker.

El esquema v2 no contiene tablas equivalentes para la administración legacy de
usuarios, roles, alertas y reportes. Esas pantallas conservan sus controladores
SQLite, pero no se autorizan desde sesiones v2 para evitar exponer datos fuera
del tenant. El login, personas, accesos, credenciales y ocupación usan MySQL.

## Privacidad y auditoría

El registro conserva la autorización de tratamiento bajo la versión de política
`v1.0` y el canal `GATE_TABLET`. El sistema no exige biometría. Los eventos de
acceso se insertan en `access_events`; la aplicación no actualiza ni elimina
eventos de auditoría. La organización debe configurar también permisos MySQL
restrictivos y sus procedimientos de protección de datos conforme a la Ley 1581
de 2012.
