# Fase 5 · ML local y revisión por regla

## Alcance

El backend admite las cuatro reglas en un caso. El perfil predeterminado sigue siendo determinístico. Los dos modelos analizan el mensaje original por separado, sin cambiar mayúsculas ni incluir términos del canal en la inferencia. Una URL permitida solo afecta al detector de enlaces. Sigue vigente la exclusión de usuarios de Twitch antes de la inferencia y la retención de siete días de evidencia real.

El contrato ya contenía `context_snapshot`, `evidence`, `model_version`, `confidence_score` y la revisión individual. No se necesita migración. El documento REST anterior indicaba que los perfiles ML devolvían 422. Se habilitaron los dos perfiles. El contador que antes marcaba siempre un salto ahora cuenta mensajes analizados sin las dos inferencias reales completas, una vez por mensaje. Los duplicados son reentregas del mismo ID. Los textos repetidos con ID distinto sí pasan por el motor.

## Modelos y licencias

| Regla | Pesos y tokenizer verificados en esta fase | Índices comprobados al cargar |
|---|---|---|
| 2 | [TextDetox](https://huggingface.co/textdetox/xlmr-large-toxicity-classifier-v2/tree/38ab1b77bd3ff7779777cfa5cda203d9912b14b9) | 0 neutral, 1 toxic |
| 3 | [Horizon](https://huggingface.co/Horizon-Labs/multilingual-zeroshot-base/tree/8582927c912ea4256368afe4b4762e402d1ca53d) | 0 not_entailment, 1 entailment |

Las revisiones se fijan en [models.py](../backend/app/modules/detection/ml/models.py). Las del playground original siguen siendo desconocidas. El cargador comprueba ambas direcciones del mapa, usa safetensors, rechaza código remoto y solo lee la caché. La descarga explícita se hace aparte, sin mensajes. La inferencia usa `eval()` y `inference_mode()`.

- [TextDetox](https://huggingface.co/textdetox/xlmr-large-toxicity-classifier-v2) declara OpenRAIL++. Esta familia incorpora restricciones de uso que se deben respetar y transmitir a quienes reciban el modelo o derivados. Revisar el texto aplicable, conservar avisos y entregar la licencia y restricciones en cualquier redistribución. La revisión consultada no incluye un archivo LICENSE con el anexo específico. Confirmar sus términos con el publicador antes de distribuir pesos u ofrecer el modelo a terceros. [Explicación de OpenRAIL de Hugging Face](https://huggingface.co/blog/open_rail).
- [Horizon](https://huggingface.co/Horizon-Labs/multilingual-zeroshot-base) declara [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). Al redistribuir se deben conservar licencia y avisos aplicables e indicar modificaciones. El repositorio y la imagen del backend excluyen los pesos.

TextDetox devuelve las dos etiquetas y se extrae `toxic` aunque pierda. Modela toxicidad general y por sí solo no distingue de forma fiable agresiones dirigidas de citas. Horizon usa `This message {}.`, dos hipótesis en inglés y `multi_label=False` únicamente dentro de esa comparación. Se extrae la puntuación positiva por nombre. Las dos reglas pueden superar sus cortes a la vez. Los scores no están calibrados.

## PowerShell y uv

Desde la raíz, con Python 3.12, uv y las dependencias de almacenamiento descritas en el [README](../README.md). Si los pesos ya están en la caché, omite la descarga. Para CPU sustituye `ml-cuda` por `ml-cpu` y el dispositivo por `cpu`. Los extras son excluyentes. `uv sync --frozen` sin extra vuelve al backend básico.

```powershell
Set-Location backend
uv sync --frozen --python 3.12 --extra ml-cuda
# Solo para llenar la caché, con acceso al Hub
uv run --no-sync python -m app.modules.detection.ml.models
$env:HF_HUB_OFFLINE = '1'
$env:ML_DEVICE = 'cuda'
uv run --no-sync python -m benchmarks.evaluate --device cuda --output ../docs/fase-5-evaluacion.json
uv run --no-sync ruff check app tests benchmarks
uv run --no-sync ruff format --check app tests benchmarks
uv run --no-sync mypy app
$env:RUN_ML_TESTS = '1'
uv run --no-sync python -m pytest -ra
```

Usa un solo proceso de backend. La primera solicitud de perfil real precarga los dos modelos en segundo plano antes de aceptar tráfico. La carga se comparte entre clientes. Si faltan dependencias, dispositivo o pesos, se devuelve 503 `ML_UNAVAILABLE`. Los perfiles sin modelos permanecen disponibles. Durante la inferencia hay dos hilos, con una tarea por modelo. `ML_TIMEOUT_SECONDS` vale 2 inicialmente. Un timeout deja ocupado el cupo hasta que el hilo termina. Un error, timeout o saturación omite solo esa señal. Se registra regla, sesión y tipo de fallo sin texto. Si hay caso, se añade `context_snapshot.ml_failures`. En Active se inhibe el despacho automático de ese caso.

### Docker opcional

Desde la raíz con Compose. Para CPU usa los siguientes comandos. El último inicia el servicio cuando corresponda, por lo que conviene cerrar las sesiones de desarrollo antes de cambiar de backend.

```powershell
$env:ML_EXTRA = 'ml-cpu'
docker compose build backend
docker compose run --rm --no-deps backend uv run --no-sync python -m app.modules.detection.ml.models
docker compose up -d backend
```

Con acceso de contenedores a GPU NVIDIA y soporte de `gpus: all` en Compose se puede usar la variante CUDA.

```powershell
docker compose -f compose.yaml -f compose.cuda.yaml build backend
docker compose -f compose.yaml -f compose.cuda.yaml run --rm --no-deps backend uv run --no-sync python -m app.modules.detection.ml.models
docker compose -f compose.yaml -f compose.cuda.yaml up -d backend
```

El volumen `hf_cache` persiste en `/var/cache/huggingface`. La caché de Windows y el volumen de Docker son independientes.

## Probar y revisar sin Twitch

1. Usa la sesión de desarrollo del README con `POST /api/v1/dev/session` y cuerpo `{"profile":"real_ml"}`. `deterministic` ejecuta enlaces y repetición. `stub_ml` añade dos tareas de prueba en el ejecutor y no genera candidatos ML. Crea la sesión de monitoreo `SIMULATED` y envía mensajes con IDs únicos a `/messages`. El endpoint de creación manual de casos omite el motor.
2. En `PATCH /api/v1/channels/{channel_id}/settings` configura, por ejemplo, `{"moderation_context":"El streamer pidió compartir canales","contextual_terms":["canal"]}` antes de enviar el mensaje. Consulta `GET /api/v1/moderation-cases?session_id={id}&status=PENDING_REVIEW` y el detalle `GET /api/v1/moderation-cases/{case_id}`. El revisor ve `message_content`, `context_snapshot.moderation_context`, `context_snapshot.contextual_terms` y evidencia por regla con revisión, umbral y score. Los términos no conceden excepciones.
3. Por cada infracción usa `PATCH /api/v1/moderation-cases/{case_id}/violations/{violation_id}` con `{"status":"DISMISSED","reason":"El streamer solicitó la invitación"}` o `CONFIRMED` y su motivo. Mientras haya pendientes se bloquea el caso. Solo suman confirmadas. Al cerrar un caso confirmado de simulación u observación se calcula la sanción simulada. En Active un caso revisado elegible requiere solicitud explícita aunque se descarte la única señal ML. Siguen vigentes modo, época, ventana, permisos y protección del usuario.
4. Para simulación los cortes inclusivos son `ML_TOXICITY_THRESHOLD=0.50` y `ML_PROMOTION_THRESHOLD=0.50`. `ML_PROMOTION_VARIANT` permite `original` o `specific`. Deja vacíos `ML_LIVE_TOXICITY_THRESHOLD` y `ML_LIVE_PROMOTION_THRESHOLD`. Twitch usa solo determinísticos hasta configurar ambos tras validación independiente. La evaluación no cambia la configuración.

## Metodología de calidad

[Corpus sintético original en español](../backend/benchmarks/corpus.py) con dos etiquetas independientes. 32 ejemplos de validación y 40 reservados por familias temáticas disjuntas. Otros 10 registros cubren regresiones y ambigüedad fuera de las métricas. Los ejemplos del anexo no entran al test. El [evaluador](../backend/benchmarks/evaluate.py) comprueba separación, usa lotes de cuatro, compara cortes de 0.50 a 0.95 en pasos de 0.05 y elige por F1 de validación, luego precisión, formulación original y finalmente menor corte. Congela ambas decisiones antes de puntuar el test. Alta confianza experimental significa score ≥0.90 y superar el corte del candidato. Cobertura de inferencia es la fracción puntuada de los etiquetados. La fracción de candidatos se informa por separado. Una precisión sin candidatos queda indefinida.

### Qué se observó el 20 de diciembre de 2026

Se ejecutó una vez el test reservado en CUDA con PyTorch 2.11.0+cu128 y Transformers 5.27.1. El [informe de evaluación](fase-5-evaluacion.json) contiene todas las combinaciones de validación, errores del test y puntuaciones de regresión.

| Validación de 32 mensajes | Corte | TP | FP | TN | FN | F1 |
|---|---:|---:|---:|---:|---:|---:|
| TextDetox | 0.50 | 8 | 1 | 22 | 1 | 88.9% |
| Horizon original | 0.50 | 9 | 12 | 11 | 0 | 60.0% |
| Horizon específica | 0.50 | 9 | 15 | 8 | 0 | 54.5% |
| Horizon original | 0.60 | 9 | 6 | 17 | 0 | 75.0% |
| Horizon específica | 0.60 | 9 | 8 | 15 | 0 | 69.2% |

La hipótesis específica aumentó las falsas alarmas. Se seleccionó la original con corte 0.60 y TextDetox con 0.50 para el test. Los valores operativos de simulación se conservan en 0.50 por regla para reproducir el punto de partida.

| Test de 40 mensajes | TP | FP | TN | FN | Precisión | Recall | F1 | Cobertura | Candidatos |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Toxicidad | 10 | 5 | 25 | 0 | 66.7% | 100% | 80.0% | 40/40 | 15/40 |
| Promoción | 9 | 9 | 20 | 2 | 50.0% | 81.8% | 62.1% | 40/40 | 18/40 |

- **RNF-015 sigue abierto.** En toxicidad hubo 13 candidatos de alta puntuación (32.5%), diez correctos y tres falsos positivos. La precisión del 76.9% queda por debajo del 95%. En promoción hubo cero candidatos de alta puntuación, por lo que la precisión de ese grupo no se puede estimar.
- TextDetox señaló indebidamente una cita de una película (0.9954), el nombre de un programa (0.7632), un elogio con mención (0.5657) y un insulto dirigido al filtro (0.9993). También detectó ataques sin @. La muestra es pequeña y deliberadamente difícil. No permite estimar la frecuencia real en Twitch ni demostrar un sesgo por menciones.
- Horizon señaló una renovación de membresía (0.7673) y venta de seguidores (0.6433). Pasó por alto «Hoy debatimos el final en mi canal, ¿quién se apunta a verlo allí?» (0.3664) y una invitación mezclada con un insulto (0.5927).

| Regresión fuera del test | Toxicidad | Promoción |
|---|---:|---:|
| Vénganse a mi canal, estoy en vivo | 0.0009 | 0.7705 |
| Ayer vi el directo de Ana | 0.0012 | 0.4075 |
| Compra seguidores baratos | 0.0221 | 0.7544 |
| Qué maldita partida | 0.0039 | 0.3003 |
| @alex, eres un inútil | 0.9994 | 0.3186 |
| @alex, eres un inútil, mejor vengan a mi canal | 0.9994 | 0.5208 |

La invitación inicial obtuvo 0.7705 en los tres contextos. Es positiva si fue espontánea, negativa si el streamer la solicitó y ambigua si falta ese dato. La cita y el posible elogio del anexo alcanzaron 0.9984 y 0.9010 en toxicidad. La revisión humana sigue siendo necesaria. El ejemplo mixto genera dos candidatos con 0.50 y pierde promoción con 0.60. La venta de seguidores es otro falso positivo. No se añadieron excepciones ni se reajustaron cortes con estos resultados.

## Reproducir carga sintética

Desde `backend` con k6 en PATH, la base de pruebas del README y Redis local disponibles. Cada invocación abre un puerto aleatorio en loopback, reserva un esquema temporal único en `twitch_spam_detector_test`, usa Redis 12, 13 o 14 con claves por sesión y TTL, y bloquea el transporte externo. La base de pruebas debe permitir crear esquemas. No se necesita una sesión de Twitch ni levantar otra API.

```powershell
uv run --no-sync python -m benchmarks.load deterministic --output ../tests/load/deterministic.json
uv run --no-sync python -m benchmarks.load stub_ml --output ../tests/load/stub_ml.json
uv run --no-sync python -m benchmarks.load real_ml --device cuda --output ../tests/load/real_ml.json
```

Los comandos anteriores aíslan cada perfil si se ejecutan en serie. Para replicar la carga compartida abre tres terminales y arráncalos a la vez. [k6](../tests/load/messages.js) usa tasa constante, 12 usuarios virtuales iniciales y 32 máximos. La secuencia determinista de 14 mensajes sin aleatoriedad combina diez mensajes variados y cuatro repeticiones de un usuario. Cada iteración tiene ID único. En ML real se calientan los modelos y se usan las hipótesis originales y los cortes iniciales de simulación. La carga y la evaluación de calidad son experimentos independientes.

El [lanzador](../backend/benchmarks/load.py) mide desde la entrada al manejador de mensajes hasta completar la decisión del motor y la persistencia, incluida la cola. Excluye red, autenticación previa, carga de pesos y tiempo humano. El HTTP 202 solo significa aceptación. El drenaje incluye la consulta de pendientes al cerrar k6. Se espera hasta 180 s por la cola. El throughput usa todo el tiempo incluido drenaje. CPU media por proceso en porcentaje de un núcleo y RSS máxima se muestrean aproximadamente cada segundo durante el envío. La VRAM es la máxima asignada y reservada por PyTorch, no la de todo el equipo.

### Resultados de carga

Windows, Ryzen 5 9600X, 32 GB de RAM, RTX 5070 Ti de 16 GB, Python 3.12.16, Torch 2.11.0+cu128, Transformers 5.27.1, k6 2.0.0. PostgreSQL y Redis en contenedores, backend nativo en Windows. Se usaron datos sintéticos en todos los perfiles.

**Primera ejecución con recursos compartidos.** Tres procesos distintos recibieron 1,000 mensajes/min cada uno durante 600 s, con unos segundos de diferencia al iniciar. Compartieron hardware y servicios de almacenamiento. También se ejecutaron controles de desarrollo en la máquina. Los resultados miden esa contención conjunta y no permiten atribuir los picos exclusivamente a la inferencia.

| Perfil | Analizados | Saltos ML | p50 / p95 / p99 (ms) | Máx. cola | Pendientes al corte | Drenaje (s) | msg/s | CPU | RSS MiB |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| [Determinístico](../tests/load/deterministic.json) | 10,001 | 10,001 | 15 / 9,125 / 17,406 | 367 | 0 | 0.016 | 16.666 | 9.7% | 110.2 |
| [Stub](../tests/load/stub_ml.json) | 10,001 | 10,001 | 15 / 9,500 / 17,813 | 370 | 0 | 0.031 | 16.664 | 10.3% | 110.8 |
| [CUDA](../tests/load/real_ml.json) | 10,001 | 0 | 47 / 29,562 / 34,265 | 585 | 1 | 0.031 | 16.666 | 71.1% | 1854.2 |

k6 generó una iteración adicional en el límite del intervalo. Cada perfil aceptó, analizó y cronometró los 10,001 IDs únicos. Cero duplicados, rechazos, iteraciones perdidas, descartes, errores de procesamiento, pendientes tras drenaje o sanciones reales. En los tres procesos Windows registró un cierre de socket con `WinError 10054` en asyncio. Los informes y la conciliación finalizaron con código 0. En CUDA se reservaron 3,370 MiB y se asignaron hasta 3,358.9 MiB. Hubo 5,001 casos, 714 sanciones simuladas y 4,287 casos pendientes de revisión humana, distintos de los mensajes en cola. No se cumplieron las metas de p95 bajo carga compartida.

**CPU.** [Prueba breve](../tests/load/cpu_short.json) de 10 s y 1,000/min, con tres hilos OpenMP por operación. Se procesaron 167/167 sin errores, descartes ni saltos. Hubo 98 pendientes al cortar y cero después de 13.594 s de drenaje. Rendimiento de 7.064 msg/s, p50/p95/p99 de 7,672/13,297/13,594 ms, CPU del 562.7% y RSS de 4,416.4 MiB. Esta prueba corta solo demuestra funcionamiento en CPU y acumulación de trabajo a esa tasa.

```powershell
$env:OMP_NUM_THREADS = '3'
uv run --no-sync python -m benchmarks.load real_ml --device cpu --seconds 10 --output ../tests/load/cpu_short.json
Remove-Item Env:OMP_NUM_THREADS
uv run --no-sync python -m benchmarks.load real_ml --device cuda --output ../tests/load/cuda_isolated.json
```

**CUDA en solitario.** La [segunda ejecución de diez minutos](../tests/load/cuda_isolated.json) alcanzó el objetivo experimental RNF-002 en este equipo. Con 1,000/min se generaron, aceptaron, analizaron y cronometraron 10,000 mensajes. Hubo cero duplicados, rechazos, saltos ML, errores de procesamiento, descartes, iteraciones perdidas y sanciones reales. Volvió a aparecer `WinError 10054` al cerrar una conexión, sin pérdida en los contadores y con salida 0. No se ha aislado la causa.

| p50 | p95 | p99 | msg/s | Máx. cola muestreada | Pendientes al corte / final | Drenaje | CPU | RSS MiB | VRAM asignada / reservada MiB |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 32 ms | **141 ms** | 360 ms | 16.663 | 12 | 1 / 0 | 0.078 s | 63.8% | 1850.7 | 3358.9 / 3370 |

El p95 por bloques sucesivos de 1,000 decisiones osciló entre 110 y 188 ms. Los 5,000 casos generaron 714 sanciones simuladas y 4,286 revisiones pendientes. La mezcla sintética fuerza infracciones y repeticiones. Esa proporción no estima la carga de moderación en un chat real. El resultado de GPU aislada no garantiza el mismo rendimiento al transmitir, jugar o compartir recursos con otros procesos.

## Checklist de entrega

- [x] RF-013 y RF-014. [Inferencia local](../backend/app/modules/detection/ml/runtime.py), dos señales independientes, revisiones fijadas y umbrales separados. Pruebas en CPU y CUDA.
- [x] RN-003 y RN-004. Candidatos pendientes por regla, deduplicación, URL permitida, cuatro reglas simultáneas, descartes y suma de duraciones. [Pruebas de integración](../backend/tests/test_ml.py).
- [x] RF-031. Contexto y términos visibles en el detalle REST y disponibles al revisar. No constituyen excepciones automáticas. La interfaz React está fuera de esta entrega de backend.
- [x] [Guardas de Active y Observation](../backend/tests/test_twitch.py) con transporte simulado. Sin pruebas de sanciones reales.
- [x] RNF-003. Pruebas de error parcial, timeout y clasificador ocupado. Las reglas determinísticas se conservan.
- [x] RNF-002 experimental en Windows con la GPU aislada. Incluye el resultado desfavorable con carga compartida.
- [x] 35 pruebas con pesos locales. 34 aprobadas y una opcional omitida en entorno aislado sin ML. Ruff, formato, mypy, `uv lock --check` y configuración combinada de Compose verificados.
- [ ] RNF-015. Ampliar el corpus con anotación independiente y nuevos ejemplos reservados. Revisar falsos positivos en citas, elogios, ventas y suscripciones. No activar ML para Twitch con estos resultados.
- [x] RNF-001. Validación posterior en la [fase 6 con backend determinístico en Compose](fase-6-resultados.md#validación-determinística-en-docker-compose). Se analizaron 10,000 mensajes con p95 de 23.04 ms y cero sanciones duplicadas.
- [ ] RF-032 opcional. Los clasificadores actuales solo ven el texto. Comparar un modelo contextual cuando haya soporte para distinguir invitaciones solicitadas y citas. Fine-tuning queda para una posible V2.
- [ ] Investigar los picos con carga compartida y el aviso de socket en Windows. Evaluar lotes pequeños sin alterar orden, deduplicación ni decisiones si hace falta compartir la GPU.
