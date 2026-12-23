# Carga sintética con k6 · Ejecución personalizada

Inicio 2026-12-22T15:03:54-06:00

- 1000 mensajes/min durante 600 s por perfil
- Perfiles previstos: real_ml
- Límite de mensajes por lote de ML: 4
- Windows · Python 3.12.16 · k6.exe v2.0.0 (commit/8c3be52cc1, go1.26.3, windows/amd64)
- Dispositivo solicitado para ML real: cuda

API local aislada, PostgreSQL de pruebas y Redis. Tráfico simulado sin Twitch. La latencia mide desde la entrada al manejador hasta la decisión, incluida la cola. La comparación de p95 cubre solo esta muestra. El código de salida indica si el lanzador completó la ejecución y concilió los contadores.

## real_ml

Inicio 2026-12-22T15:03:54-06:00

Fin 2026-12-22T15:14:33-06:00 · 638.33 s totales · Código 1

[Datos originales](real_ml.json)

| Métrica | Resultado |
|---|---|
| Iteraciones / aceptadas / analizadas | 9929 / 9929 / 9929 |
| Rechazadas / duplicadas / iteraciones perdidas | 0 / 0 / 72 |
| Errores / descartados / pendientes finales | 0 / 0 / 0 |
| p50 / p95 / p99 (ms) | 47.0 / 4328.0 / 8265.0 |
| Comparación de p95 | Supera el límite (objetivo ≤ 2000 ms) |
| Mensajes por segundo con drenaje | 16.54 |
| Tiempo medido / drenaje (s) | 600.312 / 0.046 |
| Cola máxima muestreada / pendientes al terminar el envío | 148 / 1 |
| CPU media (% de un núcleo) / RAM máxima (MiB) | 66.7 / 1860.9 |
| Casos / pendientes de revisión | 4963 / 4255 |
| Sanciones simuladas / reales | 708 / 0 |
| Límite de mensajes por lote | 4 |
| Grupos enviados a ambos modelos | 7803 |
| Mensajes en lotes de dos o más | 3061 |
| Tamaño → grupos | 1 → 6868, 2 → 292, 3 → 95, 4 → 548 |
| Dispositivo | NVIDIA GeForce RTX 5070 Ti |
| VRAM máxima asignada (MiB) | 3365.2 |
| Mensajes sin inferencia completa | 0 |

## Cierre

Falló real_ml. Revisa la salida de la terminal. · 2026-12-22T15:14:33-06:00 · 638.41 s de tiempo total
