# Carga sintética con k6 · Tres perfiles de 10 minutos

Inicio 2026-12-21T19:32:16-06:00

- 1000 mensajes/min durante 600 s por perfil
- Perfiles previstos: deterministic, stub_ml, real_ml
- Windows · Python 3.12.16 · k6.exe v2.0.0 (commit/8c3be52cc1, go1.26.3, windows/amd64)
- Dispositivo solicitado para ML real: cuda

API local aislada, PostgreSQL de pruebas y Redis. Tráfico simulado sin Twitch. La latencia mide desde la entrada al manejador hasta la decisión, incluida la cola. La comparación de p95 cubre solo esta muestra. El código de salida indica si el lanzador completó la ejecución y concilió los contadores.

## deterministic

Inicio 2026-12-21T19:32:16-06:00

Fin 2026-12-21T19:42:18-06:00 · 601.55 s totales · Código 0

[Datos originales](deterministic.json)

| Métrica | Resultado |
|---|---|
| Iteraciones / aceptadas / analizadas | 10001 / 10001 / 10001 |
| Rechazadas / duplicadas / iteraciones perdidas | 0 / 0 / 0 |
| Errores / descartados / pendientes finales | 0 / 0 / 0 |
| p50 / p95 / p99 (ms) | 15.0 / 31.0 / 63.0 |
| Comparación de p95 | Cumple (objetivo ≤ 100 ms) |
| Mensajes por segundo con drenaje | 16.667 |
| Tiempo medido / drenaje (s) | 600.062 / 0.031 |
| Cola máxima muestreada / pendientes al terminar el envío | 3 / 0 |
| CPU media (% de un núcleo) / RAM máxima (MiB) | 9.3 / 109.8 |
| Casos / pendientes de revisión | 2143 / 0 |
| Sanciones simuladas / reales | 2143 / 0 |

## stub_ml

Inicio 2026-12-21T19:42:18-06:00

Fin 2026-12-21T19:52:20-06:00 · 601.67 s totales · Código 0

[Datos originales](stub_ml.json)

| Métrica | Resultado |
|---|---|
| Iteraciones / aceptadas / analizadas | 10000 / 10000 / 10000 |
| Rechazadas / duplicadas / iteraciones perdidas | 0 / 0 / 0 |
| Errores / descartados / pendientes finales | 0 / 0 / 0 |
| p50 / p95 / p99 (ms) | 15.0 / 31.0 / 610.0 |
| Comparación de p95 | Sin umbral (diagnóstico) |
| Mensajes por segundo con drenaje | 16.665 |
| Tiempo medido / drenaje (s) | 600.063 / 0.016 |
| Cola máxima muestreada / pendientes al terminar el envío | 52 / 0 |
| CPU media (% de un núcleo) / RAM máxima (MiB) | 9.4 / 110.8 |
| Casos / pendientes de revisión | 2143 / 0 |
| Sanciones simuladas / reales | 2143 / 0 |

## real_ml

Inicio 2026-12-21T19:52:20-06:00

Fin 2026-12-21T20:02:28-06:00 · 608.95 s totales · Código 1

[Datos originales](real_ml.json)

| Métrica | Resultado |
|---|---|
| Iteraciones / aceptadas / analizadas | 9986 / 9986 / 9986 |
| Rechazadas / duplicadas / iteraciones perdidas | 0 / 0 / 14 |
| Errores / descartados / pendientes finales | 0 / 0 / 0 |
| p50 / p95 / p99 (ms) | 32.0 / 5625.0 / 7703.0 |
| Comparación de p95 | Supera el límite (objetivo ≤ 2000 ms) |
| Mensajes por segundo con drenaje | 16.642 |
| Tiempo medido / drenaje (s) | 600.047 / 0.016 |
| Cola máxima muestreada / pendientes al terminar el envío | 152 / 0 |
| CPU media (% de un núcleo) / RAM máxima (MiB) | 61.3 / 1861.8 |
| Casos / pendientes de revisión | 4993 / 4280 |
| Sanciones simuladas / reales | 713 / 0 |
| Dispositivo | NVIDIA GeForce RTX 5070 Ti |
| VRAM máxima asignada (MiB) | 3358.9 |
| Mensajes sin inferencia completa | 0 |

## Cierre

Falló real_ml. Revisa la salida de la terminal. · 2026-12-21T20:02:29-06:00 · 1812.23 s de tiempo total
