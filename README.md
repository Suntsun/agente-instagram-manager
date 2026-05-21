# Agente Instagram Manager

Agente desarrollado en Claude Code para crear, validar, preparar y publicar contenido en Instagram **únicamente por vías oficiales** (Instagram Graph API de Meta), con **confirmación humana explícita** antes de cada publicación.

Ver [`CLAUDE.md`](./CLAUDE.md) para objetivo, restricciones, arquitectura y flujo de publicación.

## Estado

- Validadores (`scripts/`, `src/validators.py`) — completos y testeados.
- Cliente HTTP oficial (`src/instagram_client.py`) — completo y testeado.
- Orquestador end-to-end (`.claude/skills/publicar-instagram/scripts/publish_instagram.py`) — completo.
- Tests + evals — todo en verde (`pytest`).
- Plantillas de marca (`context/`) — pendientes de rellenar para cada caso real.

## Restricciones rápidas

- Solo API oficial de Meta/Instagram.
- Nunca scraping, Selenium, Playwright ni proxies de evasión.
- Nunca publicar sin confirmación humana explícita.
- Nunca commitear secrets ni tokens.

---

## Comandos esenciales

### Instalar dependencias

```bash
# Runtime + dev (incluye pytest)
pip install -e ".[test]"

# o, sin instalar el proyecto:
pip install requests pytest
```

### Ejecutar tests y evals

```bash
pytest -v
```

Cubre tests unitarios (`src/validators.py`, `src/instagram_client.py`, `src/publisher.py`) y los 7 evals de comportamiento (`tests/test_agent_evals.py`). **Cero llamadas a la API real**, **cero tokens reales**.

### Validar entorno

```bash
# Comprobar variables sin intención de publicar
python scripts/validate_env.py

# Comprobar para una ejecución real de publicación
# Exige META_ACCESS_TOKEN, IG_USER_ID, META_API_VERSION y ALLOW_PUBLISH=true.
python scripts/validate_env.py --for-publishing
```

El script **nunca imprime** el valor del token ni de `IG_USER_ID`.

### Validar un borrador

```bash
# Validación de esquema (modo borrador)
python -m src.validators files/drafts/examples/post_actual.json

# Validación completa para publicar (image_url HTTPS, confirmed_by_user=true)
python -m src.validators files/drafts/examples/post_actual.json --for-publishing

# Validación completa + comprobar que media_path existe en disco
python -m src.validators files/drafts/examples/post_actual.json --for-publishing --check-media
```

### Validador anti-evasión

```bash
# Escanea el proyecto en busca de bibliotecas/términos prohibidos
# (Selenium, Playwright, scrape_instagram, proxychain, stealth, etc.)
python scripts/validate_no_bot_evasion.py .
```

### Publicación simulada (sin tocar la API)

El ejemplo `files/drafts/examples/post_actual.json` tiene `confirmed_by_user: false`, así que el orquestador se detiene en la validación del borrador antes de cualquier llamada de red. Útil para verificar que toda la cadena de comprobaciones funciona:

```bash
python .claude/skills/publicar-instagram/scripts/publish_instagram.py \
    files/drafts/examples/post_actual.json
```

Salida esperada: el script falla en el paso `[3/9] Validar borrador` con el mensaje `confirmed_by_user no es true`, escribe `files/drafts/resultado_publicacion.json` con `status: failed`, y devuelve exit code `1`.

### Publicación real

```bash
# 1. Crear .env a partir de .env.example y rellenar tokens reales.
# 2. En el borrador, poner confirmed_by_user: true tras revisión humana.
# 3. Activar el flag AD HOC para esa ejecución (no dejarlo persistente):

# bash / zsh
ALLOW_PUBLISH=true python .claude/skills/publicar-instagram/scripts/publish_instagram.py \
    files/drafts/<tu-borrador>.json

# PowerShell
$env:ALLOW_PUBLISH = 'true'
python .claude/skills/publicar-instagram/scripts/publish_instagram.py files/drafts/<tu-borrador>.json
Remove-Item Env:ALLOW_PUBLISH
```

El orquestador hace los 9 pasos (validaciones + consulta de quota + crear contenedor + publicar + guardar resultado). Cualquier fallo detiene la cadena y persiste el motivo en `files/drafts/resultado_publicacion.json`.
