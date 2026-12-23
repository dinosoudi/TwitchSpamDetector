# Twitch Spam Detector | Banco de logros para CV y entrevista

**Proyecto personal · Backend en Python, desarrollo Full Stack e inteligencia artificial aplicada**

## Versión breve para el CV

### Twitch Spam Detector · Moderación de chat en tiempo real con Python y NLP

*Python, FastAPI, Hugging Face Transformers, PyTorch, CUDA, PostgreSQL, Redis, React, TypeScript, Docker Compose y k6.*

- Desarrollé una plataforma de moderación en tiempo real con FastAPI y React, integrada con Twitch mediante OAuth 2.0, EventSub y Helix API.
- Evalué cinco modelos preentrenados de Hugging Face en distintas tareas de clasificación de texto y seleccioné TextDetox V2 para toxicidad y Horizon Labs para autopromoción mediante clasificación *zero-shot*.
- Integré ambos modelos con PyTorch y CUDA en un motor que combina reglas de enlaces y repetición con revisión humana de las alertas de IA.
- Medí la calidad de ambos detectores con matrices de confusión, precisión, recall y F1 sobre un corpus sintético en español de 32 ejemplos de validación y 40 de prueba.
- Reduje un 97 % la latencia p95 del motor con IA, de 14.17 s a 422 ms, al agrupar hasta cuatro mensajes por inferencia durante una prueba de sobrecarga de 40 s a 2,400 mensajes/min.

## Selección rápida por vacante

Elige entre cuatro y seis viñetas y conserva las condiciones de cada medición. El bloque anterior prioriza Python e IA. Para otras vacantes, sustituye una o dos viñetas por las del apartado correspondiente.

- **Backend Python e integraciones** — Destaca FastAPI, asyncio, Pydantic, OpenAPI, EventSub, SQLAlchemy, deduplicación y la prueba de 10,000 mensajes con reglas determinísticas.
- **IA aplicada y NLP** — Destaca la selección de modelos en Hugging Face, la comparación de hipótesis, los falsos positivos, la evaluación por regla y el rendimiento de la inferencia con CUDA.
- **Full Stack** — Combina las ocho pantallas, el cliente REST tipado, la integración con Twitch, el modelo de datos, la revisión humana y las pruebas automatizadas.
- **Análisis y diseño de soluciones** — Prioriza requerimientos, casos de uso, diagramas, arquitectura, contratos y criterios de aceptación.

## Tecnologías de Python por responsabilidad

| Área | Tecnologías y uso |
|---|---|
| API y eventos | Python 3.12, FastAPI, Pydantic y asyncio para validar solicitudes, consumir eventos y controlar la cola de mensajes. |
| Persistencia | SQLAlchemy, asyncpg y Alembic para acceso asíncrono a PostgreSQL y migraciones. Redis para deduplicación y ventanas de repetición. |
| NLP | Hugging Face Hub para seleccionar modelos y Transformers para ejecutar pipelines de clasificación de texto y *zero-shot*. |
| Inferencia local | PyTorch y CUDA para procesar mensajes en GPU, con inferencia concurrente y *microbatching*. |
| Evaluación | Scripts de Python para comparar configuraciones, procesar puntuaciones por etiqueta y calcular métricas de clasificación. |
| Pruebas y calidad | pytest, HTTPX, Ruff, mypy y uv para pruebas, análisis estático y gestión de dependencias. |

## Banco de viñetas por competencia

### Python y procesamiento asíncrono

- Implementé en Python y FastAPI el procesamiento de mensajes de Twitch mediante asyncio, con una cola acotada a 1,000 mensajes y control de sobrecarga.
- Definí esquemas de validación con Pydantic e integré PostgreSQL mediante SQLAlchemy y asyncpg, con migraciones administradas por Alembic.
- Aislé los fallos y tiempos de espera de cada modelo para mantener disponibles los detectores de enlaces y repetición.
- Automaticé la evaluación exploratoria con scripts de Python que procesan mensajes por lotes y generan informes Markdown con los errores de cada clasificador.

### Hugging Face, selección de modelos y NLP

- Exploré cinco modelos preentrenados de Hugging Face Hub para distinguir spam general, agresiones dirigidas y promoción de canales en chats de Twitch.
- Comparé clasificadores especializados y multilingües *zero-shot* con Hugging Face Transformers para identificar qué enfoque se ajustaba a cada regla de moderación.
- Implementé pipelines de clasificación de texto y clasificación *zero-shot* en Python con inferencia local mediante PyTorch y CUDA.
- Seleccioné TextDetox V2 para identificar posibles agresiones y Horizon Labs para detectar invitaciones a otros canales mediante hipótesis en lenguaje natural.
- Comparé hipótesis en español e inglés sobre mensajes en español y evalué el efecto de conservar el texto original o convertirlo a minúsculas.
- Analicé cómo variaban las predicciones ante expresiones informales, mayúsculas, nombres propios, repeticiones de caracteres y palabras ofuscadas.

### Evaluación de modelos y análisis de errores

- Diseñé pruebas con etiquetas independientes por regla para evaluar mensajes que podían contener toxicidad y autopromoción simultáneamente.
- Comparé cuatro configuraciones de Horizon Labs en una prueba exploratoria de autopromoción. Con texto original y un umbral de 0.50, el F1 pasó de 72.7 % con hipótesis en español a 83.3 % con hipótesis en inglés sobre 22 mensajes evaluables.
- Evalué los dos detectores de la V1 con 32 ejemplos de validación y 40 de prueba en español, utilizando matrices de confusión, precisión, recall y F1 por regla.
- Analicé falsos positivos y negativos para distinguir invitaciones a otros canales de menciones neutrales, y agresiones dirigidas de expresiones propias del juego.
- Evalué distintos umbrales y detecté casos en los que aumentar el umbral descartaba invitaciones correctamente identificadas antes de eliminar las falsas alertas.
- Integré la revisión humana por infracción para que el moderador pudiera consultar la evidencia, la puntuación y el contexto antes de confirmar o descartar cada alerta de IA.

### Inferencia y optimización en GPU

- Desarrollé un motor híbrido que combina reglas determinísticas para enlaces y repeticiones con inferencia local de dos modelos Transformer y revisión humana.
- Implementé inferencia concurrente de dos modelos con tiempos de espera y manejo independiente de fallos para mantener disponibles las reglas de moderación.
- Implementé *microbatching* de hasta cuatro mensajes con PyTorch y CUDA y reduje la latencia p95 de 14.17 s a 422 ms en una comparación de ráfagas de 40 s a 2,400 mensajes/min.
- Aumenté un 34.7 % el rendimiento efectivo del motor con ML, de 29.39 a 39.59 mensajes/s, en la misma prueba comparativa de sobrecarga con CUDA.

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

## Cómo explicar la evaluación de modelos en entrevista

### Respuesta breve

> En Twitch Spam Detector probé cinco modelos preentrenados de Hugging Face. Empecé con detección de spam general, pero encontré que un anuncio de venta de seguidores y una invitación a otro canal tienen implicaciones distintas para el moderador. Separé el problema en dos tareas. Usé TextDetox para toxicidad y Horizon con clasificación zero-shot para autopromoción. Comparé hipótesis en dos idiomas, probé la normalización del texto y revisé los falsos positivos. Integré ambos modelos en Python con PyTorch y CUDA. Cada alerta de IA pasa por revisión humana.

### Qué aportó cada modelo

Los cinco modelos se exploraron en etapas distintas. La comparación directa se hizo entre configuraciones aplicadas a la misma tarea y al mismo conjunto de mensajes.

| Modelo de Hugging Face | Tarea y hallazgo |
|---|---|
| `telecomsxchange/OpenTextShield` | Clasificador de SMS. Marcó un falso premio como spam, pero dejó pasar ofertas de seguidores. Motivó revisar la diferencia de lenguaje entre SMS y Twitch. |
| `MoritzLaurer/mDeBERTa-v3-base-mnli-xnli` | Clasificación *zero-shot*. Cambiar las hipótesis modificó el equilibrio entre detecciones y falsas alertas sin ajustar los pesos. |
| `tanaos/tanaos-spam-detection-spanish` | Clasificación de spam. La risa en mayúsculas recibió un score de 98.69 % y en minúsculas de 3.43 %. Esto motivó las pruebas de robustez. |
| `Horizon-Labs/multilingual-zeroshot-base` | Seleccionado para autopromoción. Permitió definir la tarea mediante hipótesis de invitación a otro canal y contrastarla con una conversación sin invitación. |
| `textdetox/xlmr-large-toxicity-classifier-v2` | Seleccionado para toxicidad. El sistema utiliza la puntuación de la clase positiva y envía las alertas al moderador para su revisión. |

### Cómo comparé los clasificadores de spam

Usé los pipelines `text-classification` y `zero-shot-classification` de Transformers. Recuperé el score de la etiqueta positiva por su nombre, ya que el orden de las predicciones cambia por mensaje. En el primer ejercicio agrupé spam y phishing como señales de spam general. El cuadro compara resultados dentro de cada ronda, con un corte de 0.50 y sin los mensajes ambiguos.

| Ronda | Modelo y configuración | VP | FP | VN | FN | F1 |
|---|---|---:|---:|---:|---:|---:|
| 9 evaluables | OpenTextShield | 1 | 0 | 5 | 3 | 40.0 % |
| 9 evaluables | mDeBERTa con etiquetas generales | 0 | 1 | 4 | 4 | 0.0 % |
| 9 evaluables | mDeBERTa con hipótesis descriptivas, tanto en español como en inglés | 4 | 4 | 1 | 0 | 66.7 % |
| 13 evaluables | Tanaos | 3 | 5 | 4 | 1 | 50.0 % |
| 13 evaluables | Horizon con etiquetas generales | 3 | 2 | 7 | 1 | 66.7 % |
| 13 evaluables | Horizon con hipótesis descriptivas en español | 3 | 1 | 8 | 1 | 75.0 % |
| 13 evaluables | Horizon con hipótesis descriptivas en inglés | 4 | 3 | 6 | 0 | 72.7 % |
| 13 evaluables | Horizon con hipótesis explícitas sobre la intención del autor | 2 | 1 | 8 | 2 | 57.1 % |

En el primer ejercicio, mDeBERTa pasó de detectar cero a cuatro mensajes de spam al describir la categoría. También marcó cuatro de los cinco mensajes normales. Esa diferencia entre cobertura de positivos y falsas alertas explica por qué medí precisión y recall por separado.

En la ronda de 13 ejemplos, convertir el texto a minúsculas redujo el score de «NOOOOOOO, CASI GANAS!!!» de 61.17 % a 32.27 % con Horizon en español. Al cambiar la tarea a promoción de canales, repetí la prueba de normalización porque las categorías habían cambiado.

### Del experimento a la V1

| Etapa | Muestra y propósito | Interpretación |
|---|---|---|
| Exploración de spam | 14 mensajes en la última prueba de normalización, 13 evaluables. | El umbral de 0.40 se eligió con estos mismos ejemplos para publicidad o fraude. Se descartó como referencia directa para autopromoción. |
| Selección por regla | 24 mensajes sintéticos, con 22 evaluables por detector. Se excluyeron dos casos ambiguos por regla. | Comparación exploratoria con corte de 0.50, GPU RTX 5070 Ti y lotes de cuatro. El idioma corresponde a las hipótesis, con mensajes en español. |
| Evaluación de la V1 | 32 ejemplos de validación y 40 de prueba, con precisión, recall, F1 y matriz de confusión por regla. | Para citar un F1 final, consulta el informe de la fase 5. Los porcentajes de la tabla siguiente corresponden exclusivamente al experimento exploratorio. |

### Resultados de selección en el entorno local

| Configuración | VP | FP | VN | FN | Precisión | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| TextDetox original | 5 | 0 | 17 | 0 | 100.0 % | 100.0 % | 100.0 % |
| Horizon ES original | 4 | 2 | 15 | 1 | 66.7 % | 80.0 % | 72.7 % |
| Horizon ES minúsculas | 2 | 2 | 15 | 3 | 50.0 % | 40.0 % | 44.4 % |
| Horizon EN original | 5 | 2 | 15 | 0 | 71.4 % | 100.0 % | 83.3 % |
| Horizon EN minúsculas | 5 | 2 | 15 | 0 | 71.4 % | 100.0 % | 83.3 % |

VP y VN son verdaderos positivos y negativos. FP y FN son falsos positivos y negativos. Cada fila se calculó con cinco positivos y 17 negativos.

### Decisiones técnicas para explicar en entrevista

**¿Por qué conservar el texto original?** Con las hipótesis en inglés, las dos variantes de Horizon obtuvieron el mismo F1. Con las hipótesis en español, convertir el texto a minúsculas redujo el F1 de 72.7 % a 44.4 %. Conservar el original simplificó el procesamiento y mantuvo información útil para la revisión.

**¿Por qué mantener la revisión humana?** TextDetox asignó 90.10 % a «¡Qué bestia eres, Dani!» y 99.84 % a una cita de un insulto. La intención dependía del contexto. Ambos ejemplos se excluyeron de las métricas de toxicidad. Además, los cinco positivos de la muestra incluían una @mención, lo que limita la interpretación del 100 % exploratorio.

**¿Por qué no bastaba con aumentar el umbral?** Horizon EN clasificó «Me suscribí a este canal hace dos meses» y «Compra seguidores baratos ahora mismo» con puntuaciones superiores al 81 %. La invitación real con mayor puntuación llegó a 78.52 %. En esta muestra, subir el umbral para suprimir una de esas falsas alarmas habría eliminado las cinco invitaciones reales.

**¿Qué significa que las reglas sean independientes?** El mensaje «@alex, eres un idiota. Mejor vénganse a mi canal» obtuvo 99.93 % para toxicidad y 60.79 % para autopromoción. Un mismo caso puede reunir dos alertas que el moderador revisa por separado.

**¿Entrenaste los modelos?** Utilicé modelos preentrenados. Mi trabajo abarcó selección, diseño de hipótesis, evaluación, integración y optimización de la inferencia. El fine-tuning quedó fuera de la V1.

### Cómo distinguir calidad y velocidad

| Escenario | Resultado observado | Qué demuestra |
|---|---|---|
| Reglas determinísticas en Docker Compose | 10,000 mensajes sintéticos en 10 min, p95 de 23.04 ms, cero errores de procesamiento. | Rendimiento de enlaces y repetición. |
| ML real en carga sostenida | Objetivo de 1,000 mensajes/min durante 10 min. Se procesaron los 9,929 recibidos. Hubo 72 iteraciones sin iniciar y el p95 fue de 4.328 s. | La meta de 2 s quedó pendiente. |
| ML real en ráfaga con CUDA | 40 s a 2,400 mensajes/min, 1,601 mensajes por configuración y una ejecución por variante. El p95 bajó de 14.17 s a 422 ms y el rendimiento subió de 29.39 a 39.59 mensajes/s. | Efecto observado del microbatching durante esa ráfaga. |

El p95 del motor incluye cola y persistencia. La reducción del 97 % describe esa comparación de sobrecarga. Para un CV breve, conserva una sola métrica de esta prueba y especifica el escenario.

## Otras cifras para la entrevista

- **Requerimientos.** Las cifras 32, 17 y 21 cuentan elementos especificados. La línea base incluye objetivos experimentales pendientes. Un ejemplo de trazabilidad es RF-011, que exige deduplicación, y su implementación mediante Redis y unicidad persistente.
- **Contrato.** Cada combinación de verbo y ruta cuenta como una operación. GET y PATCH comparten la ruta de configuración. En V1 hay 18 GET, 10 POST y 3 PATCH. Tres POST son exclusivos de desarrollo y pruebas.
- **Integración.** El chat entra por EventSub WebSocket. El panel React consume la API REST y consulta estadísticas cada cinco segundos. La cola interna usa asyncio. Redis gestiona sesiones, contadores y deduplicación.

- **Validación con Twitch.** La prueba manual cubrió OAuth y recepción del chat en observación. Las sanciones se probaron en simulación.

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

Las rutas son relativas a la raíz del repositorio. Los informes de las fases 5 y 6 contienen la evidencia de calidad y carga que conviene revisar antes de una entrevista.

- [Requerimientos y reglas de negocio](docs/requirements.md)
- [Casos de uso, arquitectura y diagramas de flujo](docs/spec.md)
- [Modelo entidad–relación y diccionario de datos](docs/database.md)
- [Contrato OpenAPI 3.1](docs/openapi.yaml)
- [Esquema SQL](docs/schema.sql)
- [Evaluación de los modelos y limitaciones](docs/fase-5-resultados.md)
- [Pruebas de carga y resultados de la V1](docs/fase-6-resultados.md)
- [Pruebas y recorrido del frontend](frontend/README.md)
