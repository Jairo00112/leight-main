# ControlGate

Aplicación Flask para control de acceso multi-organización y multi-sede. El flujo
principal usa el esquema MySQL `railway` descrito en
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
$env:MYSQLDATABASE = "railway"
$env:SECRET_KEY = "<clave aleatoria larga>"
py run.py
```

Inicia sesión con un operador activo de `operators`; la cuenta debe pertenecer a
una organización activa. El SQL de esquema solo crea la organización demo, sede y
puertas iniciales, no crea contraseñas de operadores.

## Configuración

- `SECRET_KEY`: clave para firmar las sesiones. En desarrollo local, si no está
  definida, se genera en `instance/.secret_key`. En producción es obligatoria:
  configúrala como variable secreta estable del servicio antes de desplegar.
- `MYSQLHOST`, `MYSQLPORT`, `MYSQLUSER`, `MYSQLPASSWORD`, `MYSQLDATABASE`:
  conexión a MySQL v2. En Railway, configura estas variables en el servicio web
  con el host y puerto TCP públicos, usuario y contraseña de la base en la otra
  cuenta. `MYSQLHOST` contiene solo el host; `MYSQLPORT`, solo el puerto. No uses
  referencias privadas de Railway entre cuentas.
- `FLASK_DEBUG`: activa debug con `1`, `true`, `yes` u `on`; déjalo desactivado
  en producción.
- `FLASK_ENV=production`: activa el atributo `Secure` de las cookies de sesión.
  Railway también lo activa automáticamente. Las cookies son `HttpOnly` y
  `SameSite=Lax`.
- `APP_TIMEZONE`: zona horaria IANA para fechas de la aplicación; predeterminada
  `America/Bogota`.

No uses las credenciales de una base de datos real en el código ni las subas al
repositorio. El `Procfile` inicia Gunicorn con dos workers y cuatro threads por
worker.

Todas las funciones de la aplicación usan MySQL v2 y filtran los datos por la
organización autenticada. Los roles son los valores fijos `ADMIN`, `SUPERVISOR`,
`HOST` y `GUARD`; sus permisos los define la aplicación y no se editan desde la
interfaz. Las alertas manuales y las generadas por accesos denegados se guardan
en `system_alerts`, separadas de la bitácora inmutable `access_events`.

### Actualizar una base v2 existente

El esquema principal incluye `system_alerts` para instalaciones nuevas. Como la
base existente ya fue importada antes de este cambio, enlaza Railway CLI al
servicio web que tiene las variables de conexión y ejecuta:

```powershell
railway run python scripts/apply_v2_migrations.py
railway run python init_db.py
```

La migración es idempotente y crea la tabla de alertas requerida por la
aplicación; el segundo comando valida la conexión y las tablas antes del deploy.

### Crear o restablecer el administrador

Conecta el comando a las variables MySQL del servicio web de Railway (por
ejemplo, después de enlazar Railway CLI al servicio correcto) y ejecuta:

```powershell
railway run python scripts/provision_v2_admin.py
```

El comando solicita nombre, correo, organización y contraseña en la terminal.
Actualiza una cuenta existente solo si pertenece a esa organización; si no
existe, crea un operador `ADMIN`. La contraseña se solicita sin mostrarla y no
debe compartirse ni guardarse en el repositorio. Usa el nombre exacto de una
organización activa ya existente.

## Privacidad y auditoría

El registro conserva la autorización de tratamiento bajo la versión de política
`v1.0` y el canal `GATE_TABLET`. El sistema no exige biometría. Los eventos de
acceso se insertan en `access_events`; la aplicación no actualiza ni elimina
eventos de auditoría. La organización debe configurar también permisos MySQL
restrictivos y sus procedimientos de protección de datos conforme a la Ley 1581
de 2012.
