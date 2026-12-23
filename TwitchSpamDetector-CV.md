# Twitch Spam Detector | Banco de bullets para CV y entrevista

**Proyecto personal · Desarrollo Full Stack, APIs REST e integración de sistemas**

Selecciona entre cuatro y seis bullets para cada vacante. Conserva las cifras junto al escenario de prueba. Usa los verbos en primera persona cuando describan tu participación directa.

## Selección rápida por vacante

- **Backend e integraciones** — Prioriza el contrato OpenAPI, EventSub, OAuth 2.0, SQL, deduplicación y el resultado de Docker Compose.
- **Análisis y diseño de soluciones** — Prioriza los requerimientos, los casos de uso, los diagramas, la arquitectura, los contratos y los criterios de aceptación.
- **Full Stack** — Combina las ocho pantallas, el cliente REST, la integración con Twitch, el modelo de datos y las pruebas automatizadas.
- **IA aplicada** — Prioriza la inferencia local, la evaluación de modelos, la revisión humana y la comparación de microbatching bajo sobrecarga.

## Bullets para elegir

### Análisis, diseño de soluciones y requerimientos

- Analicé el proceso de moderación de chat y definí 32 requerimientos funcionales, 17 no funcionales y 21 reglas de negocio con criterios de aceptación para la V1.
- Documenté nueve casos de uso con flujos principales y alternativos para autenticación, monitoreo, revisión de infracciones y gestión de sanciones.
- Traducí reglas de negocio en validaciones de permisos, estados de moderación y restricciones de ejecución para prevenir sanciones duplicadas o fuera de vigencia.
- Definí criterios de aceptación medibles para rendimiento, seguridad, privacidad, consistencia de datos y recuperación ante fallos.
- Diseñé un flujo de revisión humana para que el moderador pueda confirmar o descartar cada infracción, consultar evidencia y justificar su decisión.
- Organicé la entrega por fases, desde la especificación funcional y el contrato de API hasta las pruebas de carga y el análisis de resultados.

### Arquitectura, diagramación y documentación técnica

- Diseñé una arquitectura de monolito modular en Python y FastAPI, con módulos de autenticación, canales, monitoreo, detección, moderación, sanciones e historial.
- Separé las integraciones externas de la lógica de negocio mediante adaptadores para Twitch y los modelos locales de inteligencia artificial.
- Elaboré diagramas de arquitectura, flujo de moderación y entidad–relación en Mermaid para documentar componentes, dependencias y reglas de integridad.
- Modelé el ciclo de vida de casos y sanciones mediante estados y transiciones que distinguen revisiones pendientes, acciones confirmadas y resultados inciertos.
- Documenté contratos de API, diccionario de datos, decisiones de arquitectura, despliegue y procedimientos reproducibles de validación de rendimiento.

### Integración entre sistemas, interoperabilidad y eventos

- Integré Twitch OAuth 2.0, Helix API y EventSub mediante HTTPS y WebSockets para autenticar usuarios, consultar permisos y consumir mensajes de chat en tiempo real.
- Implementé el flujo Authorization Code con consentimiento incremental para separar los permisos de lectura del chat y las acciones de moderación.
- Consumí el evento channel.chat.message de Twitch EventSub y normalicé sus datos en un modelo interno de cuenta, canal, usuario y mensaje.
- Gestioné conexiones WebSocket con mensajes de bienvenida, control de inactividad, reconexión y manejo de revocaciones de suscripción.
- Implementé procesamiento asíncrono de eventos con Python asyncio, una cola acotada a 1,000 mensajes y control de sobrecarga.
- Implementé deduplicación de eventos mediante operaciones atómicas en Redis y restricciones de unicidad en PostgreSQL para evitar efectos repetidos.
- Diseñé el tratamiento de límites de peticiones, errores HTTP y respuestas inciertas de Twitch Helix para evitar la repetición automática de sanciones.
- Unifiqué el procesamiento de eventos de Twitch y mensajes sintéticos en el mismo motor de detección para reproducir escenarios de prueba con datos controlados.

### Contratos REST, HTTP, Swagger y OpenAPI

- Diseñé y documenté una API REST versionada con 31 operaciones HTTP en 27 rutas mediante FastAPI y OpenAPI 3.1, incluidas tres operaciones de desarrollo y pruebas.
- Definí contratos de solicitud y respuesta en JSON con esquemas reutilizables, validación mediante Pydantic y documentación interactiva en Swagger UI.
- Implementé endpoints REST para administrar sesiones, revisar infracciones, consultar historiales y obtener estadísticas por canal.
- Desarrollé consultas paginadas con filtros por canal, sesión, usuario, regla, estado, fuente y rango de fechas.
- Estandaricé las respuestas de error con códigos HTTP, mensajes, detalles de validación e identificadores de solicitud para facilitar el diagnóstico.
- Implementé una API de ingestión asíncrona de mensajes sintéticos con respuesta HTTP 202 y conciliación de mensajes aceptados, analizados y pendientes.
- Protegí las operaciones de escritura con tokens CSRF, validación de origen y sesiones almacenadas en Redis mediante cookies HttpOnly.
- Implementé cifrado de credenciales OAuth en reposo con Fernet y autorización por cuenta y canal para proteger el acceso a datos de moderación.

### Modelos de datos, PostgreSQL, SQL y Redis

- Diseñé un modelo relacional de nueve tablas en PostgreSQL con claves primarias y foráneas, restricciones de unicidad e índices parciales.
- Implementé migraciones de base de datos con Alembic y acceso asíncrono a PostgreSQL mediante SQLAlchemy y asyncpg.
- Desarrollé consultas SQL con CTE, JOIN, GROUP BY y agregaciones condicionales para calcular estadísticas e historiales de moderación.
- Implementé transacciones y bloqueos de fila con SELECT FOR UPDATE para mantener la consistencia de las decisiones de revisión concurrentes.
- Diseñé índices únicos parciales para limitar el monitoreo a una sesión abierta por cuenta y una sesión de moderación activa por canal.
- Implementé detección de mensajes repetidos con conjuntos ordenados de Redis, normalización Unicode y una ventana móvil de 60 segundos.
- Utilicé scripts Lua en Redis para deduplicar mensajes y actualizar contadores de manera atómica durante la recepción de eventos.
- Implementé políticas de retención de evidencia, exclusión de usuarios y separación de datos por cuenta, canal y fuente.

### Lenguajes, frameworks y frontend

- Desarrollé una aplicación Full Stack con Python, FastAPI, TypeScript y React que integra monitoreo de chat, revisión de casos y gestión de sanciones.
- Construí ocho pantallas en React y TypeScript con React Router, TanStack Query y Vite para gestionar el flujo de moderación.
- Integré el frontend con la API REST mediante un cliente HTTP tipado con manejo de sesiones vencidas, errores de autorización y protección CSRF.
- Implementé un dashboard con actualización de métricas y actividad reciente cada cinco segundos mientras la pestaña permanece visible.
- Desarrollé formularios de revisión de infracciones con evidencia, puntuaciones de modelos, contexto del canal y confirmación de acciones sensibles.

### Docker, Git y calidad de software

- Integré frontend, backend, PostgreSQL y Redis en Docker Compose con comprobaciones de salud, volúmenes persistentes y dependencias de arranque.
- Configuré una compilación multietapa con Node.js y Nginx para servir React y redirigir solicitudes de la API bajo el mismo origen.
- Gestioné el código fuente con Git en un monorepositorio y organicé los cambios por fases funcionales del proyecto.
- Apliqué análisis estático con Ruff y mypy y mantuve dependencias reproducibles mediante uv.lock y package-lock.json.
- Automaticé la ejecución local de pruebas de carga con k6 y Python, con informes por ejecución en JSON y Markdown.

### Testing y rendimiento

- Validé la aplicación con 56 pruebas automatizadas, incluidas 39 de backend con pytest, 16 unitarias de frontend y una prueba de navegación en Edge con Playwright.
- Implementé pruebas de integración con HTTPX, PostgreSQL y Redis para validar autorización, aislamiento de cuentas, duplicados y cambios de estado.
- Simulé servicios externos de Twitch para probar fallos de red, cambios de permisos y acciones de moderación sin afectar usuarios reales.
- Validé con k6 el procesamiento de 10,000 mensajes sintéticos en diez minutos en Docker Compose, con p95 de 23.04 ms para reglas determinísticas y cero errores de procesamiento.
- Verifiqué en PostgreSQL la unicidad de 2,143 sanciones simuladas durante una prueba de carga de 10,000 mensajes.
- Analicé latencias p50, p95 y p99, rendimiento efectivo, profundidad de cola, tiempos de drenaje y consumo de CPU, RAM y VRAM para identificar degradaciones bajo carga.

### Inteligencia artificial, NLP y optimización

- Integré dos modelos Transformer preentrenados con PyTorch y Hugging Face Transformers para detectar toxicidad y autopromoción en mensajes en español.
- Implementé clasificación zero-shot para detectar invitaciones a otros canales y clasificación supervisada de toxicidad mediante un modelo preentrenado.
- Desarrollé un motor híbrido que combina reglas determinísticas de enlaces y repetición con inferencia local de modelos de lenguaje y revisión humana.
- Evalué los modelos con un corpus sintético en español de 32 ejemplos de validación y 40 de prueba, mediante matrices de confusión, precisión, recall y F1.
- Implementé inferencia concurrente de dos modelos con tiempos de espera y manejo independiente de fallos para mantener disponibles las reglas de moderación.
- Implementé microbatching de hasta cuatro mensajes en PyTorch y CUDA y reduje la latencia p95 de 14.17 s a 422 ms en una comparación de ráfagas de 40 segundos a 2,400 mensajes/min.
- Aumenté un 34.7 % el rendimiento efectivo del motor con ML, de 29.39 a 39.59 mensajes/s, en una prueba comparativa de sobrecarga de 40 segundos con CUDA.

## Cómo explicar las cifras en entrevista

- **Requerimientos.** Las cifras 32, 17 y 21 cuentan elementos especificados. La línea base incluye objetivos experimentales pendientes. Un ejemplo de trazabilidad es RF-011, que exige deduplicación, y su implementación mediante Redis y unicidad persistente.
- **Contrato.** Cada combinación de verbo y ruta cuenta como una operación. GET y PATCH comparten la ruta de configuración. En V1 hay 18 GET, 10 POST y 3 PATCH. Tres POST son exclusivos de desarrollo y pruebas.
- **Integración.** El chat entra por EventSub WebSocket. El panel React consume la API REST y consulta estadísticas cada cinco segundos. La cola interna usa asyncio. Redis gestiona sesiones, contadores y deduplicación.
- **Rendimiento.** El p95 del motor incluye cola y persistencia. El perfil de reglas en Compose completó 10,000 mensajes. La prueba de modelos reales a 1,000 mensajes/min durante diez minutos procesó los 9,929 recibidos, con p95 de 4.328 s y 72 iteraciones sin iniciar. La meta de 2 s sigue abierta.
- **Microbatching.** En la comparación de 40 segundos, ambas configuraciones analizaron 1,601 mensajes. La reducción del 97 % corresponde a la latencia p95 de esa ráfaga. Cada configuración se midió una vez.
- **IA.** El trabajo cubrió selección, integración, evaluación e inferencia de modelos preentrenados. Los resultados de ML pasan por revisión humana. La validación manual con Twitch cubrió OAuth y chat en observación. Las sanciones se probaron en simulación.

## Cobertura de los criterios de la entrevista

La documentación respalda análisis y diseño, requerimientos, diagramación, contratos REST y de eventos, interoperabilidad, SQL, arquitectura, Git, Docker, testing e IA. Para metodología Agile, code review, mentoría técnica y colaboración multidisciplinaria, añade una experiencia concreta solo si participaste en ella. Para Kubernetes, Cloud o CI/CD con Jenkins, utiliza otro proyecto donde hayas trabajado con esas herramientas.

## Inventario de operaciones REST propias

Prefijo común `/api/v1`. El inventario incluye las tres operaciones de desarrollo y pruebas. Las comprobaciones adicionales `GET /health` y `GET /health/ready` quedan fuera del prefijo versionado.

| Método | Ruta relativa | Función |
|---|---|---|
| GET | `/auth/twitch/login` | Iniciar el flujo OAuth 2.0 de Twitch. |
| POST | `/auth/twitch/authorize-moderation` | Solicitar consentimiento adicional para moderar. |
| GET | `/auth/twitch/callback` | Validar el retorno de Twitch y establecer la sesión. |
| GET | `/auth/me` | Consultar identidad, permisos concedidos y token CSRF. |
| POST | `/auth/logout` | Cerrar la sesión y detener el monitoreo de la cuenta. |
| POST | `/channels/resolve` | Resolver el canal por login o URL y asociarlo con la cuenta. |
| GET | `/channels/{channel_id}/permissions` | Verificar permisos y rol en el canal. |
| GET | `/channels/{channel_id}/settings` | Consultar contexto, términos y excepciones del canal. |
| PATCH | `/channels/{channel_id}/settings` | Actualizar la configuración de moderación. |
| GET | `/catalogs/rules` | Consultar reglas y duraciones de sanción. |
| POST | `/monitoring-sessions` | Iniciar el monitoreo en observación. |
| GET | `/monitoring-sessions` | Listar sesiones con filtros y paginación. |
| GET | `/monitoring-sessions/{session_id}` | Consultar estado, conexión y modo de una sesión. |
| POST | `/monitoring-sessions/{session_id}/stop` | Detener el monitoreo y cancelar acciones pendientes elegibles. |
| PATCH | `/monitoring-sessions/{session_id}/mode` | Cambiar entre observación y moderación activa. |
| GET | `/monitoring-sessions/{session_id}/statistics` | Consultar contadores, resultados y pendientes. |
| POST | `/monitoring-sessions/{session_id}/messages` | Encolar un mensaje sintético para probar el motor. Solo desarrollo y pruebas. |
| POST | `/dev/session` | Crear una sesión sintética. Solo desarrollo y pruebas. |
| GET | `/moderation-cases` | Buscar casos por canal, sesión, usuario, regla, estado, fechas y fuente. |
| POST | `/moderation-cases` | Crear un caso sintético directamente. Solo desarrollo y pruebas. |
| GET | `/moderation-cases/{case_id}` | Consultar evidencia, infracciones y contexto de un caso. |
| PATCH | `/moderation-cases/{case_id}/violations/{violation_id}` | Confirmar o descartar una infracción con motivo de revisión. |
| POST | `/sanctions` | Solicitar una sanción para un caso elegible. |
| GET | `/sanctions` | Listar y filtrar sanciones. |
| GET | `/sanctions/{sanction_id}` | Consultar estado, duración y fechas de una sanción. |
| POST | `/sanctions/{sanction_id}/revoke` | Solicitar la revocación de un timeout propio verificable. |
| GET | `/channels/{channel_id}/users` | Buscar usuarios por login o ID dentro de un canal. |
| GET | `/channels/{channel_id}/users/{user_id}/history` | Obtener el resumen de actividad del usuario. |
| GET | `/channels/{channel_id}/users/{user_id}/violations` | Consultar infracciones del usuario con filtros. |
| GET | `/channels/{channel_id}/users/{user_id}/sanctions` | Consultar sanciones del usuario. |
| GET | `/health` | Comprobar la disponibilidad de las dependencias de la API. |

## Integraciones externas

| Interfaz de Twitch | Uso |
|---|---|
| `GET /oauth2/authorize` | Solicitar autorización mediante el navegador. |
| `POST /oauth2/token` | Intercambiar el código y renovar tokens. |
| `GET /oauth2/validate` | Validar identidad y permisos concedidos. |
| `GET /helix/users` | Resolver usuarios y canales. |
| `GET /helix/moderation/channels` | Consultar los canales moderados por la cuenta. |
| `POST /helix/eventsub/subscriptions` | Suscribirse al evento de chat. |
| `GET /helix/moderation/banned` | Consultar el estado de una sanción. |
| `POST /helix/moderation/bans` | Solicitar un timeout temporal. |
| `DELETE /helix/moderation/bans` | Revocar una acción verificable. |
| `wss://eventsub.wss.twitch.tv/ws` | Recibir eventos de chat, reconexiones y revocaciones. |

## Evidencia del repositorio

- [Requerimientos y reglas de negocio](docs/requirements.md)
- [Casos de uso, arquitectura y diagramas de flujo](docs/spec.md)
- [Modelo entidad–relación y diccionario de datos](docs/database.md)
- [Contrato OpenAPI 3.1](docs/openapi.yaml)
- [Esquema SQL](docs/schema.sql)
- [Evaluación de los modelos y limitaciones](docs/fase-5-resultados.md)
- [Pruebas de carga y resultados de la V1](docs/fase-6-resultados.md)
- [Pruebas y recorrido del frontend](frontend/README.md)
