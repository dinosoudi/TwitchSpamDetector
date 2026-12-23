# Fase 6 · Rendimiento del motor de moderación

**21 y 22 de diciembre de 2026 · Pruebas sintéticas con k6**

**La V1 cumplió RNF-001 en Docker Compose.** El motor de reglas analizó 10,000 mensajes en diez minutos con p95 de 23.04 ms. La validación experimental con CUDA registró un p95 de 4,328 ms a la misma tasa programada. La meta sostenida de 2,000 ms queda pendiente para la V2.

La comparación de microbatching a 2,400 mensajes/min mostró una reducción del p95 del 97.0 % en pruebas de 40 segundos. Esta cifra corresponde a la ráfaga. Los informes de diez minutos permiten evaluar el comportamiento sostenido de cada perfil.

## Validación determinística en Docker Compose

El 22 de diciembre, k6 generó 10,000 mensajes únicos a una tasa de 1,000/min. El backend recibió, analizó y cronometró los 10,000. El tiempo medido fue de 600.037 s, incluido el drenaje. [Informe de Compose](../tests/k6/resultados/20261222-211459-390455/informe.md) · [Métricas originales](../tests/k6/resultados/20261222-211459-390455/deterministic.json)

| Indicador | Resultado |
|---|---:|
| p50 / p95 / p99 del motor | 3.86 / 23.04 / 128.23 ms |
| Iteraciones omitidas / rechazos / errores de procesamiento | 0 / 0 / 0 |
| Cola máxima muestreada / pendientes al corte / pendientes finales | 6 / 0 / 0 |
| Casos / sanciones simuladas en PostgreSQL | 2,143 / 2,143 |
| Sanciones duplicadas por mensaje / sanciones reales | 0 / 0 |
| CPU media del proceso (% de un núcleo) / RAM máxima | 11.7 % / 117.1 MiB |

La meta de 100 ms se evalúa sobre el p95 global. Nueve bloques de 1,000 decisiones registraron entre 21.80 y 23.40 ms. El quinto bloque llegó a 114.81 ms. El perfil ejecutó exclusivamente las reglas de enlaces y repetición, de ahí que los 10,000 mensajes figuren en `ml_skipped_messages`.

Antes de retirar el esquema temporal, el lanzador comparó el total de sanciones con el número de identificadores de mensaje distintos asociados a ellas. Ambas cifras coincidieron con el contador de sanciones simuladas de la API.

## Qué se midió

Cada iteración de k6 hace un POST con un mensaje sintético de una secuencia de 14 ejemplos. Los identificadores son únicos. La mezcla fuerza enlaces y repeticiones, por lo que las tasas de detección no estiman la frecuencia de spam en Twitch. [Escenario](../tests/load/messages.js) · [Ejecutor](../tests/k6/run.py)

El lanzador inicia Uvicorn en un puerto de loopback, usa un esquema temporal en PostgreSQL y separa los perfiles en distintas bases lógicas de Redis. Las solicitudes van directamente a la API de pruebas con una sesión simulada. El alcance excluye el navegador, Nginx y las conexiones externas de Twitch. [Código del lanzador](../backend/benchmarks/load.py)

- **Windows.** La primera serie de tres perfiles y las pruebas con CUDA usaron Python 3.12.16 en el equipo local, con PostgreSQL y Redis en Docker. La inferencia se ejecutó en una RTX 5070 Ti con PyTorch 2.11.0+cu128 y Transformers 5.27.1.
- **Docker Compose.** La validación determinística del 22 de diciembre ejecutó FastAPI y k6 en un contenedor Linux temporal con Python 3.12.12. Se conectó a los servicios PostgreSQL y Redis por la red interna del proyecto. [Configuración](../compose.benchmark.yaml)

La latencia empieza en el [manejador de mensajes](../backend/app/modules/detection/router.py) y termina al registrar la [decisión del motor](../backend/app/modules/monitoring/service.py). Incluye espera en cola y persistencia. Excluye red, autenticación previa, calentamiento y revisión humana. El rendimiento se calcula dividiendo las decisiones completadas entre el tiempo de envío y drenaje. Los casos pendientes de revisión humana ya tienen decisión del motor.

## Primera medición del 21 de diciembre, de 19:32 a 20:02

[Informe original y tiempos por perfil](../tests/k6/resultados/20261221-193216-775112/informe.md). Cada enlace de la tabla abre las métricas del perfil.

| Perfil | Aceptados y analizados | Analizados/min | p50 / p95 / p99 (ms) | Máx. cola muestreada | Iteraciones sin iniciar |
|---|---:|---:|---:|---:|---:|
| [Enlaces y repetición](../tests/k6/resultados/20261221-193216-775112/deterministic.json) | 10,001 | 1,000.0 | 15 / 31 / 63 | 3 | 0 |
| [ML simulado](../tests/k6/resultados/20261221-193216-775112/stub_ml.json) | 10,000 | 999.9 | 15 / 31 / 610 | 52 | 0 |
| [ML real en CUDA](../tests/k6/resultados/20261221-193216-775112/real_ml.json) | 9,986 | 998.5 | 32 / 5,625 / 7,703 | 152 | 14 |

Los tres perfiles terminaron sin rechazos, errores de procesamiento, descartes internos, duplicados, mensajes pendientes ni sanciones reales. El perfil CUDA registró cero omisiones de ML. Los otros perfiles ejecutan reglas o tareas simuladas, por lo que sus contadores de ML omitido son esperables.

**Criterios.** El perfil determinístico cumplió la meta local de latencia de 100 ms. RNF-001 también requiere ejecutar el backend en Compose y comprobar la unicidad de las sanciones. El perfil simulado sirve de diagnóstico. El de CUDA incumplió la meta experimental de 2 s de RNF-002 en esta corrida. [Requisitos de rendimiento](requirements.md)

## Por qué se marcó como incompleta

De las 10,000 iteraciones previstas con CUDA, k6 dejó sin iniciar 14 (0.14 %). En un escenario de tasa constante, [Grafana k6 contabiliza estas iteraciones](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/) cuando falta un usuario virtual libre. El escenario dispone de 12 al inicio y hasta 32. Los datos disponibles no identifican qué mantuvo ocupados a los usuarios.

La condición que activó el código 1 fue `dropped_iterations`. El lanzador comprueba los contadores de integridad y el informe compara la latencia aparte. El aviso de Transformers sobre ejecución secuencial sugiere una posible optimización. La excepción de cierre de socket `WinError 10054` apareció en los tres perfiles, incluso en los dos que finalizaron con código 0. Su causa sigue pendiente de diagnóstico.

## Variación dentro de la prueba

En CUDA la mediana fue de 32 ms. Los retrasos se concentraron en las decisiones 6,001 a 9,000. Los bloques agrupan decisiones por orden de terminación, no minutos exactos.

| Decisiones | p95 de cada bloque de hasta 1,000 mensajes (ms) |
|---|---|
| 1 a 6,000 | 203 · 94 · 110 · 218 · 109 · 109 |
| 6,001 a 9,000 | 6,406 · 8,281 · 6,688 |
| 9,001 a 9,986 | 125 |

El perfil simulado también registró un pico de 2,062 ms en su séptimo bloque, en otro momento de la sesión. En [fase 5 con CUDA aislada](../tests/load/cuda_isolated.json), el mismo equipo completó 10,000 mensajes en diez minutos con p95 de 141 ms y cero iteraciones perdidas. La comparación muestra variabilidad. No se midieron utilización de GPU, latencia HTTP ni tiempos por dependencia a lo largo de los picos, así que no puede atribuirse la causa a la GPU.

## Optimización mediante microbatching

El motor agrupa hasta cuatro mensajes que ya están en la cola y comparte una llamada por modelo para cada grupo. Los mensajes individuales se procesan sin esperar a que se forme un lote. Los grupos respetan la cuenta, sesión, canal, fuente y época del modo. El motor verifica exclusiones antes de inferir y vuelve a comprobar la elegibilidad antes de guardar cada decisión. La detección de repeticiones, la persistencia y las decisiones de moderación siguen el orden de la cola.

Se compararon dos ejecuciones de 40 segundos a 2,400 mensajes/min en la RTX 5070 Ti, con resultados completos en los siguientes informes.

| Métrica | [Tamaño 1](../tests/k6/resultados/20261221-212910-997073/informe.md) | [Hasta 4](../tests/k6/resultados/20261221-213015-136737/informe.md) |
|---|---:|---:|
| Mensajes analizados | 1,601 | 1,601 |
| Grupos de inferencia | 1,601 | 783 |
| Mensajes agrupados | 0 | 1,407 |
| Latencia p95 (ms) | 14,172 | 422 |
| Cola máxima muestreada | 475 | 17 |
| Drenaje (s) | 14.438 | 0.391 |
| Mensajes/s con drenaje | 29.393 | 39.591 |
| Errores, descartes u omisiones de ML | 0 | 0 |

En esta comparación el p95 disminuyó un 97.0 % y el rendimiento efectivo aumentó un 34.7 %. Ambos perfiles produjeron 801 casos y 114 sanciones simuladas. El motor agrupó el 87.9 % de los mensajes al permitir lotes de hasta cuatro. Los resultados proceden de una ejecución por configuración y describen la respuesta a una ráfaga de 40 segundos.

Las 39 pruebas del backend incluyeron la comparación de puntuaciones individuales y agrupadas con los modelos locales, la llegada de duplicados y la detención de una sesión mientras había un lote en curso. Pasaron los controles Ruff y mypy. [Pruebas de ML](../backend/tests/test_ml.py) · [Cómo reproducir las mediciones](../tests/k6/README.md)

## Validación de diez minutos con CUDA

El intento del 21 de diciembre a las 21:32 se interrumpió antes de guardar las métricas. El 22 se repitió el perfil real con un límite de cuatro mensajes por lote. El equipo también ejecutó controles de código durante parte de la medición. La comparación entre días refleja las condiciones de cada ejecución y deja abierta la causa de los picos. [Informe del 22 de diciembre](../tests/k6/resultados/20261222-150354-612555/informe.md) · [Datos por bloque](../tests/k6/resultados/20261222-150354-612555/real_ml.json)

| Métrica | 21 de diciembre, individual | 22 de diciembre, hasta cuatro |
|---|---:|---:|
| Mensajes recibidos y analizados | 9,986 | 9,929 |
| Iteraciones que k6 dejó sin iniciar | 14 | 72 |
| Mensajes/min con drenaje | 998.5 | 992.4 |
| p50 / p95 / p99 (ms) | 32 / 5,625 / 7,703 | 47 / 4,328 / 8,265 |
| Cola máxima muestreada | 152 | 148 |
| Errores / descartes del motor / omisiones de ML | 0 / 0 / 0 | 0 / 0 / 0 |
| Pendientes de procesamiento al final | 0 | 0 |

El motor procesó 6,868 mensajes individualmente y 3,061 en grupos de dos a cuatro, el 30.8 % del total. La cola tenía un mensaje pendiente al terminar el envío y se vació en 46 ms. Los 4,255 casos pendientes eran decisiones para revisión humana. Todas las sanciones fueron simuladas.

El p95 global bajó, mientras que el p99 y las iteraciones sin iniciar aumentaron. Tres bloques superaron la meta de p95 de 2 s. Las decisiones 3,001–4,000 registraron 8.937 s, las 4,001–5,000 registraron 4.234 s y las 7,001–8,000 registraron 7.594 s. El lanzador devolvió código 1 por las 72 iteraciones omitidas. El aviso de Windows sobre el cierre del socket volvió a aparecer.

**Decisión para V2.** Conservar el microbatching para las ráfagas. Para investigar la estabilidad bajo carga sostenida, medir por intervalo el tiempo de espera en cola, el tiempo por modelo, el acceso a PostgreSQL y Redis, la latencia HTTP y los usuarios virtuales ocupados. Repetir la misma tasa en condiciones comparables antes de publicar una capacidad sostenida con ML.

## Verificación de la V1

| Área | Evidencia |
|---|---|
| Backend | 39 pruebas aprobadas, incluidas las de CUDA, revisión humana y protección ante cambios de sesión |
| Frontend | 16 pruebas unitarias y una prueba de las ocho pantallas en Edge con respuestas REST simuladas |
| Integración manual | El operador confirmó OAuth, lectura del chat en observación, contadores, reinicio del monitoreo y cierre de sesión |
| Despliegue local | Cuatro contenedores saludables, panel con respuesta HTTP 200 y API lista tras reconstruir el backend |
| Moderación | Las pruebas de carga usaron mensajes sintéticos y sanciones simuladas. La configuración local de Twitch mantiene los modelos en vivo desactivados |

### Texto para el portafolio

Desarrollé un panel de moderación para Twitch con React, TypeScript, FastAPI, Redis y PostgreSQL. Validé con k6 el análisis de 10,000 mensajes sintéticos en diez minutos con p95 de 23.04 ms para reglas determinísticas en Docker Compose. Implementé microbatching en PyTorch y reduje el p95 de 14.17 s a 422 ms en una comparación de ráfagas de 40 segundos a 2,400 mensajes/min con CUDA.
