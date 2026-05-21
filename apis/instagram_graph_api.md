# Instagram Graph API — uso permitido

Documento de referencia interno. Define **qué se hace y qué no se hace** con la Instagram Graph API en este proyecto. Es la única forma autorizada de interactuar con Instagram.

Fuente canónica (verificar siempre antes de implementar): <https://developers.facebook.com/docs/instagram-api/guides/content-publishing>.

---

## 1. Alcance autorizado

El agente solo usa la API oficial **para publicar contenido** en una cuenta Business o Creator vinculada a una página de Facebook.

| Operación | Permitida | Endpoint oficial |
|---|---|---|
| Publicar foto / vídeo / reel / carrusel | Sí | `POST /{ig-user-id}/media` + `/media_publish` |
| Verificar estado de un contenedor de media | Sí | `GET /{ig-container-id}?fields=status_code` |
| Consultar la cuenta propia (campos básicos) | Sí, solo para diagnosticar | `GET /{ig-user-id}?fields=username,account_type` |
| Cualquier otro endpoint | **No**, hasta autorización explícita |  |

## 2. Lo que está prohibido

Ninguna de las siguientes acciones se realiza, ni con la API oficial ni por ningún otro medio:

- Scraping del feed, perfil, hashtags, búsquedas o cualquier página de Instagram, Threads o Facebook.
- Uso de clientes no oficiales (`instagrapi`, `instaloader`, `instabot`, etc.).
- Uso de navegadores automatizados (Selenium, Playwright, Puppeteer, pyppeteer) contra Instagram.
- Uso de proxies rotativos o cualquier técnica de evasión de detección de bots.
- Endpoints no documentados públicamente por Meta.
- Lectura de DMs, comentarios o seguidores de terceros con cualquier propósito.
- Automatización de likes, follows, unfollows, comentarios masivos o DMs.
- Acciones que requieran permisos que la app no tenga aprobados oficialmente por Meta.

Si una funcionalidad solo es alcanzable por vías no oficiales, **queda fuera del alcance del agente**. Ver `CLAUDE.md` §13.

## 3. Requisitos previos

Antes de cualquier llamada:

- Cuenta de Instagram **Business** o **Creator**.
- Cuenta vinculada a una página de Facebook.
- App de Meta creada y con los siguientes permisos aprobados:
  - `instagram_basic`
  - `instagram_content_publish`
  - `pages_show_list`
  - `pages_read_engagement`
- Token de acceso de **larga duración** del usuario propietario.
- `IG_USER_ID` (Instagram Business Account ID) resuelto.

Detalles de autenticación y variables: [`meta_auth.md`](./meta_auth.md).

## 4. Flujo de publicación

```
[A] Validar entorno
    └─> python scripts/validate_env.py --for-publishing
        (verifica META_ACCESS_TOKEN, IG_USER_ID, META_API_VERSION, ALLOW_PUBLISH=true)

[B] Crear contenedor de media
    POST https://graph.facebook.com/{META_API_VERSION}/{IG_USER_ID}/media
    Body (foto):
      image_url=<URL HTTPS pública>
      caption=<texto, <=2200 chars>
    Body (vídeo / reel):
      media_type=REELS|VIDEO
      video_url=<URL HTTPS pública>
      caption=<texto>
    Body (carrusel):
      media_type=CAROUSEL
      children=<csv de creation_ids previos>
    Header:
      Authorization: Bearer {META_ACCESS_TOKEN}
    Respuesta:
      { "id": "<creation_id>" }

[C] (Solo vídeo/reel) Esperar a que el contenedor termine de procesarse
    GET https://graph.facebook.com/{META_API_VERSION}/{creation_id}?fields=status_code
    Polling con backoff hasta status_code == "FINISHED" (o "ERROR" / "EXPIRED" -> abortar).
    Timeout sugerido: 60 s.

[D] Publicar el contenedor
    POST https://graph.facebook.com/{META_API_VERSION}/{IG_USER_ID}/media_publish
    Body:
      creation_id=<id devuelto en [B]>
    Header:
      Authorization: Bearer {META_ACCESS_TOKEN}
    Respuesta:
      { "id": "<ig_post_id>" }

[E] Guardar respuesta
    files/drafts/resultado_publicacion.json
    Sin token ni datos sensibles. Estructura definida en
    .claude/skills/publicar-instagram/SKILL.md "Formato de salida esperado".
```

Cada paso falla cerrado: si [A] falla, no se intenta [B]; si [C] devuelve `ERROR`/`EXPIRED`, no se intenta [D]; etc. Sin reintentos silenciosos.

## 5. Límites a respetar

| Límite | Valor | Origen |
|---|---|---|
| Publicaciones por cuenta cada 24 h | 50 | Meta — verificar docs vigentes |
| Caracteres en el caption | 2 200 | Instagram |
| Hashtags por publicación | 30 | Instagram |
| Elementos de un carrusel | 2 a 10 | Instagram |
| Procesado de vídeo (espera máx.) | ~60 s | recomendado por Meta |
| URL del media accesible por Meta | HTTPS pública | requerido |

Si se alcanza un límite, se **espera a la siguiente ventana**. No se rota cuenta para sortearlo.

## 6. Errores frecuentes y reacción

| Código / síntoma | Causa probable | Reacción |
|---|---|---|
| `OAuthException` | Token caducado o revocado | Detener, pedir renovación. No reintentar con el mismo token. |
| `(#10) Application does not have permission for this action` | Falta `instagram_content_publish` aprobado en la app | Detener, revisar permisos de la app de Meta. |
| `Invalid parameter: image_url` | URL no accesible por Meta, o no HTTPS | Detener, comprobar exposición pública del media. |
| `Media type not supported` | Formato/codec del archivo no admitido | Detener, no convertir sobre la marcha. |
| Container status `ERROR` o `EXPIRED` | Procesado fallido o ventana agotada | Detener. Diagnosticar antes de reintentar. |
| Rate limit excedido | Más de 50 publicaciones / 24 h | Esperar a la siguiente ventana. **No** usar otra cuenta. |

## 7. Versionado y compatibilidad

- Versión declarada en `META_API_VERSION` (ej. `v22.0`).
- No se hardcodea la versión en `src/`. Toda llamada construye la URL con la versión leída del entorno.
- Antes de cambiar de versión, revisar el changelog oficial de Meta. Pueden cambiar parámetros, valores admitidos de `media_type` y permisos.

## 8. Trazabilidad

- Toda llamada a Meta produce un registro en `files/drafts/resultado_publicacion.json` con: timestamp de aprobación, timestamp de publicación, `ig_post_id`, `creation_id`, formato, `media_type` y, si hay error, código y mensaje.
- **Nunca** se persiste el token, ni completo ni parcial, en logs, archivos del repositorio ni en stdout.

## 9. Referencias internas

- Reglas operativas del agente: `CLAUDE.md` §8 (APIs), §9 (reglas de oro), §13 (comprobaciones prohibidas).
- Skill que orquesta la llamada: `.claude/skills/publicar-instagram/SKILL.md`.
- Implementación del cliente: `src/publisher.py` (guardrails ya implementados, integración HTTP pendiente).
- Configuración y variables: [`meta_auth.md`](./meta_auth.md).
