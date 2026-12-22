# Twitch Spam Detector — Software Specification V1

**Versión:** 1.0 · **Fecha:** 2026-11-30 · **Estado:** línea base propuesta para iniciar fase 2.

## 1. Visión y objetivo

Aplicación web de moderación de chats Twitch en español. Detecta cuatro categorías de infracción con reglas determinísticas y modelos locales preentrenados, registra casos y permite calcular o ejecutar timeouts. Observation Mode es el modo predeterminado para evaluación sin efectos externos. Objetivo de entrega: cuatro semanas de desarrollo; no es una garantía de calendario ni de rendimiento.

Fuentes normativas internas: [requerimientos RF/RNF/RN](requirements.md), [modelo ER](database.md), [contrato OpenAPI único](openapi.yaml) y [DDL de referencia](schema.sql). Los IDs RF/RNF/RN se mantienen estables. Si cambia una decisión, actualizar los documentos juntos.

## 2. Alcance

Incluye OAuth Twitch, selección por URL/login, una sesión simultánea por cuenta, aislamiento entre cuentas, catálogo fijo, cuatro detectores, casos y revisión, historial, sanciones TIMEOUT, métricas, modo simulación local, Observation/Active Mode, contexto manual y UI React. Soporte de almacenamiento multicanal; pruebas iniciales con un canal. Una sesión ACTIVE por canal en la aplicación. No se ofrece plataforma SaaS de alto volumen.

Excluye baneos permanentes, advertencias, borrado de mensajes, Bits/donaciones/TTS, video/audio/transcripciones, investigación web del stream, flooding distinto a repetición, otras reglas, entrenamiento/fine-tuning, RAG, LLM remoto de pago, microservicios, Kafka, Kubernetes, roles personalizados, CRUD de catálogo y registro por email/password. Contextualización automática mediante modelo secundario es experimental, no bloqueante. No se envían mensajes al chat.

## 3. Actores y conceptos

- Operador: propietario o cuenta Twitch autenticada que observa un canal; puede revisar casos, editar su configuración, iniciar/detener análisis. Para ACTIVE debe ser propietario o moderador vigente.
- Usuario del chat: emite mensajes; no tiene cuenta propia en la app.
- Twitch: proveedor de identidad, eventos y acciones; Hugging Face: origen de modelos descargados, no receptor de mensajes de chat en V1.
- Sesión de monitoreo: período entre inicio y stop/fallo, independiente de si el stream está en vivo. Modo puede cambiar; época se incrementa para invalidar trabajos previos.
- Fuente TWITCH vs SIMULATED: entrada real o sintética; no se confunde con modo OBSERVATION vs ACTIVE.

## 4. Requerimientos y catálogo

Ver [requirements.md](requirements.md). Catálogo fijo (seed Alembic):

| ID | Código | Detector | Timeout |
|---:|---|---|---:|
| 1 | UNAUTHORIZED_LINK | parser URL/allowlist | 900 s |
| 2 | TOXICITY | ML en español | 10800 s |
| 3 | SELF_PROMOTION | ML / zero-shot | 1800 s |
| 4 | MESSAGE_REPETITION | normalización + Redis ZSET | 300 s |

Solo infracciones confirmadas suman, una vez por regla; 1+3=2700 s, todas=13800 s (3h50). No acumulación entre casos ni por historial. No confundir alta puntuación con certeza; ML requiere revisión humana en V1. Tiempos propuestos, revisar proporcionalidad tras pruebas en Observation Mode.

## 5. Flujo de casos y sanciones

```mermaid
flowchart TD
    E[EventSub o entrada dev] --> V[Validar y deduplicar]
    V --> Q[Cola acotada]
    Q --> D[Enlaces y repetición]
    Q --> M[Clasificadores ML]
    D --> A[Agregar resultados]
    M --> A
    A --> B{Hay candidato?}
    B -- No --> N[Actualizar métricas]
    B -- Sí --> C[Persistir caso e infracciones]
    C --> R{Hay revisión pendiente?}
    R -- Sí --> H[Revisión humana]
    H --> R
    R -- No --> F{Hay confirmadas?}
    F -- No --> X[Descartar]
    F -- Sí --> T[Calcular timeout]
    T --> G{Elegible para ACTIVE?}
    G -- No --> S[Registrar simulación]
    G -- Sí --> P[Guardar PENDING antes de red]
    P --> U[Helix: timeout positivo]
    U --> Z[APPLIED / FAILED / UNKNOWN]
```

Estados de infracción: PENDING_REVIEW -> CONFIRMED o DISMISSED, terminales en V1. Las determinísticas inequívocas se confirman directamente; las ML candidatas siempre pendientes. Caso materializa el estado agregado definido en RN-007. Evidencia y snapshots permanecen inmutables hasta purga por privacidad. Caso pendiente puede mostrar duración potencial, no sanción aplicada.

Estados de sanción: SIMULATED es terminal. PENDING -> APPLIED / FAILED / UNKNOWN / CANCELLED. APPLIED -> EXPIRED (estimación local), REVOKED tras confirmación externa o UNKNOWN ante revocación incierta (error_code=REVOKE_UNKNOWN). Rechazo inequívoco de revocación conserva APPLIED. No reintentar automáticamente UNKNOWN. Una sanción por caso con duración positiva; acción manual POST /sanctions solo para caso confirmado de ACTIVE vigente de hasta 5 min, con autorización real y sin sanción previa. En casos revisados, no se ejecuta automáticamente: decisión explícita del operador. Los casos exclusivamente determinísticos elegibles pueden sancionarse automáticamente. Si no se ejecuta a tiempo, se puede registrar simulación al vencer elegibilidad; nunca convertir SIMULATED. En modo observación, el servicio registra SIMULATED al terminar revisión. Si no hay confirmadas, no hay sanción.

Guardas: serializar decisión de despacho y cambio de modo mediante lock local de sesión (un proceso MVP). La transición a OBSERVATION espera que se libere la sección de despacho; desde su confirmación no inicia nuevas llamadas sancionadoras. No puede deshacer una petición ya enviada. Ante stop/logout/cambio de época, cancelar pendientes no despachadas. PENDING ya despachadas sin resultado tras reinicio pasan a UNKNOWN. Guardas Redis por canal/usuario impiden colisiones locales; detectar conflictos externos cuando sea posible, pero Helix puede modificar timeouts existentes y no ofrece compare-and-swap: no garantizar ausencia absoluta de carreras con moderadores externos. No sobrescribir sanción externa conocida. Revocación solo si puede verificarse que la acción propia sigue vigente; si no, gestionar manualmente en Twitch. No revocar baneos.

## 6. Casos de uso principales

| UC | Flujo | Alternativa |
|---|---|---|
| UC-01 Conectar | OAuth lectura -> seleccionar canal -> crear OBSERVATION -> recibir chat | Token inválido o canal inaccesible: error sin moderación |
| UC-02 Detectar | Mensaje -> dedup -> reglas -> caso -> simulación si confirmado | Sin detección: solo métricas; ML ambiguo: pendiente |
| UC-03 Revisar | Abrir caso -> confirmar/descartar infracción -> recalcular | Revisión tardía: no sanción real; falso positivo no suma |
| UC-04 Activar | Solicitar permisos -> verificar rol -> confirmación UI -> PATCH mode ACTIVE | Sin scope/rol o canal ocupado: 403/409 |
| UC-05 Sancionar | Caso ACTIVE elegible -> PENDING -> Helix -> APPLIED | Error explícito FAILED; timeout de red UNKNOWN |
| UC-06 Revocar | Consultar sanción propia -> verificar estado externo -> Unban | Conflicto/estado no verificable: 409, gestionar en Twitch |
| UC-07 Consultar | Dashboard -> filtros casos/sanciones -> historial de usuario | Datos ajenos 404; simulados separados |
| UC-08 Detener | POST stop -> cerrar suscripción, cancelar no despachadas | Reconexión fallida/credencial revocada -> FAILED |
| UC-09 Probar carga | Perfil dev/test -> sesión SIMULATED -> k6 -> conciliar resultados | Backpressure explícito, ningún timeout Helix |

## 7. Arquitectura y monorepo

```mermaid
flowchart LR
    UI[React + TypeScript] -->|REST / cookie| API[FastAPI: routers]
    API --> AUTH[Auth / channels / settings]
    API --> MON[Monitoring / moderation / sanctions]
    TW[Twitch EventSub] -->|WebSocket| INT[Adaptador Twitch]
    INT --> MON
    MON --> DET[Detection: reglas + ML]
    DET --> RD[(Redis)]
    MON --> PG[(PostgreSQL)]
    AUTH --> RD
    AUTH --> PG
    MON --> INT
    INT -->|HTTPS Helix| TW
    DET --> HF[Modelos locales HF]
```

Monolito modular (un backend desplegable, no servicios por módulo); React separado como frontend en el mismo repositorio. Docker Compose orquesta cuatro contenedores principales. Un proceso FastAPI para MVP, cola asyncio acotada (propuesta 1000 elementos) y pool limitado para inferencia CPU fuera del event loop, inicialmente microbatch experimental. No guardar textos normales en logs/PG. Si Redis o PG no están disponibles, no sancionar. No prometer entrega duradera ante caída. WebSocket y servicio de monitoreo viven dentro del proceso. Restart marca sesiones abiertas FAILED; usuario reinicia conscientemente. Polling REST, sin SSE en V1.

```text
twitch-spam-detector/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/              # config, db, errors, security, logging
│   │   └── modules/
│   │       ├── auth/
│   │       ├── channels/      # incluye settings
│   │       ├── monitoring/    # sesiones, ingestión, métricas
│   │       ├── rules/         # catálogo de solo lectura
│   │       ├── moderation/    # casos, violations, history
│   │       ├── sanctions/
│   │       ├── detection/     # deterministic/, ml/
│   │       └── integrations/ # twitch/, huggingface/
│   ├── migrations/
│   ├── tests/                # unit/, integration/, fixtures/
│   ├── pyproject.toml
│   ├── uv.lock
│   └── Dockerfile
├── frontend/
│   ├── src/                  # app, pages, features, shared, api
│   ├── package.json
│   ├── package-lock.json
│   └── Dockerfile
├── tests/load/               # k6 scripts + reports (sintéticos)
├── docs/                     # spec.md, requirements.md, database.md, schema.sql, openapi.yaml
├── compose.yaml
├── .env.example
├── .gitignore
└── README.md
```

Capas por módulo según necesidad: router, schemas (Pydantic), service, repository, models, enums. No crear capas vacías ni abstracciones innecesarias. Servicios orquestan dominio; repositorios hacen IO/SQL; integraciones no deciden sanción. Modelos ORM compartidos vía metadata Alembic; módulos se llaman por servicios, no HTTP. Dependencias inyectadas mediante FastAPI. SQLAlchemy 2.x async + asyncpg, redis-py async. Python 3.12 como baseline compatible a verificar con versiones de PyTorch; uv para lock. React+TS+Vite+React Router, npm. PostgreSQL, Redis, Alembic, Pydantic settings, HTTPX, Transformers/PyTorch, Pytest, Ruff, mypy, k6, Docker Compose. Versiones exactas se fijan en fase 2, evitando latest flotante.

Compose: frontend proxy de /api al backend (mismo origen navegador); backend accede PG/Redis por red privada. Vite proxy en dev o CORS exacto si separado. Volúmenes PG y cache modelos HF, Redis solo estado temporal con política de persistencia explícita; no exponer puertos DB al público. `docker compose up --build` como objetivo de arranque; migraciones ejecutadas antes de servir tráfico. Secretos locales por .env ignorado, producción mediante secrets. No se requiere AWS.

## 8. Persistencia

Ver [database.md](database.md) y [schema.sql](schema.sql). UUID para entidades de negocio; IDs SMALLINT catálogo; external IDs strings. Ocho entidades de negocio + tabla mínima de exclusiones de retención. Redis almacena sesiones web, state OAuth, dedup, ventana de repetición, métricas y guardas. No se duplica la entidad usuario de Twitch. Historial derivado de infracciones confirmadas; estadísticas separadas por fuente y modo. PostgreSQL conserva casos necesarios durante retención definida; eliminación de evidencias por privacidad prevalece sobre historial.

## 9. API REST

Contrato único [openapi.yaml](openapi.yaml), OpenAPI 3.1, prefijo `/api/v1`, schemas reutilizables, errores `code,message,request_id,details`, fechas RFC3339 UTC, paginación `page,page_size` max 100, filtros explícitos. Cookies de sesión y header `X-CSRF-Token` en mutaciones; el frontend obtiene CSRF en `/auth/me`. 401 sesión inválida, 403 permisos, 404 recurso no accesible, 409 estado/conflicto, 422 validación, 429 saturación, 502/503 upstream/infra. OAuth redirect 302/303, no tokens en JSON. Resolución de canal usa POST (crea vínculo/configuración); evita side effects de GET. API pública de producto no permite registrar manualmente evidencia ni falsificar detecciones: casos se crean internamente; POST /moderation-cases es exclusivamente dev/test, tal como /dev/session y /monitoring-sessions/{session_id}/messages. Todo lo que pueda producir un efecto Twitch queda prohibido desde fuentes simuladas. API /sanctions POST no acepta duración arbitraria, solo case_id.

## 10. Frontend: ocho pantallas

| Ruta | Elementos / comportamiento |
|---|---|
| /login | Continuar con Twitch, error de autorización; sesión existente redirige a selección/dashboard |
| /channels/select | URL/login, resolver canal, nombre, permisos, elegir modo; default OBSERVATION; si elige ACTIVE, crear primero OBSERVATION y luego solicitar transición confirmada |
| /dashboard | Estado canal/conexión, start/stop, selector modo con confirmación, sesión actual/anterior, métricas, infracciones por regla, actividad, contexto manual editable |
| /cases | Lista paginada con filtros fecha, sesión, fuente, usuario, regla, estado; detalle de caso y evidencia, score, versión, contexto y revisión por infracción; acción explícita de timeout elegible |
| /sanctions | Filtros modo/estado/fecha, simulados vs reales, caso, usuario, duración, fechas, errores, revocar solo elegibles |
| /history | Buscar login/ID en canal, seleccionar usuario, resumen, infracciones y sanciones; separación real/sintético |
| /rules | Catálogo fijo y duración; solo lectura |
| /settings | Cuenta y scopes, canal, cambio modo en sesión, contexto, términos contextuales, allowlist de dominios y URLs, desconectar sesión |

Layout dark inspirado en Twitch: sidebar Dashboard/Casos/Sanciones/Historial/Reglas/Ajustes, header canal y estado. Modo se ve en sidebar y dashboard. Ajustes y dashboard comparten estado/endpoint, no duplicar configuraciones. UI muestra SIMULATED distinto de APPLIED, nunca promete permiso sin validación backend. Polling cada 5s, actividad reciente por casos ordenados. No dashboard público ni exposición de historiales entre cuentas. Estados loading/error/empty y navegación por teclado. Para carga solo usar sesiones sintéticas dev/test; no es pantalla adicional.

## 11. Twitch: integración y seguridad

- Registrar aplicación Twitch, Client ID/Secret solo servidor; redirect URI exacta. Authorization Code Grant con state aleatorio de un uso vinculado al navegador, HTTPS en producción. Token validado y asociado a user_id antes de sesión. Scope inicial `user:read:chat`; para ACTIVE ampliar `moderator:manage:banned_users` y `user:read:moderated_channels` para verificar rol en canales ajenos. Reautorizar conservando scopes anteriores. Cuentas sin permiso solo observan chats accesibles.
- EventSub WebSocket `channel.chat.message` v1: `broadcaster_user_id` objetivo y `user_id` autenticado. Usar user access token de este último. Manejar welcome, keepalive, reconnect/revocation y entrega duplicada; sin replay garantizado. No suscribirse a canales donde el usuario no puede entrar. No leer VOD ni historial pasado.
- Helix Ban User POST `/helix/moderation/bans` con broadcaster_id, moderator_id=identidad token, body data `{user_id,duration,reason}`; duración siempre 1–1209600 s (nunca 0 ni omitida). Unban DELETE solo tras verificación del estado y propietario. No mandar texto original como reason. Rate limits y errores visibles, no retry ciego. Get Moderated Channels para verificar rol (paginado); Get Banned Users tiene restricciones de identidad, por eso revocación no garantizada para moderador tercero.
- Tokens cifrados autenticadamente (p.ej. Fernet con clave de entorno), no hash irreversible porque se deben usar; proteger clave y rotación. Validar en arranque y cada hora; refrescar cuando proceda; invalidación/revocación cierra sesión y detiene monitoreo. Logout detiene monitoreo e invalida cookies/sesiones; limpiar credenciales locales cuando no haya otra sesión válida (V1 una sesión de navegador por cuenta). No prometer revocación de consentimiento remoto en logout; se puede desconectar desde Twitch.
- Sesión opaca aleatoria (>=256 bits) almacenada por hash en Redis. Cookie HttpOnly, Secure en HTTPS, SameSite=Lax, Path=/, sin Domain, rotar al login/reauth; expiración inactiva 8 h y absoluta 24 h. CSRF sincronizado y comprobación Origin en mutaciones; callback OAuth protegido por state. Frontend no usa localStorage para tokens. Validar propiedad de objetos en cada endpoint. Errores sanitizados; no logging de tokens ni chat.
- Chat público sigue siendo dato de terceros. Antes de activar datos reales confirmar términos actuales de Twitch, permiso de uso y mecanismo de privacidad. La política propuesta es retención máxima de casos reales 7 días, menor si términos lo exigen, no publicar logs/datasets, no entrenar con chats reales, no mandar a servicios remotos. Procedimiento administrativo de eliminación/opt-out y limpieza de Redis/PG/backups según aplique; no retener textos de usuarios excluidos ni ejecutar sanciones si no se puede guardar la evidencia necesaria. Si no se confirma cumplimiento, mantener demo solo sintética. La lectura técnica de un chat público no implica permiso ilimitado de almacenar/reutilizarlo.

## 12. ML y rendimiento

La [implementación de fase 5](fase-5-resultados.md) fija revisiones, perfiles y procedimiento de evaluación. Los umbrales de simulación son independientes de los de Twitch. El detalle del caso expone el contexto y términos vigentes al recibirlo para la revisión por infracción. La decisión de un caso revisado en Active requiere solicitar el timeout explícitamente, incluso cuando todas las señales ML se descartaron y queda una infracción determinística confirmada.

Hugging Face: seleccionar modelo español/multilingüe con licencia compatible y versión fijada, cargar localmente, inferencia sin gradientes, benchmark en CPU. Toxicidad: clasificador especializado; publicidad: zero-shot o clasificador preentrenado adecuado. Umbrales de candidato por regla definidos tras evaluación, no inventar probabilidad de acierto. Dataset sintético/licenciado con anotación de menciones neutrales, slang regional, insultos dirigidos y nombres ambiguos. Reportar precision, recall, F1, matriz de confusión y cobertura. Contexto manual y términos ayudan al revisor; segunda evaluación automática solo si modelo soporta inputs contextuales y mejora métricas. No tratar chat/contexto como instrucciones ejecutables. ML no ejecuta sanciones sin revisión humana en V1.

Benchmark k6 con arrival rate constante 1000/min por 10 min, 10000 IDs únicos, fixture distribuido entre reglas y mensajes válidos, casos de duplicación aparte; fijar hardware, modelos, versión, seed y mezcla. Tres perfiles: A determinístico, B pipeline con stub ML (diagnóstico), C pipeline ML real (experimental). No confundir aceptación HTTP 202 con procesamiento terminado: comparar generados, aceptados, duplicados, analizados, errores, descartados, pendientes; medir latencia desde recepción hasta decisión persistida o resultado sin caso, incluyendo cola, no hasta revisión humana/Helix. Drenar cola al final y reportar duración; 1k/min sostenido implica ausencia de backlog creciente. Medir p50/p95/p99, throughput, CPU/RAM y errores. Requerimientos detallados RNF-001/002. Stress 2000/min opcional. No generar tráfico masivo real en Twitch. Si ML no alcanza objetivo, reportar throughput real y reducir alcance de inferencia, no ocultar saltos ni afirmar cumplimiento.

## 13. Testing y criterios de entrega

Pytest unitario: parser de enlaces con dominios engañosos, repetición ventana exacta, suma/dedup reglas, transiciones, false positives contextuales, guardas de permisos. Integración PG/Redis: atomicidad de caso+violations, unicidad, paginación, dos cuentas aisladas, OAuth state/CSRF, expiración, retry/error/UNKNOWN, stop y cambio de modo mientras hay cola, reenvío EventSub, caducidad y purga. HTTPX/mock Helix: duración positiva, identidad de token, error 401/403/429, revocación no verificable, cero llamadas de sanción en OBSERVATION o SIMULATED. React smoke: navegación, cambio modo bloqueado, filtros y estado. k6 perfil A obligatorio y C reportado aunque no alcance meta. Prueba real de timeout solo con canal propio o autorizado y cuenta de prueba voluntaria, nunca sobre usuarios ajenos en experimentos.

Definition of Done V1: arranque documentado; migraciones/seed reproducibles; contrato y código coherentes; cuatro detectores funcionales (ML como candidatos con revisión); Observation seguro; Active con permisos reales y guardas; ocho pantallas mínimas; pruebas críticas verdes; reporte reproducible de carga y calidad ML, limitaciones documentadas; no credenciales/datos reales en repo. Si la prueba real queda bloqueada por términos/permisos, documentar modo sintético y no afirmar integración real validada.

## 14. Roadmap (4 semanas, objetivo)

| Semana | Entrega |
|---|---|
| 1 | Fase 2: monorepo, uv, Compose, FastAPI/PG/Redis, migraciones, catálogo, casos, sanciones, historial y tests |
| 2 | Reglas determinísticas, ingestión, sesión/modes, OAuth, EventSub, Helix y guardas; pruebas sintéticas y canal autorizado |
| 3 | Selección de dos modelos, dataset evaluación, revisión, rendimiento; contexto automático solo si hay capacidad |
| 4 | React ocho pantallas mínimas, integración, k6, hardening, README y evidencia de portafolio |

Prioridad si falta tiempo: mantener seguridad y Observation; reducir refinamiento visual y dejar evaluación contextual automática como experimental. No añadir microservicios, entrenamiento o más reglas. La fase 1 queda lista para revisión de esta línea base, no implica implementación.

## 15. Decisiones propuestas pendientes de validar

- 7 días de retención, 60 s de ventana, 4.ª repetición, 5 min de elegibilidad, 5 s polling, 8/24 h sesión, TTL Redis y 1000 cola: valores iniciales ajustables tras pruebas.
- ML siempre revisión manual, incluso alta confianza: decisión conservadora para proteger usuarios; evaluar precisión antes de considerar V2 automática.
- Modelos y hardware no seleccionados; rendimiento, precisión y permisos reales no probados. Revocación condicionada a verificación externa; no prometer revocación de terceros.
- POST /channels/resolve en vez de GET por persistencia; POST /moderation-cases exclusivamente dev/test; ninguna API de crear evidencia real arbitraria. Exclusion retention como tabla técnica, no nueva pantalla.
- Revalidar acuerdo de Twitch vigente antes de uso real; el texto completo de la versión actual no estuvo disponible en consulta, por lo que esta especificación no certifica cumplimiento legal.

## 16. Referencias oficiales consultadas (2026-11-30)

- Twitch OAuth: https://dev.twitch.tv/docs/authentication/getting-tokens-oauth/
- Validación y refresh: https://dev.twitch.tv/docs/authentication/validate-tokens/ ; https://dev.twitch.tv/docs/authentication/refresh-tokens/
- EventSub chat: https://dev.twitch.tv/docs/eventsub/reference/chat/ ; https://dev.twitch.tv/docs/eventsub/handling-websocket-events/
- Helix moderación: https://dev.twitch.tv/docs/api/reference/moderation/ ; scopes: https://dev.twitch.tv/docs/authentication/scopes/
- Developer agreement: https://www.twitch.tv/p/en/legal/developer-agreement/ (revisar términos completos antes de datos reales)
