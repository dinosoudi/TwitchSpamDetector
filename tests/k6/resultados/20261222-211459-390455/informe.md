# Carga sintética con k6 · Ejecución personalizada

Inicio 2026-12-22T21:14:59+00:00

- 1000 mensajes/min durante 600 s por perfil
- Perfiles previstos: deterministic
- Límite de mensajes por lote de ML: 4
- Linux · Python 3.12.12 · k6 v2.0.0+dirty (commit/8c3be52cc1-dirty, go1.26.3, linux/amd64)
- Backend de pruebas: Docker Compose
- Dispositivo para ML real: No aplica

API local aislada, PostgreSQL de pruebas y Redis. Tráfico simulado sin Twitch. La latencia mide desde la entrada al manejador hasta la decisión, incluida la cola. La comparación de p95 cubre solo esta muestra. El código de salida indica si el lanzador completó la ejecución y concilió los contadores.

## deterministic

Inicio 2026-12-22T21:14:59+00:00

Fin 2026-12-22T21:25:02+00:00 · 603.13 s totales · Código 0

[Datos originales](deterministic.json)

| Métrica | Resultado |
|---|---|
| Iteraciones / aceptadas / analizadas | 10000 / 10000 / 10000 |
| Rechazadas / duplicadas / iteraciones perdidas | 0 / 0 / 0 |
| Errores / descartados / pendientes finales | 0 / 0 / 0 |
| p50 / p95 / p99 (ms) | 3.86 / 23.04 / 128.23 |
| Comparación de p95 | Cumple (objetivo ≤ 100 ms) |
| Mensajes por segundo con drenaje | 16.666 |
| Tiempo medido / drenaje (s) | 600.037 / 0.01 |
| Cola máxima muestreada / pendientes al terminar el envío | 6 / 0 |
| CPU media (% de un núcleo) / RAM máxima (MiB) | 11.7 / 117.1 |
| Casos / pendientes de revisión | 2143 / 0 |
| Sanciones simuladas / reales | 2143 / 0 |
| Sanciones guardadas / duplicadas por mensaje | 2143 / 0 |

## Cierre

Ejecución finalizada · 2026-12-22T21:25:02+00:00 · 603.15 s de tiempo total
