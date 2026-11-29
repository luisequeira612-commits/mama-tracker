# YG NEXT MONSTER Tracker

Tracker personal y gratuito para seguir el canal oficial de YouTube de YG NEXT MONSTER y sus redes sociales.

## Qué incluye

- Descubre automáticamente los vídeos públicos del canal oficial; no hay que copiar IDs manualmente.
- Consulta vistas actuales, fecha de publicación y enlace de cada vídeo.
- Actualiza los datos cada 15 minutos mediante Cloudflare Worker + GitHub Actions.
- Calcula las vistas ganadas por vídeo y por el canal durante la última hora cuando existe una captura comparable.
- Calcula el cambio de suscriptores de YouTube en las últimas 24 horas cuando ya existe historial suficiente.
- Muestra enlaces a las redes oficiales del grupo.
- GitHub Pages sirve el panel; no hay servidor ni base de datos.

## Configuración

### YouTube Data API

El proyecto reutiliza el secret existente de GitHub Actions:

`YT_API_KEY`

No se debe copiar la clave a archivos, commits ni a la página pública. La API debe tener habilitada YouTube Data API v3.

### Canal

El canal oficial está configurado en `config.json`:

- Canal: [YG NEXT MONSTER](https://www.youtube.com/@YG_NEXTMONSTER)
- ID: `UCoIxDbJxrYmARUNxHRsZuYw`

El script obtiene la lista de subidas desde la playlist automática del canal, consulta estadísticas en lotes y guarda una captura histórica.

### Actualización

El Cloudflare Worker existente dispara el workflow `update.yml` cada 15 minutos. También se puede ejecutar manualmente desde **Actions → Update YG NEXT MONSTER stats → Run workflow**.

El workflow ejecuta primero las pruebas. En eventos de Pull Request solo corre la suite de pruebas; no usa el secret ni publica estadísticas.

## Seguidores en otras redes

La página enlaza los seis perfiles públicos configurados en `config.json`. Un workflow independiente intenta actualizar los contadores cada día a las **00:00 KST** (zona horaria `Asia/Seoul`); no modifica el Worker ni el workflow de YouTube, que conserva sus capturas cada 15 minutos.

### Fuentes habilitadas

- **Bilibili:** endpoint público de estadísticas de relaciones (`/x/relation/stat`), sin cookies ni inicio de sesión. Primera consulta real verificada desde GitHub Actions el 29 nov 2026: 5.143 seguidores; esta captura es la línea base, por lo que la variación diaria aparecerá después de la siguiente lectura válida. Si la plataforma rechaza una consulta futura, no se intenta sortear el bloqueo.
- **Instagram, X, TikTok, Facebook y Weibo:** se muestran como pendientes hasta disponer de una vía oficial gratuita y autorizada para consultar esos perfiles. Las APIs oficiales requieren permisos, autorización del titular, revisión de aplicación u otros accesos que no están configurados en este proyecto.

No se usan servicios de scraping de pago, proxies, sesiones ajenas, CAPTCHA ni métodos para eludir restricciones. Un fallo conserva el último contador válido y marca el dato como desactualizado; nunca lo convierte en cero. El historial guarda capturas verificadas y permite calcular el cambio entre días cuando haya dos lecturas válidas.

## Crecimiento

- **Vistas por hora:** diferencia entre la captura actual y otra tomada aproximadamente una hora antes, normalizada a una hora.
- **Suscriptores por día:** diferencia entre la captura actual y otra de aproximadamente 24 horas antes.
- Los indicadores permanecen como “recopilando historial” hasta disponer de capturas suficientes. Las cifras de suscriptores pueden estar redondeadas u ocultas por YouTube.

## Cuota y frecuencia

La API usa `playlistItems.list`, `videos.list` y `channels.list`. Los resultados de vídeos se consultan en lotes de hasta 50 IDs. La frecuencia de 15 minutos se conserva mediante el Worker existente; no se añade ningún servicio de pago.

## Seguridad y fiabilidad

- La clave solo existe en el secret `YT_API_KEY`.
- Si falla una llamada o falta un vídeo esperado, el script termina con error y no sustituye las estadísticas válidas por datos parciales.
- El historial conserva aproximadamente 26 horas para poder calcular cambios diarios.
- Los datos públicos se guardan en `docs/stats.json`; el historial, en `data/view_history.json`.

## Estructura

```
config.json
scripts/update.py
tests/test_update.py
data/view_history.json
docs/index.html
docs/stats.json
.github/workflows/update.yml
README.md
```
