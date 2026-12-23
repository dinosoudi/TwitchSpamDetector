# Pruebas de carga con k6

Desde PowerShell en la raíz del repositorio, ejecuta

```powershell
.\tests\k6\run.cmd
```

El comando ejecuta en serie los perfiles determinístico, ML simulado y ML real con CUDA. Cada perfil recibe 1,000 mensajes por minuto durante 600 segundos. Reserva unos 30 minutos más el tiempo de preparación y drenaje. Durante el envío k6 trabaja en silencio. Espera al resumen final antes de cerrar la terminal.

## Preparación en un equipo nuevo

- Instala k6 y uv en el PATH. Prepara PostgreSQL y Redis con Compose y crea una sola vez la base [twitch_spam_detector_test](../../README.md#pruebas-automatizadas).
- Prepara el entorno local de Python 3.12 en backend con las [dependencias de ML y los pesos](../../docs/fase-5-resultados.md). El comando reutiliza el entorno con `uv run --no-sync` y activa el modo sin conexión de Hugging Face para las pruebas.
- Evita ejecutar dos cargas al mismo tiempo. Para comparar corridas mantén condiciones similares de uso de CPU y GPU.

El [lanzador](../../backend/benchmarks/load.py) inicia una API en un puerto temporal, crea un esquema aislado por perfil y utiliza Redis 12, 13 o 14. El [escenario k6](../load/messages.js) envía mensajes sintéticos. No requiere iniciar sesión en Twitch ni utiliza el panel o Nginx. Con `run.cmd` el backend se ejecuta en Windows y el almacenamiento en Docker.

## Perfil determinístico en Docker Compose

Con la base de pruebas ya creada, ejecuta desde la raíz

```powershell
docker compose -f compose.yaml -f compose.benchmark.yaml run --rm --build benchmark
```

Compose ejecuta k6 y FastAPI en un contenedor temporal con el código actual del backend. El contenedor accede a los servicios PostgreSQL y Redis por la red interna. La prueba usa las credenciales locales de ejemplo de PostgreSQL, la base `twitch_spam_detector_test` y Redis 12. Su objetivo es medir 1,000 mensajes/min durante 600 s y verificar el p95 de 100 ms, el procesamiento completo y la unicidad de las sanciones. Los informes se guardan en la misma carpeta que las pruebas de Windows.

## Variantes

```powershell
# Verificar el entorno en un minuto sin cargar modelos
.\tests\k6\run.cmd --profile deterministic --seconds 60

# Repetir solo la prueba con modelos reales
.\tests\k6\run.cmd --profile real_ml

# Reproducir la comparación de sobrecarga de la fase 6
.\tests\k6\run.cmd --profile real_ml --rate 2400 --seconds 40 --batch-size 1
.\tests\k6\run.cmd --profile real_ml --rate 2400 --seconds 40 --batch-size 4

# Consultar opciones de perfil, duración, tasa y dispositivo
.\tests\k6\run.cmd --help
```

## Evidencia

Cada ejecución crea una carpeta con fecha y hora dentro de `tests/k6/resultados/`. Conserva la carpeta completa para que funcionen los enlaces del informe.

- **informe.md** recoge entorno, parámetros, horarios, tiempos, conciliación, latencias, cola, recursos y sanciones. El tiempo total incluye el arranque y calentamiento. La latencia de decisión incluye la cola y excluye el transporte y la revisión humana.
- **Archivos JSON** conservan las métricas originales por perfil, incluidos los bloques sucesivos de decisiones y las revisiones de modelos cuando aplica ML real.

En ML real el informe recoge también el número de grupos de inferencia, el histograma de tamaños de lote y la cantidad de mensajes agrupados. El tamaño máximo predeterminado es cuatro. Para reproducir el procesamiento individual usa `--batch-size 1`.

El lanzador compara las sanciones simuladas con las filas guardadas y cuenta los mensajes con sanciones duplicadas antes de eliminar el esquema de pruebas. El comando se detiene ante un fallo y conserva la evidencia disponible. Consulta `$LASTEXITCODE` en PowerShell. Un cero indica que se completaron las comprobaciones de integridad. Revisa además el p95 del perfil determinístico (≤ 100 ms) y de ML real (≤ 2,000 ms), el rendimiento sostenido y los pendientes. El perfil simulado sirve de diagnóstico. Las ejecuciones breves permiten comparar configuraciones ante ráfagas. Para validar el objetivo sostenido se necesitan los diez minutos completos.
