# Vigía · Twitch Spam Detector

Panel en español para moderar un canal de Twitch. React y TypeScript con Vite, React Router y TanStack Query. El navegador usa la cookie de sesión y obtiene el CSRF de la API. Solo se guarda la selección de canal por cuenta en sessionStorage.

## Docker Compose

Desde la raíz ejecuta `docker compose up -d` y abre [el panel](http://localhost:8000). Mantén el origen y el retorno OAuth en el puerto 8000 como en `.env.example`. Nginx sirve la compilación de producción y reenvía la API, la documentación y las comprobaciones de salud a FastAPI. Para actualizar solo la imagen de la interfaz ejecuta `docker compose up -d --build frontend`.

## Desarrollo local con Vite

Con Node 24 y npm, configura el backend según el [README del proyecto](../README.md). Para usar Vite cambia estas variables del .env de la raíz antes de iniciar o recrear el backend.

```dotenv
APP_ORIGIN=http://localhost:5173
TWITCH_REDIRECT_URI=http://localhost:5173/api/v1/auth/twitch/callback
```

Registra esa misma URL de retorno en Twitch si usas OAuth. Si utilizas Compose, ejecuta `docker compose up -d --wait` desde la raíz para aplicar los cambios. Vite reenvía /api/ al puerto 8000 de Nginx. Al volver a la interfaz de Docker restaura los dos valores del puerto 8000 y vuelve a ejecutar Compose.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Abre [localhost en el puerto 5173](http://localhost:5173/login). Para una demostración local, habilita DEV_KEY en el backend de desarrollo y usa **Simulación local**. Introduce la clave en el formulario, nunca en una variable VITE_. Inicia el monitoreo y consulta el ID en Sesión actual. Para alimentar el chat sintético usa el [endpoint de mensajes](../docs/openapi.yaml) con la misma cookie y CSRF. El acceso de simulación solo se muestra en desarrollo.

## Recorrido de portafolio

1. En /login entra con Twitch. En /channels/select resuelve un canal por login o URL y verifica los permisos.
2. En /dashboard inicia en observación. Inspecciona los contadores, las detecciones por regla y los casos recientes. Se actualizan cada cinco segundos con la pestaña visible. Para una demostración mantén la observación.
3. En /cases filtra por PENDING_REVIEW, abre el mensaje, compara la evidencia con el contexto registrado y justifica cada decisión.
4. En /sanctions identifica SIMULATED y APPLIED. En /history busca por usuario y selecciona la fuente correspondiente.
5. Consulta las duraciones en /rules y edita contexto y excepciones en /settings. Cerrar sesión detiene el monitoreo de la cuenta.

## Verificación

```powershell
npm.cmd run build
npm.cmd test
```

El build comprueba tipos y genera dist. En producción sirve dist con fallback a index.html para las rutas React y proxy de /api/ a FastAPI.

Con Node 24, `npm.cmd test` ejecuta las dos suites en orden. Ambas se pueden correr sin Docker.

- `npm.cmd run test:unit` usa el ejecutor integrado de Node. Verifica cambios de modo, filtros, fechas, CSRF, expiración de sesión y manejo de errores con solicitudes simuladas.
- `npm.cmd run test:e2e` usa Playwright con Microsoft Edge y simula REST. Comprueba navegación, filtro, CSRF en resolución de canal y bloqueo sin permisos. No ejecuta OAuth ni acciones reales.

Para validar manualmente la integración en observación, comprueba que un mensaje normal incrementa los contadores, que la actividad se actualiza al regresar a la pestaña y que la sesión se puede detener. Comprueba el cierre de sesión al terminar. Usa datos sintéticos para probar la revisión de casos y verificar que las sanciones quedan en SIMULATED.

Los [resultados previos de carga](../docs/fase-5-resultados.md) corresponden al backend. Sigue pendiente verificar la integración completa y repetir los perfiles de carga de la fase 6.
