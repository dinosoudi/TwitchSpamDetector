# Carga sintética con k6 · Ejecución personalizada

Inicio 2026-12-21T19:30:40-06:00

- 1000 mensajes/min durante 6 s por perfil
- Perfiles previstos: deterministic, stub_ml, real_ml
- Windows · Python 3.12.16 · k6.exe v2.0.0 (commit/8c3be52cc1, go1.26.3, windows/amd64)
- Dispositivo solicitado para ML real: cuda

API local aislada, PostgreSQL de pruebas y Redis. Tráfico simulado sin Twitch. La latencia mide desde la entrada al manejador hasta la decisión, incluida la cola. La comparación de p95 cubre solo esta muestra. El código de salida indica si el lanzador completó la ejecución y concilió los contadores.

## deterministic

Inicio 2026-12-21T19:30:40-06:00

Fin 2026-12-21T19:30:48-06:00 · 7.74 s totales · Código 0

[Datos originales](deterministic.json)

| Métrica | Resultado |
|---|---|
| Iteraciones / aceptadas / analizadas | 100 / 100 / 100 |
| Rechazadas / duplicadas / iteraciones perdidas | 0 / 0 / 0 |
| Errores / descartados / pendientes finales | 0 / 0 / 0 |
| p50 / p95 / p99 (ms) | 15.0 / 32.0 / 187.0 |
| Comparación de p95 | Cumple (objetivo ≤ 100 ms) |
| Mensajes por segundo con drenaje | 16.537 |
| Tiempo medido / drenaje (s) | 6.047 / 0.016 |
| Cola máxima muestreada / pendientes al terminar el envío | 0 / 0 |
| CPU media (% de un núcleo) / RAM máxima (MiB) | 13.6 / 108.7 |
| Casos / pendientes de revisión | 21 / 0 |
| Sanciones simuladas / reales | 21 / 0 |

## stub_ml

Inicio 2026-12-21T19:30:48-06:00

Fin 2026-12-21T19:30:56-06:00 · 7.89 s totales · Código 0

[Datos originales](stub_ml.json)

| Métrica | Resultado |
|---|---|
| Iteraciones / aceptadas / analizadas | 100 / 100 / 100 |
| Rechazadas / duplicadas / iteraciones perdidas | 0 / 0 / 0 |
| Errores / descartados / pendientes finales | 0 / 0 / 0 |
| p50 / p95 / p99 (ms) | 15.0 / 78.0 / 187.0 |
| Comparación de p95 | Sin umbral (diagnóstico) |
| Mensajes por segundo con drenaje | 16.537 |
| Tiempo medido / drenaje (s) | 6.047 / 0.0 |
| Cola máxima muestreada / pendientes al terminar el envío | 0 / 0 |
| CPU media (% de un núcleo) / RAM máxima (MiB) | 8.7 / 108.5 |
| Casos / pendientes de revisión | 21 / 0 |
| Sanciones simuladas / reales | 21 / 0 |

## real_ml

Inicio 2026-12-21T19:30:56-06:00

Fin 2026-12-21T19:31:23-06:00 · 27.19 s totales · Código 0

[Datos originales](real_ml.json)

| Métrica | Resultado |
|---|---|
| Iteraciones / aceptadas / analizadas | 101 / 101 / 101 |
| Rechazadas / duplicadas / iteraciones perdidas | 0 / 0 / 0 |
| Errores / descartados / pendientes finales | 0 / 0 / 0 |
| p50 / p95 / p99 (ms) | 31.0 / 109.0 / 125.0 |
| Comparación de p95 | Cumple (objetivo ≤ 2000 ms) |
| Mensajes por segundo con drenaje | 16.407 |
| Tiempo medido / drenaje (s) | 6.156 / 0.094 |
| Cola máxima muestreada / pendientes al terminar el envío | 1 / 1 |
| CPU media (% de un núcleo) / RAM máxima (MiB) | 61.9 / 1859.8 |
| Casos / pendientes de revisión | 50 / 43 |
| Sanciones simuladas / reales | 7 / 0 |
| Dispositivo | NVIDIA GeForce RTX 5070 Ti |
| VRAM máxima asignada (MiB) | 3358.9 |
| Mensajes sin inferencia completa | 0 |

## Cierre

Ejecución finalizada · 2026-12-21T19:31:23-06:00 · 42.91 s de tiempo total
