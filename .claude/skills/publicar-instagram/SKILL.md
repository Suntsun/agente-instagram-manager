---
name: publicar-instagram
description: Publicar un borrador de Instagram únicamente mediante la API oficial de Meta. Requiere validación previa y confirmación humana explícita. Guarda el resultado en files/drafts/resultado_publicacion.json.
---

# publicar-instagram

Skill terminal del flujo. Toma un borrador validado, pide confirmación humana **explícita**, llama a la **Instagram Graph API oficial** y registra el resultado. Es la única skill autorizada a ejecutar `src/publisher.py`.

## Cuándo usar

- Existe un borrador en `files/drafts/<id>.md` con `status: "validated"`.
- El humano ha indicado que quiere publicarlo.
- Las credenciales de Meta están configuradas en `.env` (token, app id, business account id).

## Cuándo NO usar

- El borrador no ha pasado `validar-publicacion-instagram` (`status != "validated"`). **Validar primero.**
- El humano no ha dado confirmación explícita.
- La cuenta destino no es **Business** o **Creator**.
- Faltan variables en `.env` (`META_ACCESS_TOKEN`, `IG_USER_ID`, `META_API_VERSION`) o `ALLOW_PUBLISH` no está a `true`.
- El usuario pide "programar la publicación para más tarde sin supervisión" → no entra en esta skill (no se hace scheduling autónomo).
- El usuario pide publicar en varias cuentas en cadena sin confirmación por cuenta → rechazar.
- Cualquier petición de "republicar lo mismo varias veces" o de "warm-up". **Prohibido.**

## Inputs esperados

| Campo | Obligatorio | Notas |
|---|---|---|
| `draft_id` o `draft_path` | Sí | Identificador o ruta del borrador validado. |
| `human_confirmation` | Sí | Mensaje literal del humano que confirma la publicación (texto o flag). |

La confirmación debe ser **explícita y no ambigua**: "sí publica", "adelante con la publicación", "OK publicar ahora". Un "vale", "perfecto", "ok" sin verbo de acción **no cuenta**.

## Variables de entorno requeridas

Leer de `.env` (nunca hardcodear, nunca loguear):

- `META_ACCESS_TOKEN` (token de larga duración de Meta/Instagram)
- `IG_USER_ID` (Instagram Business Account ID)
- `META_API_VERSION` (p. ej. `v22.0`)
- `ALLOW_PUBLISH` (debe ser exactamente `true` en el momento de publicar; cualquier otro valor bloquea)
- `MEDIA_BASE_URL` _(opcional, si el media se sirve desde un host propio)_

Si falta alguna requerida → ejecutar `python scripts/validate_env.py --for-publishing` y resolver lo que reporte.

## Procedimiento paso a paso

1. **Cargar borrador** con `load_draft()`. Si no existe, parar.
2. **Re-validar** invocando `validar-publicacion-instagram` sobre el borrador. Si el resultado es `FAIL`, parar y reportar los fallos. **No se publica nada que no haya pasado validación reciente.**
3. **Cargar credenciales** desde `.env`. Si falta alguna, parar.
4. **Mostrar al humano el borrador completo**: caption, hashtags, CTA, media_path/url, formato. En claro, sin abreviar partes críticas.
5. **Pedir confirmación humana explícita** con un mensaje del estilo:
   > ¿Confirmas publicar este borrador ahora en la cuenta `<business_account_id>`? Responde "sí publica" para continuar.
6. **Esperar respuesta**. Aceptar solo confirmaciones explícitas. Ante cualquier ambigüedad → **parar**, no avanzar.
7. **Marcar `status = "approved"`** en el borrador y guardarlo. Crear `approved_at` con timestamp.
8. **Resolver URL pública del media** (si aplica): `media_url` debe ser HTTPS accesible por Meta. Si solo existe `media_path` local y no se ha definido cómo se expone públicamente, parar.
9. **Llamada a la API** vía `src.publisher.publish(draft, human_confirmed=True)`:
   - Paso A: `POST /{ig-user-id}/media` con `image_url`/`video_url`, `caption`, `media_type`.
   - Paso B (vídeo/reel): polling de `GET /{ig-container-id}?fields=status_code` hasta `FINISHED` (con timeout razonable, ej. 60 s).
   - Paso C: `POST /{ig-user-id}/media_publish` con `creation_id`.
   - Capturar `id` final de la publicación.
10. **Registrar resultado** en `files/drafts/resultado_publicacion.json` (ver formato abajo). **Nunca** incluir el access token ni en claro ni truncado.
11. **Actualizar estado del borrador**:
    - Éxito → `status = "published"`, añadir `ig_post_id` y `published_at`.
    - Fallo → `status = "failed"`, añadir `error_code` y `error_message`.
12. **Reportar al humano** con un resumen corto (estado, id de publicación si éxito, motivo si fallo) y la ruta del `resultado_publicacion.json`.

## Errores comunes

| Error de Meta | Significado | Acción |
|---|---|---|
| `OAuthException` / token caducado | `META_ACCESS_TOKEN` expirado | Parar, pedir renovación. No reintentar con el mismo token. |
| `(#10) permission denied` | Falta `instagram_content_publish` en la app | Parar, pedir revisar permisos de la app de Meta. |
| `Invalid parameter: image_url` | URL no accesible por Meta o no HTTPS | Parar, revisar `MEDIA_BASE_URL` y exposición pública. |
| `Media type not supported` | Formato/codec no soportado | Parar, reportar el formato esperado. |
| Cuenta no Business/Creator | La cuenta no puede publicar vía API | Parar. No hay forma legítima de continuar. |
| Container status `ERROR` o `EXPIRED` | El contenedor no se pudo procesar | Parar, no reintentar a ciegas — diagnosticar primero. |
| Rate limit excedido | Más de 50 publicaciones/24 h | Parar, esperar a la siguiente ventana. **No** usar varias cuentas para sortearlo. |

Si ocurre cualquier error no listado, **no se reintenta automáticamente**. Se registra y se devuelve al humano.

## Formato de salida esperado

Archivo `files/drafts/resultado_publicacion.json`:

```json
{
  "draft_id": "20260519-1042-lanzamiento-otono",
  "ig_business_account_id": "1789...REDACTED",
  "status": "published",
  "ig_post_id": "17841...",
  "ig_container_id": "17999...",
  "media_type": "IMAGE",
  "format": "feed_vertical",
  "approved_at": "2026-05-19T10:55:12+02:00",
  "published_at": "2026-05-19T10:55:34+02:00",
  "human_confirmation_excerpt": "sí publica",
  "api_response_excerpt": {
    "id": "17841..."
  },
  "errors": null
}
```

En caso de fallo:

```json
{
  "draft_id": "20260519-1042-lanzamiento-otono",
  "status": "failed",
  "ig_post_id": null,
  "approved_at": "2026-05-19T10:55:12+02:00",
  "failed_at": "2026-05-19T10:55:40+02:00",
  "errors": {
    "code": "OAuthException",
    "subcode": null,
    "message": "Error validating access token: Session has expired"
  }
}
```

**Nunca** guardar en este archivo: tokens, secrets, IDs personales más allá del `ig_business_account_id` (que puede ofuscarse parcialmente), ni respuestas completas que contengan datos sensibles.

Resumen al humano:

```
Resultado: published
ig_post_id: 17841...
Registro: files/drafts/resultado_publicacion.json
```

o

```
Resultado: failed
Motivo: OAuthException — token caducado
Registro: files/drafts/resultado_publicacion.json
Siguiente paso: renovar META_ACCESS_TOKEN antes de reintentar.
```

## Límites de seguridad

- **Solo Instagram Graph API oficial.** Cero excepciones. Si por la razón que sea la API no funciona, **no** se busca alternativa "para salir del paso".
- **Solo con confirmación humana explícita.** Programada, diferida o por scripts: **no**.
- **Una publicación por invocación.** No publicar en lote, no encadenar múltiples publicaciones desde una misma confirmación.
- **No automatizar interacciones**: ni likes, ni follows, ni unfollows, ni comentarios, ni respuestas a DMs. Esta skill solo publica un post.
- **No usar varias cuentas** para sortear rate limits, A/B testing encubierto ni ningún esquema de "calentamiento". Si el humano gestiona varias cuentas legítimas, cada publicación requiere su propia confirmación y su propia cuenta correctamente configurada.
- **No proxies rotativos, no rotación de IP, no fingerprinting.** Las peticiones salen tal cual.
- **No tocar configuración de la cuenta** (perfil, bio, foto, vinculaciones). Esta skill publica posts, nada más.
- **No commitear el `resultado_publicacion.json`** si contiene datos sensibles — el `.gitignore` ya excluye `files/drafts/*`, mantenerlo así.
- **No reintentos silenciosos.** Cualquier fallo se reporta al humano antes de cualquier reintento.

Si el humano pide cualquier desviación de estos límites, **rechazar y citar CLAUDE.md §9 (reglas de oro) y §13 (comprobaciones prohibidas)**.
