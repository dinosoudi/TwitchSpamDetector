# Modelo entidad–relación V1

**Versión:** 1.0 · PostgreSQL · 2026-11-30

Modelo lógico definitivo propuesto para el MVP. Se implementará con SQLAlchemy y migraciones Alembic; no se ha ejecutado aún contra una instancia de PostgreSQL. `schema.sql` es la referencia DDL, no sustituye las migraciones.

## 1. Diagrama ER

```mermaid
erDiagram
    ACCOUNTS ||--o{ CHANNEL_SETTINGS : configures
    CHANNELS ||--o{ CHANNEL_SETTINGS : receives
    CHANNEL_SETTINGS ||--o{ MONITORING_SESSIONS : starts
    MONITORING_SESSIONS ||--o{ MODERATION_CASES : detects
    MODERATION_CASES ||--|{ VIOLATIONS : contains
    RULES ||--o{ VIOLATIONS : defines
    MODERATION_CASES ||--o| SANCTIONS : results_in
    ACCOUNTS ||--o{ VIOLATIONS : reviews
    ACCOUNTS ||--o{ RETENTION_EXCLUSIONS : manages
```

Ocho entidades de negocio acordadas, más `retention_exclusions` para respetar exclusiones de retención de chat; no es un CRUD de producto. Redis mantiene sesiones de autenticación y estado efímero, no es fuente de verdad para casos/sanciones.

## 2. Diccionario de datos

Convenciones: UUID interno generado por backend, IDs Twitch `VARCHAR(128)` (opacos), fechas `TIMESTAMPTZ` UTC, `?` = nullable. Todas las columnas no marcadas son NOT NULL. Los enums se implementan con VARCHAR y CHECK para simplificar migraciones. JSONB tiene validación Pydantic adicional. No guardar secretos en `channel_settings`.

### accounts

| Campo | Tipo | Restricción / propósito |
|---|---|---|
| id | UUID | PK |
| twitch_user_id | VARCHAR(128) | UNIQUE |
| login | VARCHAR(100) | login actual |
| display_name | VARCHAR(100) | presentación |
| access_token_enc | BYTEA? | token cifrado autenticadamente, null para cuenta dev/desconectada |
| refresh_token_enc | BYTEA? | cifrado |
| token_expires_at | TIMESTAMPTZ? | expiración |
| scopes | JSONB | array de strings, default [] |
| created_at | TIMESTAMPTZ | creación |
| updated_at | TIMESTAMPTZ | modificación |

### channels

| Campo | Tipo | Restricción / propósito |
|---|---|---|
| id | UUID | PK |
| twitch_channel_id | VARCHAR(128) | UNIQUE |
| login | VARCHAR(100) | nombre actual |
| display_name | VARCHAR(100) | presentación |
| created_at | TIMESTAMPTZ | creación |
| updated_at | TIMESTAMPTZ | modificación |

Canales sintéticos dev utilizan IDs externos con prefijo `test-`; nunca se pasan a Helix.

### channel_settings

| Campo | Tipo | Restricción / propósito |
|---|---|---|
| account_id | UUID | PK compuesta, FK accounts |
| channel_id | UUID | PK compuesta, FK channels |
| moderation_context | TEXT | default vacío; máximo 2000 caracteres |
| contextual_terms | JSONB | array de strings, default [] |
| allowed_domains | JSONB | array de strings, default [] |
| allowed_urls | JSONB | array de strings, default [] |
| updated_at | TIMESTAMPTZ | modificación |

Relación N:M entre cuentas y canales. Resolver canal crea relación/configuración por defecto si no existe. No se comparte configuración con otras cuentas. Cada lista: máximo 100 elementos; términos hasta 100 caracteres, dominios 253 y URLs 2048.

### monitoring_sessions

| Campo | Tipo | Restricción / propósito |
|---|---|---|
| id | UUID | PK |
| account_id | UUID | FK compuesta con channel_id a channel_settings |
| channel_id | UUID | FK compuesta |
| source | VARCHAR(16) | TWITCH / SIMULATED |
| mode | VARCHAR(16) | OBSERVATION / ACTIVE |
| mode_epoch | INTEGER | empieza en 1, incrementa al cambiar modo |
| status | VARCHAR(16) | RUNNING / STOPPED / FAILED |
| connection_status | VARCHAR(16) | CONNECTING / CONNECTED / RECONNECTING / DISCONNECTED |
| started_at | TIMESTAMPTZ | inicio |
| ended_at | TIMESTAMPTZ? | fin |
| stop_reason | VARCHAR(100)? | motivo |
| messages_received | BIGINT | ≥0 |
| duplicate_messages | BIGINT | ≥0 |
| messages_analyzed | BIGINT | ≥0; completaron pipeline elegido |
| processing_errors | BIGINT | ≥0; fallas terminales |
| dropped_messages | BIGINT | ≥0; sobrecarga/stop, explícitos |
| ml_skipped_messages | BIGINT | Subconjunto de analizados sin las dos inferencias completas. Incluye perfil determinístico, stub y fallo parcial. Cuenta una vez por mensaje. |

`UNIQUE(id,account_id,channel_id,source)` soporta FK compuesta en cases. Índice parcial único por cuenta RUNNING, y por canal RUNNING+ACTIVE. En dev, conexión SIMULATED se marca CONNECTED sin WebSocket. Métricas Redis se agregan a PG, flush periódico y al cerrar; reinicio inesperado puede dejar últimos contadores sin persistir, se marca sesión FAILED y se indica que métricas son parciales. Para pruebas de carga conciliar antes de cerrar proceso.

### rules

| Campo | Tipo | Restricción / propósito |
|---|---|---|
| id | SMALLINT | PK, estable |
| code | VARCHAR(50) | UNIQUE |
| name | VARCHAR(100) | nombre |
| description | TEXT | descripción |
| timeout_seconds | INTEGER | 1–1209600 |
| enabled | BOOLEAN | default true |

Seeds: 1 UNAUTHORIZED_LINK 900; 2 TOXICITY 10800; 3 SELF_PROMOTION 1800; 4 MESSAGE_REPETITION 300. No CRUD público.

### moderation_cases

| Campo | Tipo | Restricción / propósito |
|---|---|---|
| id | UUID | PK |
| session_id | UUID | FK compuesta con account_id/channel_id/source |
| account_id | UUID | propietario, redundancia controlada |
| channel_id | UUID | canal, redundancia controlada |
| source | VARCHAR(16) | TWITCH / SIMULATED |
| message_id | VARCHAR(128) | ID Twitch o sintético |
| twitch_user_id | VARCHAR(128) | usuario del mensaje, sintético si aplica |
| username_snapshot | VARCHAR(100) | login al momento de recibir |
| message_content | TEXT | evidencia, máximo 4000 chars en entrada de prueba |
| context_snapshot | JSONB | contexto + términos relevantes, sin tokens |
| mode_at_detection | VARCHAR(16) | OBSERVATION / ACTIVE; congelado a recepción |
| mode_epoch | INTEGER | época al recibir |
| status | VARCHAR(20) | PENDING_REVIEW / CONFIRMED / DISMISSED |
| received_at | TIMESTAMPTZ | recepción backend, no afirmar hora exacta de envío |
| created_at | TIMESTAMPTZ | persistencia |
| updated_at | TIMESTAMPTZ | última revisión |

UNIQUE(account_id,channel_id,source,message_id) evita casos duplicados entre sesiones. `status` es materializado y se recalcula transaccionalmente desde violations. No existe tabla de mensajes normales ni usuarios de chat.

### violations

| Campo | Tipo | Restricción / propósito |
|---|---|---|
| id | UUID | PK |
| case_id | UUID | FK moderation_cases |
| rule_id | SMALLINT | FK rules |
| status | VARCHAR(20) | PENDING_REVIEW / CONFIRMED / DISMISSED |
| timeout_seconds | INTEGER | snapshot positivo de la regla |
| detection_method | VARCHAR(20) | DETERMINISTIC / MACHINE_LEARNING |
| confidence_score | DOUBLE PRECISION? | [0,1], no probabilidad calibrada |
| evidence | JSONB | datos mínimos de detección |
| model_version | VARCHAR(255)? | modelo + revisión/configuración |
| reviewed_by | UUID? | FK accounts |
| reviewed_at | TIMESTAMPTZ? | revisión |
| review_reason | VARCHAR(500)? | motivo |
| created_at | TIMESTAMPTZ | creación |

UNIQUE(case_id,rule_id). Los campos de evidencia/snapshot no se editan al revisar; solo una decisión terminal en V1.

### sanctions

| Campo | Tipo | Restricción / propósito |
|---|---|---|
| id | UUID | PK |
| case_id | UUID | FK moderation_cases, UNIQUE (máximo una por caso) |
| type | VARCHAR(16) | TIMEOUT |
| execution_mode | VARCHAR(16) | OBSERVATION / ACTIVE |
| duration_seconds | INTEGER | 1–1209600 |
| status | VARCHAR(16) | SIMULATED / PENDING / APPLIED / FAILED / UNKNOWN / EXPIRED / REVOKED / CANCELLED |
| reason | VARCHAR(500) | códigos de reglas confirmadas, no texto de chat |
| previous_violations_count | INTEGER | snapshot anteriores confirmadas, mismo ámbito, excluye caso actual |
| created_at | TIMESTAMPTZ | decisión |
| dispatched_at | TIMESTAMPTZ? | intento externo iniciado |
| executed_at | TIMESTAMPTZ? | confirmado por Twitch |
| expires_at | TIMESTAMPTZ? | end_time devuelto por Twitch |
| revoked_at | TIMESTAMPTZ? | revocación confirmada |
| error_code | VARCHAR(100)? | código sanitizado |

SIMULATED siempre execution_mode OBSERVATION, sin fechas de ejecución. PENDING persiste antes de red. Resultado ambiguo se marca UNKNOWN (error_code APPLY_UNKNOWN o REVOKE_UNKNOWN; si fue revocación se conservan fechas de aplicación); recuperar PENDING con dispatched_at tras caída como UNKNOWN. No reenviar automáticamente. EXPIRED es estimación local, no confirmación de ausencia de sanción externa. Una sanción vieja de ACTIVE que ya no es elegible puede registrarse SIMULATED (modo de ejecución OBSERVATION), preservando modo de detección original en case.

### retention_exclusions

| Campo | Tipo | Restricción / propósito |
|---|---|---|
| account_id | UUID | PK compuesta, FK accounts |
| channel_id | UUID | PK compuesta con account_id, FK channel_settings |
| subject_key | CHAR(64) | PK compuesta; HMAC SHA-256 del ID Twitch con clave de entorno |
| created_at | TIMESTAMPTZ | fecha |

Procedimiento administrativo no expuesto como CRUD: localizar y purgar casos reales del usuario en todos los ámbitos pertinentes; crear exclusión por cada ámbito afectado y aplicarla antes de persistir/retener chat (si no puede conservarse evidencia, no se ejecuta sanción); para nuevas configuraciones comprobar también exclusiones globales del sujeto mediante índice subject_key. Se guarda el mínimo necesario para respetar la exclusión. No usar HMAC como anonimización irreversible garantizada.

## 3. Integridad, índices y consultas

- Todas las consultas de negocio usan cuenta autenticada y canal accesible; IDs UUID no sustituyen autorización.
- Índices para casos: `(account_id,channel_id,source,received_at DESC)`, `(account_id,channel_id,source,twitch_user_id,received_at DESC)`, `session_id,status`; para violations: `(rule_id,status)`, para sanctions: `(status,expires_at)`; login de snapshot para búsqueda exacta case-insensitive.
- Crear caso e infracciones en transacción; mínimo una violación verificado por servicio. Revisar bajo bloqueo de fila del caso; actualizar estado y decidir sanción una sola vez. Enviar a Twitch fuera de transacción, con guarda serializada de modo/usuario y registro previo de despacho.
- Claves de historial siempre account+channel+source. Infracciones confirmadas (no número de casos) son la unidad de conteo negativo. Historial no duplica datos; agregación SQL.
- Purga de casos reales con cascada en violations/sanctions; se conservan estadísticas agregadas no identificables cuando sea permitido. No eliminar reglas referenciadas. Los datos sintéticos se pueden limpiar aparte.

## 4. Redis (no forma parte del ER relacional)

| Clave lógica | Tipo | TTL / propósito |
|---|---|---|
| auth:session:{hash} | HASH | 8 h inactividad, límite absoluto 24 h; account_id + CSRF, nunca tokens en browser |
| oauth:state:{hash} | HASH | 10 min, consumo de un uso, vinculado a navegador e intención |
| dedup:{account}:{channel}:{source}:{message_id} | STRING | 24 h, SET NX; PG protege casos históricos |
| repeat:{account}:{channel}:{session}:{source}:{user}:{hash} | ZSET | 120 s, message_id como miembro y tiempo como score; poda/alta/conteo atómicos |
| metrics:{session} | HASH | sesión + 24 h; contadores y flush PG |
| sanction:guard:{channel}:{user} | STRING | lock con expiración y propietario, serializa ejecución local |

La normalización no altera evidencia original. No cachear texto completo de mensajes normales. Hashes temporales y timestamps se purgan. Si Redis no está disponible, rechazar entrada o detener procesamiento; no ejecutar sanciones sin guardas. Dedup TTL de 24 h no garantiza deduplicación eterna de mensajes normales; PG protege casos mientras se retengan. Cola acotada en memoria del proceso, sin garantía de durabilidad tras caída; no usar Redis Streams/Celery para V1.
