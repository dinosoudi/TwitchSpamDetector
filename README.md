# Twitch Spam Detector — Planeación V1

Documentación lista para incorporar al monorepo. No incluye una aplicación implementada.

1. `docs/spec.md` — visión, alcance, arquitectura, pantallas, seguridad, estrategia ML, pruebas y roadmap.
2. `docs/requirements.md` — RF, RNF, RN y criterios de aceptación.
3. `docs/database.md` — diagrama Mermaid, diccionario, relaciones, índices y Redis.
4. `docs/schema.sql` — DDL de referencia PostgreSQL; trasladar a migraciones Alembic.
5. `docs/openapi.yaml` — contrato unificado OpenAPI 3.1, 31 operaciones en 27 rutas, incluyendo endpoints dev/test deshabilitados en producción.

Abrir Mermaid en un visor compatible (por ejemplo, GitHub). Importar OpenAPI en Swagger Editor compatible con 3.1 o Postman. Se comprobó el parseo YAML, referencias locales, sintaxis JSON Schema, IDs de operación y parámetros de ruta, no se ejecutó el backend ni se validó contra una instancia PG o un validador OpenAPI integral. Las pruebas de rendimiento y precisión son objetivos, no resultados obtenidos.
