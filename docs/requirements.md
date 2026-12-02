# Twitch Spam Detector — Requerimientos V1

**Versión:** 1.0 · **Fecha:** 2026-11-30 · **Estado:** línea base de planeación; implementación y validación pendientes.

Los requerimientos marcados como MVP son obligatorios; los experimentales no bloquean la entrega. Las decisiones y límites se detallan en [spec.md](spec.md). Los criterios se prueban con Pytest/HTTPX, fixtures sintéticos y k6.

## 1. Requerimientos funcionales (RF)

| ID | Requerimiento | Criterio de aceptación |
|---|---|---|
| RF-001 | Iniciar sesión con Twitch mediante OAuth 2.0 Authorization Code. | Un callback válido crea/recupera una cuenta y establece sesión; state inválido se rechaza; no se exponen tokens. |
| RF-002 | Consultar identidad y cerrar sesión. | GET /auth/me devuelve cuenta y token CSRF, no tokens Twitch; logout invalida sesión y detiene monitoreo de esa cuenta. |
| RF-003 | Resolver un canal por login o URL de canal Twitch. | Se obtiene el ID externo y el interno, sin descargar la URL ingresada; canal inexistente devuelve 404. |
| RF-004 | Consultar y ampliar autorización de moderación. | Se comprueban scopes y propiedad/rol; se solicita consentimiento adicional cuando falte; una cuenta sin permiso no activa ACTIVE. |
| RF-005 | Consultar/editar configuración privada por cuenta y canal. | Contexto, términos contextuales y allowlist de URLs/dominios se guardan y recuperan; otra cuenta no puede leerlos. |
| RF-006 | Iniciar una sesión de monitoreo de un canal. | Se crea una sesión OBSERVATION; para ACTIVE se realiza transición posterior explícita; solo una abierta por cuenta; fuentes TWITCH y SIMULATED diferenciadas. |
| RF-007 | Detener una sesión. | Se cierra la suscripción, se invalida la ejecución de sanciones pendientes y se conservan estadísticas permitidas. |
| RF-008 | Cambiar de modo durante una sesión. | ACTIVE requiere fuente TWITCH, permisos vigentes y exclusividad de moderación activa del canal en la app; OBSERVATION bloquea nuevas llamadas de sanción. |
| RF-009 | Recibir chat en vivo vía EventSub WebSocket. | Un evento válido se normaliza con identificadores de canal, usuario y mensaje; se manejan reconexiones y revocaciones; no se promete recuperar mensajes perdidos. |
| RF-010 | Simular entradas para desarrollo y pruebas. | Un mensaje sintético pasa por el mismo pipeline; solo en entorno dev/test; nunca llama a Helix para sancionar. |
| RF-011 | Evitar procesar duplicados. | Reentregar un mismo mensaje no incrementa reincidencia ni genera otra sanción en el mismo ámbito de cuenta/canal/fuente; Redis + unicidad persistente de casos. |
| RF-012 | Detectar enlaces no autorizados (regla 1). | Un enlace HTTP(S)/www fuera de allowlist produce infracción; dominio exacto permitido no la produce; no se visitan enlaces. |
| RF-013 | Detectar toxicidad en español (regla 2). | Modelo local devuelve puntuación/evidencia; candidatos se revisan antes de sancionar; insulto contextual inocente puede descartarse. |
| RF-014 | Detectar autopromoción/promoción no solicitada de canales (regla 3). | Mensaje que invita a seguir/suscribirse a otro canal puede generar candidato; una mención neutral no debe tratarse automáticamente como promoción. |
| RF-015 | Detectar repetición (regla 4). | El cuarto mensaje normalizado idéntico del mismo usuario en una ventana móvil de 60 s genera infracción; otros usuarios/canales no comparten contador. |
| RF-016 | Consultar catálogo de cuatro reglas. | GET /catalogs/rules devuelve IDs 1–4 y duración; no existen operaciones HTTP para modificarlo. |
| RF-017 | Registrar casos con una o más infracciones. | Un caso y sus infracciones se guardan en una transacción; no se repite rule_id; mensajes sin detección no se guardan en PostgreSQL. |
| RF-018 | Consultar casos con filtros y paginación. | Se filtra por canal, sesión, usuario, regla, estado, fechas y fuente; el detalle incluye evidencia y resultado. |
| RF-019 | Confirmar o descartar infracciones pendientes. | Se registra decisión y revisor; se recalcula estado del caso; un descarte no incrementa historial negativo. |
| RF-020 | Calcular duración de timeout. | Se suman una sola vez las duraciones snapshot de infracciones confirmadas; 1+2 produce 11700 s; cero confirmadas implica ninguna sanción. |
| RF-021 | Registrar sanciones simuladas. | En OBSERVATION, un caso resuelto con infracciones confirmadas produce SIMULATED; cambiar a ACTIVE no lo ejecuta. |
| RF-022 | Aplicar timeout real. | Solo casos elegibles de ACTIVE, fuente TWITCH, reglas confirmadas, permisos vigentes y sin conflicto conocido; se envía duración positiva a Helix y se registra resultado. |
| RF-023 | Gestionar errores de sanciones. | Fallos explícitos, rate limits y resultados inciertos se distinguen; no hay reintento ciego que extienda un timeout. |
| RF-024 | Consultar sanciones con filtros y detalle. | Se muestran duración, modo, estado, usuario/caso y fechas; simulaciones no se cuentan como reales. |
| RF-025 | Revocar un timeout propio vigente cuando pueda verificarse. | Se comprueba que sigue siendo la acción propia y no un baneo/timeout ajeno; si no es verificable, se rechaza y se indica gestionar en Twitch. |
| RF-026 | Consultar historial de usuarios por canal. | Se busca por login o ID; se muestran casos, infracciones confirmadas y descartadas y sanciones separadas por fuente/modo. |
| RF-027 | Consultar métricas de sesión. | Mensajes recibidos, únicos, analizados, errores, descartes por sobrecarga, pendientes de proceso, casos y sanciones por estado; resultados conciliables. |
| RF-028 | Mostrar actividad reciente en dashboard. | React consulta estadísticas y casos cada 5 s mientras está visible; pausa polling fuera de pantalla; nunca muestra datos de otra cuenta. |
| RF-029 | Proporcionar ocho pantallas React. | Login, selección de canal, dashboard, casos, sanciones, historial, reglas y ajustes; manejo de carga, vacío y error. |
| RF-030 | Gestionar retención y exclusión de datos de chat. | Un procedimiento de operador permite localizar, suprimir y evitar retención futura solicitada; se purgan evidencias vencidas y se respetan restricciones de Twitch. Si no puede conservarse evidencia necesaria, no se ejecuta sanción. |
| RF-031 | Usar contexto manual del stream. | Se guarda contexto y se muestra en revisión; si la segunda etapa contextual no resulta viable, no se promete comprensión automática y ML queda sujeto a revisión humana. |
| RF-032 | Evaluación contextual automática (experimental). | Un modelo que acepte contexto se compara contra clasificación aislada con corpus sintético; no habilita sanciones automáticas de ML en V1. |

## 2. Requerimientos no funcionales (RNF)

| ID | Categoría | Requerimiento / criterio verificable |
|---|---|---|
| RNF-001 | Rendimiento determinístico | Sostener 1,000 mensajes únicos/min por 10 min (10,000) en Docker Compose, sin ML real, p95 del motor ≤100 ms, errores internos <1%, cero pérdida silenciosa, cero sanciones duplicadas. |
| RNF-002 | Rendimiento ML (experimental) | Mismo perfil con modelos reales, meta 1,000/min y p95 extremo a extremo ≤2 s incluyendo cola; medir throughput final, backlog, errores, CPU/RAM y latencias. No confundir stub con inferencia real. |
| RNF-003 | Sobrecarga | Cola acotada; contabilizar rechazos/saltos ML y no confirmar por fallo; sin descartes por saturación para aprobar RNF-001. Medir recuperación y drenaje. |
| RNF-004 | Seguridad | Sesiones opacas en Redis, cookie HttpOnly/SameSite=Lax/Secure en HTTPS, CSRF en mutaciones, state OAuth de un uso, rotación de sesión, TTL, sin JWT propio. |
| RNF-005 | Autorización | Consultas y mutaciones filtradas por account_id derivado de sesión, no del body; pruebas de acceso horizontal entre dos cuentas; permiso Twitch revalidado para acciones. |
| RNF-006 | Secretos | Tokens OAuth cifrados autenticadamente en reposo, clave fuera de BD/repo, secrets por entorno; no tokens en logs/responses; Redis/PG privados. |
| RNF-007 | Transporte | HTTPS en despliegue, frontend/backend mismo origen preferido; CORS allowlist exacta en dev si se usa origen distinto; nunca wildcard con credenciales. |
| RNF-008 | Privacidad | Solo conservar datos necesarios; chat real no se usa para entrenamiento ni se publica; retención propuesta 7 días para casos reales, sujeta a términos vigentes; purga y opt-out operables. |
| RNF-009 | Consistencia | Transacciones PostgreSQL, constraints únicas, locks/guardas por sesión y usuario, sanción persistida antes de llamar API; estados explícitos ante incertidumbre. |
| RNF-010 | Disponibilidad local | Recuperar WebSocket según protocolo, backoff, detenerse al revocar token; mostrar interrupciones. No prometer SLA ni entrega exactamente una vez de Twitch. |
| RNF-011 | Mantenibilidad | Monolito modular, repositorio único, límites entre módulos, adaptadores Twitch/ML, Ruff/mypy, dependencias bloqueadas con uv.lock y lockfile npm. |
| RNF-012 | Portabilidad | Docker Compose levanta frontend/backend/PostgreSQL/Redis; un proceso backend para MVP; modelos cacheados en volumen; .env.example sin secretos. |
| RNF-013 | Observabilidad | Logs estructurados con request_id/session_id, latencias, cola y errores por etapa; nunca texto de chat/token en logs ordinarios. |
| RNF-014 | Pruebas | Pytest unitario e integración con PG/Redis, mocks de Helix y pruebas de estados/aislamiento; k6 reproducible y reporte de hardware/versiones. |
| RNF-015 | Calidad ML | Corpus español etiquetado independiente, matrices de confusión y precision/recall/F1 por regla; objetivo experimental precision ≥95% en candidatos de alta confianza, reportar cobertura y tamaño del corpus; no automatizar sanción ML en V1. |
| RNF-016 | API | OpenAPI único, respuestas JSON coherentes, errores estructurados, timestamps UTC, paginación max 100, documentación Swagger en dev. |
| RNF-017 | UX | Navegación accesible por teclado, contraste legible, estado visible de modo y permisos, confirmación explícita al activar ACTIVE. |

## 3. Reglas de negocio (RN)

| ID | Regla |
|---|---|
| RN-001 | Catálogo fijo: 1 UNAUTHORIZED_LINK=900 s; 2 TOXICITY=10800 s; 3 SELF_PROMOTION=1800 s; 4 MESSAGE_REPETITION=300 s. IDs SMALLINT, cambios por migración y código. |
| RN-002 | Allowlist inicial vacía; dominios exactos (sin subdominios implícitos), URLs exactas normalizadas; no seguir redirecciones, no hacer fetch de links. Un mensaje con múltiples enlaces incumple regla 1 una sola vez. |
| RN-003 | Toxicidad es agresión dirigida, no mera grosería ni nombre propio. Ambigüedad o error de ML no confirma infracción. |
| RN-004 | Promoción no solicitada de otro canal mediante invitación explícita o equivalente semántico; mencionar/recomendar neutralmente no basta. Permitir URL no exime regla 3. |
| RN-005 | Repetición: normalización Unicode NFKC, casefold y espacios; ventana (t−60 s,t] por cuenta/canal/sesión/fuente/usuario/hash; cuarto y posteriores mientras excedan 3. Usar reloj de recepción monotónico en el procesamiento ordenado, sin contar duplicados. |
| RN-006 | Un caso por cuenta/canal/fuente/message_id; máximo una infracción por regla por caso. Un caso puede infringir reglas 1 y 3 simultáneamente y ambas suman. |
| RN-007 | Estado de caso derivado: PENDING_REVIEW si alguna infracción pendiente; CONFIRMED si todas resueltas y alguna confirmada; DISMISSED si todas descartadas. |
| RN-008 | No crear sanción hasta resolver todas las infracciones; duración = suma snapshot de confirmadas; una sanción por caso, sin multiplicadores de historial; rango 1–1209600 s y máximo V1 13800 s con catálogo inicial. |
| RN-009 | OBSERVATION predeterminado; SIMULATED nunca se convierte en real. Fuente SIMULATED solo admite OBSERVATION. |
| RN-010 | Modo y mode_epoch al recibir mensaje son inmutables; ACTIVE solo si coinciden con sesión abierta actual al despachar. Cambios de modo/stop cancelan trabajos no despachados; llamadas ya enviadas no pueden deshacerse automáticamente. |
| RN-011 | Solo timeout; duración 0 o ausente prohibida. Sin baneo permanente, advertencia, borrado de mensaje, escalado por reincidencia. |
| RN-012 | ML siempre PENDING_REVIEW; determinísticas confiables pueden confirmarse automáticamente. No se sanciona por fallo o baja certeza. |
| RN-013 | En ACTIVE, casos exclusivamente determinísticos resueltos pueden despacharse automáticamente. Casos revisados manualmente requieren POST /sanctions explícito y antigüedad máxima de 5 min desde recepción. El límite de 5 min también rige autoenvíos. Casos caducados o de otra época solo generan registro simulado, nunca real. |
| RN-014 | No aplicar a propietario, identidad autenticada ni moderadores identificados; si hay conflicto conocido con sanción externa o timeout vigente propio, cancelar sin acumular; no gestionar baneos externos. |
| RN-015 | APPLIED únicamente tras respuesta positiva de Helix; FAILED para rechazo inequívoco del despacho, UNKNOWN para resultado incierto de aplicación o revocación (error_code indica etapa; sin reintento automático), EXPIRED es vencimiento estimado, REVOKED solo tras confirmación. Un rechazo inequívoco de revocación mantiene APPLIED. |
| RN-016 | Revocación real solo para sanción propia APPLIED vigente y comprobación de estado externo coincidente; si no se puede verificar (p.ej. cuenta moderadora sin lectura suficiente), 409 y gestión manual en Twitch. No hay garantía de atomicidad frente a acciones externas concurrentes. |
| RN-017 | Historial derivado de casos e infracciones, separado por fuente; solo confirmadas cuentan como negativas; revisión no modifica evidencia original. |
| RN-018 | Una sesión abierta por cuenta, una ACTIVE abierta por canal en la app. Configuración e historial aislados por cuenta y canal. |
| RN-019 | No guardar mensajes normales en PG; evidencias solo necesarias; purga/opt-out prevalecen sobre conservación histórica, no hacer dataset público. |
| RN-020 | OAuth con lectura inicial; ACTIVE exige scope moderator:manage:banned_users y rol; para verificar otros canales pedir user:read:moderated_channels. Token inválido detiene actividad real. |
| RN-021 | Contexto y términos informan el análisis, nunca son excepción automática; snapshots de contexto no deben incluir tokens ni datos innecesarios. |

**Nota:** los tiempos, umbrales, TTL y límites anteriores son una propuesta de ingeniería para el MVP, no resultados medidos ni requisitos de Twitch salvo donde se indica en spec.md.
