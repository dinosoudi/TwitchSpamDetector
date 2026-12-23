# Carga sintética con k6 · Ejecución personalizada

Inicio 2026-12-21T21:32:35-06:00

- 1000 mensajes/min durante 600 s por perfil
- Perfiles previstos: real_ml
- Límite de mensajes por lote de ML: 4
- Windows · Python 3.12.16 · k6.exe v2.0.0 (commit/8c3be52cc1, go1.26.3, windows/amd64)
- Dispositivo solicitado para ML real: cuda

API local aislada, PostgreSQL de pruebas y Redis. Tráfico simulado sin Twitch. La latencia mide desde la entrada al manejador hasta la decisión, incluida la cola. La comparación de p95 cubre solo esta muestra. El código de salida indica si el lanzador completó la ejecución y concilió los contadores.

## real_ml

Inicio 2026-12-21T21:32:35-06:00

