# Twitch Spam Detector

Backend FastAPI para detectar enlaces fuera de la lista permitida y mensajes repetidos en chats de Twitch. Las detecciones generan casos e infracciones en PostgreSQL. Observation Mode es el modo inicial, y registra timeouts simulados. Active Mode requiere consentimiento adicional, rol vigente en el canal y confirmación explícita.

- [Especificación y arquitectura](docs/spec.md)
- [Requerimientos y reglas de negocio](docs/requirements.md)
- [Modelo de datos y DDL de referencia](docs/database.md)
- [Contrato REST](docs/openapi.yaml)

## Ejecutar el backend

Ejecuta estos comandos en PowerShell desde la raíz del repositorio.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d --build
Invoke-RestMethod http://localhost:8000/health/ready
```

Compose aplica las migraciones Alembic antes de iniciar FastAPI. La documentación interactiva está en `http://localhost:8000/docs`.

## Pruebas automatizadas

La suite usa PostgreSQL y Redis locales. Crea una base separada para evitar que las pruebas de recuperación de sesiones afecten el entorno de desarrollo. Ejecuta `createdb` una vez.

```powershell
docker compose up -d postgres redis
docker compose exec -T postgres createdb -U twitch twitch_spam_detector_test
Set-Location backend
$env:DATABASE_URL = 'postgresql+asyncpg://twitch:twitch@127.0.0.1:5432/twitch_spam_detector_test'
uv sync --frozen
uv run --no-sync alembic upgrade head
uv run --no-sync pytest
uv run --no-sync ruff check app tests
```

Puedes cambiar la configuración de la suite con `TEST_DATABASE_URL` y `TEST_REDIS_URL`. Si cambias la base, aplica las migraciones a la misma URL mediante `DATABASE_URL`. Redis usa la base 15 por defecto en las pruebas. OAuth y Helix usan un transporte HTTP simulado, y EventSub usa sockets de prueba. Los timeouts y sus revocaciones se verifican con respuestas simuladas.

Para probar manualmente con entradas sintéticas, asigna un `DEV_KEY` aleatorio en `.env`. En desarrollo o pruebas, llama a `POST /api/v1/dev/session` con el header `X-Dev-Key` y el cuerpo `{}`. La respuesta contiene la cookie de sesión, el CSRF y el canal. Usa ese canal para iniciar `POST /api/v1/monitoring-sessions` con `source: SIMULATED` y envía mensajes a `POST /api/v1/monitoring-sessions/{id}/messages`. Incluye la cookie, `Origin` igual a `APP_ORIGIN` y `X-CSRF-Token` en las mutaciones. Para un entorno con Docker que no preserve el origen loopback, configura `DEV_NETWORKS` con el CIDR de la red privada de pruebas.

## Verificación manual con Twitch

1. En la [consola de desarrolladores de Twitch](https://dev.twitch.tv/console/apps), registra una aplicación confidencial. Añade exactamente `http://localhost:8000/api/v1/auth/twitch/callback` como URL de redirección OAuth.
2. Guarda el Client ID en `TWITCH_CLIENT_ID` y el Client Secret en `TWITCH_CLIENT_SECRET`, únicamente en tu `.env` local. Usa `APP_ORIGIN=http://localhost:8000` y la URL registrada en `TWITCH_REDIRECT_URI`. En un despliegue usa HTTPS tanto para el origen como para la redirección.
3. Genera el valor de `TWITCH_TOKEN_KEY` con el primer comando de abajo. La clave cifra los tokens guardados en PostgreSQL. Si vas a recibir chat real, confirma primero las condiciones de privacidad de la [especificación](docs/spec.md#11-twitch-integración-y-seguridad) y genera una clave para `RETENTION_HMAC_KEY` con el segundo comando. Conserva esta clave para poder reconocer exclusiones existentes.

4. Reconstruye el backend y abre `http://localhost:8000/api/v1/auth/twitch/login` en el navegador. Autoriza la lectura del chat. El callback guarda la cookie y redirige a la ruta prevista para la UI. Si aparece un 404 al llegar a esa ruta, vuelve a `http://localhost:8000/docs` en el mismo navegador y consulta `GET /api/v1/auth/me`. Debe responder 200 con tu cuenta, `user:read:chat` y un CSRF.

El backend usa Authorization Code Grant y comprueba los tokens con el endpoint de validación de Twitch. [Flujo OAuth](https://dev.twitch.tv/docs/authentication/getting-tokens-oauth/) · [Validación de tokens](https://dev.twitch.tv/docs/authentication/validate-tokens/)

```powershell
uv run --project backend python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
uv run --project backend python -c "import secrets; print(secrets.token_hex(32))"
docker compose up -d --build backend
Invoke-RestMethod http://localhost:8000/health/ready
```

En la consola del navegador abierta desde `http://localhost:8000/docs`, puedes resolver un canal propio y conectar EventSub en Observation Mode.

```javascript
const api = "/api/v1";
const me = await fetch(api + "/auth/me").then(r => r.json());
const headers = { "Content-Type": "application/json", "X-CSRF-Token": me.csrf_token };
const channel = await fetch(api + "/channels/resolve", {
  method: "POST", headers, body: JSON.stringify({ channel: "pondinsoudi" })
}).then(r => r.json());
const monitoring = await fetch(api + "/monitoring-sessions", {
  method: "POST", headers, body: JSON.stringify({ channel_id: channel.id })
}).then(r => r.json());
const path = api + "/monitoring-sessions/" + monitoring.id;
await fetch(path).then(r => r.json());
```

Comprueba que el estado pase a `CONNECTED` y que `mode` sea `OBSERVATION`. Envía desde una cuenta de prueba un mensaje con un enlace fuera de la lista permitida y consulta `GET /api/v1/monitoring-sessions/{id}/statistics` y `GET /api/v1/sanctions?session_id={id}`. Debe aparecer una sanción `SIMULATED`. Detén la sesión con `POST /api/v1/monitoring-sessions/{id}/stop`.

Para verificar el consentimiento incremental, llama a `POST /api/v1/auth/twitch/authorize-moderation` y navega a `authorization_url`. Usa la misma cuenta de Twitch y vuelve a obtener el CSRF de `/auth/me` tras la rotación de la sesión. `GET /api/v1/channels/{id}/permissions` debe devolver `can_activate: true` si eres el propietario o moderador y concediste los permisos necesarios. El cambio a Active Mode requiere además una sesión conectada y `PATCH /api/v1/monitoring-sessions/{id}/mode` con `{"mode":"ACTIVE","confirm_active":true}`.

## Límites de la fase 4

- El catálogo mantiene TOXICITY y SELF_PROMOTION para la fase 5. El pipeline ejecuta los dos detectores determinísticos. El endpoint de casos de desarrollo permite cargar datos explícitamente sintéticos para probar historial y sanciones.
- Twitch permite aplicar timeouts con un token de moderador autorizado, pero limita la consulta de baneos al propietario del canal con el token usado por esta app. Por eso la revocación exige una sesión Active actual del propietario y una coincidencia verificable del usuario, moderador, motivo y fechas. Si no se puede verificar, la API devuelve 409. [Referencia de moderación de Helix](https://dev.twitch.tv/docs/api/reference/moderation/#get-banned-users)
- La cola de detección opera en memoria en un solo proceso. Una reconexión de EventSub puede perder mensajes si se cortó el socket antes del traspaso. Un resultado externo incierto se guarda como `UNKNOWN`. [Ciclo de vida de WebSockets EventSub](https://dev.twitch.tv/docs/eventsub/handling-websocket-events/)
- Las evidencias de Twitch caducan a los siete días. Una exclusión se registra en `retention_exclusions` con el HMAC SHA-256 del ID de Twitch usando `RETENTION_HMAC_KEY`. El operador registra la exclusión para el ámbito afectado y purga los casos anteriores de ese usuario. El motor consulta la exclusión antes de conservar evidencia o sancionar.
