---
name: crear-publicacion-instagram
description: Generar un borrador completo de publicación para Instagram (idea, caption, hashtags, CTA y brief visual) y guardarlo en files/drafts/. No publica.
---

# crear-publicacion-instagram

Skill para producir un **borrador completo** de publicación de Instagram a partir de un tema u objetivo. El borrador queda en `files/drafts/` con `status: "draft"`. **Esta skill no publica ni valida** — son skills aparte (`validar-publicacion-instagram`, `publicar-instagram`).

## Cuándo usar

- El usuario pide crear una publicación nueva ("haz un post sobre X", "necesito un reel para Y").
- Hay que generar ideas, caption, hashtags, CTA y brief visual desde cero.
- El usuario quiere ver alternativas antes de decidir.

## Cuándo NO usar

- Ya existe un borrador en `files/drafts/` y solo hay que retocarlo → edítalo directamente.
- El usuario quiere validar un borrador existente → usa `validar-publicacion-instagram`.
- El usuario quiere publicar → usa `publicar-instagram` (que invocará validación antes).
- `context/marca.md`, `context/tono.md`, `context/publico_objetivo.md` o `context/restricciones.md` están vacíos o no existen → **detente y pide rellenarlos primero**. Sin contexto no hay borrador alineado.
- El usuario pide algo fuera del alcance: analizar competidores, scraping, growth hacking, automatización de likes/follows/DMs → rechazar (ver CLAUDE.md §13).

## Inputs esperados

| Campo | Obligatorio | Notas |
|---|---|---|
| `topic` | Sí | Tema u objetivo del post. |
| `format` | Sí | `feed_square`, `feed_vertical`, `reel`, `carousel`. |
| `audience` | No | Por defecto, la audiencia principal de `context/publico_objetivo.md`. |
| `language` | No | Por defecto `es`. |
| `media_path` | No | Ruta local en `files/media/` si ya hay un visual confirmado. |
| `goal` | No | `informar` / `vender` / `entretener` / `educar`. Si falta, deducir del topic y confirmar. |

## Procedimiento paso a paso

1. **Cargar contexto**: leer `context/marca.md`, `context/tono.md`, `context/publico_objetivo.md`, `context/pilares_contenido.md` y `context/restricciones.md`. Si alguno está vacío en sus secciones críticas (identidad, personalidad, audiencia principal, claims permitidos, hashtags vetados), **parar** y pedir que se rellene.
2. **Proponer 3 ángulos** distintos para el `topic` (titular + enfoque, 1–2 líneas cada uno). Mostrarlos al humano.
3. **Esperar elección** del humano. Si no hay respuesta clara, no asumir — preguntar.
4. **Redactar caption** alineado con `context/tono.md`:
   - Máx. 2.200 caracteres.
   - Estructura sugerida: gancho (1–2 líneas) → desarrollo → CTA.
   - Sin claims fuera de los aprobados en `context/restricciones.md` §1.
   - Sin vocabulario vetado (ver `context/tono.md` §4 y `context/restricciones.md`).
5. **Definir CTA explícito** (una sola acción clara: "Guarda este post", "Comenta X", "Visita el link en bio"…). Si el caption no contiene CTA, añadirlo.
6. **Proponer hashtags**:
   - Mezcla de marca (`context/marca.md` §8) + pilar (`context/pilares_contenido.md`) + cola larga + cola corta.
   - Máx. 30.
   - Ninguno de la lista vetada de `context/restricciones.md` §6.
7. **Generar brief visual** (coherente con `context/marca.md` §7):
   - Composición, paleta, props, encuadre, referencias.
   - Coherente con el `format` declarado.
   - Si `media_path` ya existe, describir cómo encaja con el caption.
8. **Construir el borrador** como objeto `Draft` (ver `src/draft.py`):
   - `id`: `YYYYMMDD-HHMM-<slug-corto>`.
   - `status: "draft"`.
   - Incluir `caption`, `hashtags`, `visual_brief`, `media_path` (si aplica), `goal`, `cta`.
9. **Guardar en `files/drafts/<id>.md`** usando `save_draft()`. El archivo debe ser legible para humanos (ver formato de salida abajo).
10. **Mostrar resumen al humano**: ruta, id, caption, hashtags, CTA, brief visual. Indicar siguiente paso (`validar-publicacion-instagram`).

## Errores comunes

| Error | Causa | Acción |
|---|---|---|
| `context/` incompleto | Plantillas sin rellenar | Parar, pedir rellenado. No inventar tono ni claims. |
| Caption > 2.200 caracteres | Sobreescritura | Resumir, no truncar a media palabra. |
| Más de 30 hashtags | Sobrepropuesta | Recortar priorizando hashtags de marca. |
| Hashtag vetado incluido | Lista no consultada | Releer `context/restricciones.md` §6 y regenerar. |
| Sin CTA | Olvido | Añadir CTA explícito antes de guardar. |
| Claim sin respaldo | Invención | Eliminar o sustituir por uno aprobado. |
| Formato incompatible con media | `reel` con imagen estática | Avisar y pedir clarificación al humano. |

## Formato de salida esperado

Archivo `files/drafts/<id>.md`:

```markdown
---
id: 20260519-1042-lanzamiento-otono
status: draft
created_at: 2026-05-19T10:42:00
format: feed_vertical
goal: vender
audience: clientes_recurrentes
language: es
media_path: files/media/lanzamiento-otono.jpg
---

## Caption
<texto del caption>

## CTA
<acción concreta>

## Hashtags
#hashtag1 #hashtag2 ...

## Brief visual
- Composición: ...
- Paleta: ...
- Props: ...
- Referencias: ...
```

Respuesta al humano (resumen breve):

```
Borrador creado: files/drafts/20260519-1042-lanzamiento-otono.md
- Caption: <primera línea + chars/2200>
- Hashtags: 18/30
- CTA: <texto>
- Visual: <una línea>
Siguiente paso: validar-publicacion-instagram
```

## Límites de seguridad

- **No publica** bajo ninguna circunstancia. Si el usuario pide publicar dentro de esta skill, redirigir a `publicar-instagram`.
- **No hace scraping** de Instagram, Threads, Facebook ni de competidores. Si necesita "inspiración", se basa en `context/`.
- **No consulta perfiles ajenos** ni sus métricas.
- **No genera imágenes finales** sin permiso explícito; produce briefs.
- **No inventa claims, cifras ni ofertas**. Solo usa los aprobados en `context/restricciones.md` §1 (con fuente y dentro de fecha de caducidad).
- **No suplanta personas o marcas reales** sin autorización documentada.
- **No accede a tokens ni secrets** — esta skill no toca la API.
