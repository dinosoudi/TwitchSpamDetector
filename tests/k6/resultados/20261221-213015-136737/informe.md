# Carga sintética con k6 · Ejecución personalizada

Inicio 2026-12-21T21:30:15-06:00

- 2400 mensajes/min durante 40 s por perfil
- Perfiles previstos: real_ml
- Límite de mensajes por lote de ML: 4
- Windows · Python 3.12.16 · k6.exe v2.0.0 (commit/8c3be52cc1, go1.26.3, windows/amd64)
- Dispositivo solicitado para ML real: cuda

API local aislada, PostgreSQL de pruebas y Redis. Tráfico simulado sin Twitch. La latencia mide desde la entrada al manejador hasta la decisión, incluida la cola. La comparación de p95 cubre solo esta muestra. El código de salida indica si el lanzador completó la ejecución y concilió los contadores.

## real_ml

Inicio 2026-12-21T21:30:15-06:00

Fin 2026-12-21T21:31:06-06:00 · 51.02 s totales · Código 0

[Datos originales](real_ml.json)

| Métrica | Resultado |
|---|---|
| Iteraciones / aceptadas / analizadas | 1601 / 1601 / 1601 |
| Rechazadas / duplicadas / iteraciones perdidas | 0 / 0 / 0 |
| Errores / descartados / pendientes finales | 0 / 0 / 0 |
| p50 / p95 / p99 (ms) | 78.0 / 422.0 / 563.0 |
| Comparación de p95 | Cumple (objetivo ≤ 2000 ms) |
| Mensajes por segundo con drenaje | 39.591 |
| Tiempo medido / drenaje (s) | 40.438 / 0.391 |
| Cola máxima muestreada / pendientes al terminar el envío | 17 / 20 |
| CPU media (% de un núcleo) / RAM máxima (MiB) | 93.0 / 1852.0 |
| Casos / pendientes de revisión | 801 / 687 |
| Sanciones simuladas / reales | 114 / 0 |
| Límite de mensajes por lote | 4 |
| Grupos enviados a ambos modelos | 783 |
| Mensajes en lotes de dos o más | 1407 |
| Tamaño → grupos | 1 → 194, 2 → 449, 3 → 51, 4 → 89 |
| Dispositivo | NVIDIA GeForce RTX 5070 Ti |
| VRAM máxima asignada (MiB) | 3365.2 |
| Mensajes sin inferencia completa | 0 |

## Cierre

Ejecución finalizada · 2026-12-21T21:31:06-06:00 · 51.05 s de tiempo total
