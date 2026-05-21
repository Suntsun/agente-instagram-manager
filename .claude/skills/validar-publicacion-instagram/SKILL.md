---
name: validar-publicacion-instagram
description: Validar que un borrador de Instagram en files/drafts/ está listo para publicar — caption, hashtags, objetivo, CTA, media y restricciones de marca. No publica.
---

# validar-publicacion-instagram

Skill para verificar que un borrador cumple las reglas necesarias para publicarse en Instagram vía la API oficial. **No publica.** Solo emite un veredicto `PASS` o `FAIL` con la lista de incumplimientos concretos.

## Cuándo usar

- Existe un borrador en `files/drafts/` con `status: "draft"` y el humano quiere comprobarlo.
- Antes de invocar `publicar-instagram` (esa skill ya la llama, pero también se puede ejecutar a mano).
- Tras editar manualmente un borrador.
- Tras cambios en cualquier archivo de `context/` que requieran revalidar borradores activos.

## Cuándo NO usar

- Para validar contenido de **otras plataformas** (LinkedIn, X, TikTok…). Esta skill solo cubre Instagram.
- Para evaluar **calidad estética subjetiva** de un visual. Solo se valida lo objetivable.
- Para "auditar" la cuenta en Instagram (seguidores, engagement, shadowban…). **Prohibido** — ver CLAUDE.md §13.
- Para comparar con competidores. **Prohibido**.
- Para predecir alcance o engagement. No es función del agente.

## Inputs esperados

| Campo | Obligatorio | Notas |
|---|---|---|
| `draft_id` o `draft_path` | Sí | Identificador o ruta al archivo en `files/drafts/`. |

No se acepta validación de borradores en memoria sin persistir — todo borrador validado debe existir en disco para trazabilidad.

## Procedimiento paso a paso

1. **Cargar el borrador** con `load_draft()` desde `src/draft.py`. Si no existe, parar y reportar.
2. **Verificar `status`**:
   - `draft` → continuar.
   - `validated` → re-validar (puede haber cambiado algún archivo de `context/`); continuar.
   - `approved` / `published` / `failed` → no revalidar; reportar al humano que el estado no permite revalidación sin reset explícito.
3. **Ejecutar validadores externos**:
   - `python scripts/validate_brand.py files/drafts/<id>.md` → reglas de marca.
   - `python scripts/validate_content.py files/drafts/<id>.md` → reglas de plataforma.
   Capturar exit code y output.
4. **Comprobaciones de plataforma** (deben pasar todas):
   - `caption` presente y ≤ 2.200 caracteres.
   - `hashtags` ≤ 30 y todos con formato `#palabra` (sin espacios, sin caracteres prohibidos).
   - `format` es uno de: `feed_square`, `feed_vertical`, `reel`, `carousel`.
   - Si `format = carousel`: 2 ≤ nº de elementos ≤ 10.
   - Si hay `media_path`: el archivo existe y es de un tipo compatible con `format`.
   - Si la publicación va a usar `media_url`: la URL es `https://` y, si está accesible localmente, devuelve 200.
5. **Comprobaciones de objetivo y CTA**:
   - `goal` declarado y dentro de los permitidos (`informar`, `vender`, `entretener`, `educar`, o los que defina `context/pilares_contenido.md`).
   - `cta` presente y no vacío.
   - CTA coherente con `goal` (no marcar `vender` y poner un CTA "Comenta tu opinión").
6. **Comprobaciones de marca** (vía `validate_brand.py` y relectura propia):
   - Vocabulario vetado: ninguno presente en `caption` ni en `hashtags`.
   - Hashtags vetados: ninguno presente.
   - Claims: todos los claims numéricos o comparativos del caption tienen respaldo en `context/restricciones.md` §1 (incluida fecha de caducidad de la fuente).
   - Disclaimers legales obligatorios presentes si aplica (sector regulado, sorteos, ofertas con condiciones, etc.).
   - Referencias a competidores conforme a la política de `context/restricciones.md` §4.
7. **Comprobación de confirmación humana** (si aplica): si el flujo declarativo del borrador dice "requiere doble confirmación" (p. ej. campañas pagadas, comunicados sensibles), verificar que está marcado y registrado.
8. **Construir `ValidationResult`** (`src/validators.py`):
   - `ok = True` si todas las comprobaciones pasan.
   - `failures` = lista de strings cortos, cada uno con `<categoría>: <detalle>`.
9. **Actualizar estado del borrador**:
   - Si `ok`: `status = "validated"`. Guardar.
   - Si no: dejar `status = "draft"`. **No** ocultar el motivo.
10. **Reportar al humano** con el formato de salida descrito abajo.

## Comprobaciones que SÍ entran en esta skill

- Longitud, formato, tipo de media, hashtags, vocabulario, CTA, objetivo, claims, disclaimers, integridad del archivo de borrador.

## Comprobaciones que NO entran (prohibidas)

- Predicción de engagement o alcance.
- Análisis estético subjetivo del visual.
- Comparación con publicaciones anteriores de la cuenta a través de scraping.
- Comparación con competidores.
- Métricas externas de hashtags ("¿está saturado?", "¿está baneado?") obtenidas por scraping. La única lista válida de hashtags vetados es la de `context/restricciones.md` §6.
- Detección de shadowban o cualquier diagnóstico no oficial.
- Lectura de DMs, comentarios o seguidores.

Si el humano pide cualquiera de las anteriores, rechazar citando CLAUDE.md §13.

## Errores comunes

| Error | Causa | Acción |
|---|---|---|
| `draft no encontrado` | id/ruta erróneos | Pedir ruta correcta. |
| `context/` sin archivos críticos | Proyecto sin contexto | Parar y pedir creación. |
| `caption > 2200` | Texto demasiado largo | Reportar exceso exacto. |
| `hashtags > 30` | Sobrepropuesta | Reportar exceso. |
| `hashtag vetado: #X` | Lista no consultada | Reportar el hashtag concreto. |
| `claim sin respaldo: "...%"` | Cifra inventada | Reportar el claim concreto. |
| `media no existe` | Ruta rota | Reportar ruta. |
| `format incompatible con media` | Reel con imagen estática | Reportar tipo esperado vs encontrado. |
| `CTA ausente` | Olvido en creación | Reportar y devolver a `crear-publicacion-instagram`. |

## Formato de salida esperado

```
Validación: PASS | FAIL
Borrador: files/drafts/<id>.md
Estado tras validación: validated | draft

Comprobaciones:
✓ caption_length (chars/2200)
✓ hashtag_count (n/30)
✓ vocabulary_check
✓ hashtag_blocklist
✗ claims_supported  →  "+30% ventas" no respaldado en context/restricciones.md §1
✗ cta_present       →  caption no contiene CTA

Siguiente paso:
  - PASS → publicar-instagram
  - FAIL → corregir borrador y re-validar
```

Adicionalmente, dejar trazabilidad en el propio archivo del borrador (sección `## Validación` al final del `.md`) con timestamp y resultado.

## Límites de seguridad

- **No publica.** Si tras validar el humano dice "publica", redirigir a `publicar-instagram`.
- **No modifica los archivos de `context/`** para hacer pasar un borrador. Si una regla bloquea el borrador, el borrador cambia, no la regla.
- **No silencia fallos**. Si un check falla, aparece en `failures`. Nunca devolver `PASS` con incumplimientos pendientes.
- **No invoca la API de Meta** ni consulta nada en Instagram. La validación es 100% local.
- **No usa scraping** para "verificar" hashtags, cuentas, ni nada externo.
