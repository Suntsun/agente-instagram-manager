"""Validador de publicaciones JSON para Instagram.

Comprueba la estructura y los valores de un borrador serializado en JSON.
Con `--for-publishing` exige además los campos necesarios para publicar vía
Instagram Graph API: `image_url` (HTTPS) y `confirmed_by_user = true`.
Con `--check-media` exige además que `media_path` apunte a un archivo existente
bajo el directorio actual.

Uso CLI:
    python -m src.validators files/drafts/post.json
    python -m src.validators files/drafts/post.json --for-publishing
    python -m src.validators files/drafts/post.json --for-publishing --check-media

Códigos de salida:
    0  válido
    1  inválido (errores impresos en stdout)
    2  no se pudo leer el archivo o argumentos inválidos
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path


ALLOWED_TYPES = {"feed_square", "feed_vertical", "reel", "carousel"}
ALLOWED_OBJECTIVES = {"informar", "vender", "entretener", "educar"}

MAX_CAPTION = 2200
MAX_HASHTAGS = 30


@dataclass
class ValidationResult:
    ok: bool
    errors: list[str] = field(default_factory=list)


def validate_publication(
    data: dict,
    *,
    for_publishing: bool = False,
    media_base_dir: Path | None = None,
) -> ValidationResult:
    """Valida un borrador.

    - `for_publishing`: si True, exige image_url HTTPS y confirmed_by_user=true.
    - `media_base_dir`: si se pasa, comprueba que `media_path` resuelva a un
      archivo existente bajo ese directorio. Si es None, solo se valida que el
      campo esté presente y sea string no vacío.
    """
    errors: list[str] = []

    if not isinstance(data, dict):
        return ValidationResult(ok=False, errors=["El JSON raíz debe ser un objeto."])

    _check_type(data, errors)
    _check_objective(data, errors)
    _check_caption(data, errors)
    _check_hashtags(data, errors)
    _check_cta(data, errors)
    _check_media_path(data, errors, media_base_dir)

    if for_publishing:
        _check_image_url(data, errors)
        _check_confirmation(data, errors)

    return ValidationResult(ok=not errors, errors=errors)


def _check_type(data: dict, errors: list[str]) -> None:
    value = data.get("type")
    if not value:
        errors.append("Falta 'type'.")
    elif value not in ALLOWED_TYPES:
        errors.append(
            f"'type' inválido: {value!r}. Permitidos: {sorted(ALLOWED_TYPES)}."
        )


def _check_objective(data: dict, errors: list[str]) -> None:
    value = data.get("objective")
    if not value:
        errors.append("Falta 'objective'.")
    elif value not in ALLOWED_OBJECTIVES:
        errors.append(
            f"'objective' inválido: {value!r}. Permitidos: {sorted(ALLOWED_OBJECTIVES)}."
        )


def _check_caption(data: dict, errors: list[str]) -> None:
    value = data.get("caption")
    if not isinstance(value, str) or not value.strip():
        errors.append("Falta 'caption' o está vacío.")
        return
    if len(value) > MAX_CAPTION:
        errors.append(
            f"'caption' tiene {len(value)} caracteres; máximo permitido por Instagram: {MAX_CAPTION}."
        )


def _check_hashtags(data: dict, errors: list[str]) -> None:
    value = data.get("hashtags")
    if value is None:
        errors.append("Falta 'hashtags' (debe ser una lista, puede ser vacía).")
        return
    if not isinstance(value, list):
        errors.append("'hashtags' debe ser una lista.")
        return
    if len(value) > MAX_HASHTAGS:
        errors.append(
            f"'hashtags' tiene {len(value)} elementos; máximo permitido por Instagram: {MAX_HASHTAGS}."
        )
    for h in value:
        if not isinstance(h, str):
            errors.append(f"Hashtag no es string: {h!r}.")
            continue
        if not h.startswith("#"):
            errors.append(f"Hashtag sin '#': {h!r}.")
        if any(c.isspace() for c in h):
            errors.append(f"Hashtag contiene espacios: {h!r}.")
    if len(set(value)) != len(value):
        errors.append("Hay hashtags duplicados.")


def _check_cta(data: dict, errors: list[str]) -> None:
    value = data.get("cta")
    if not isinstance(value, str) or not value.strip():
        errors.append("Falta 'cta' o está vacío.")


def _check_media_path(
    data: dict,
    errors: list[str],
    media_base_dir: Path | None,
) -> None:
    value = data.get("media_path")
    if not isinstance(value, str) or not value.strip():
        errors.append("Falta 'media_path' o está vacío.")
        return
    if media_base_dir is None:
        return
    full = Path(media_base_dir) / value
    if not full.is_file():
        errors.append(f"'media_path' no existe en disco: {value}")


def _check_image_url(data: dict, errors: list[str]) -> None:
    value = data.get("image_url")
    if not isinstance(value, str) or not value.strip():
        errors.append("Falta 'image_url' (requerido para publicar por API).")
        return
    if not value.startswith("https://"):
        errors.append(f"'image_url' debe ser HTTPS: {value!r}.")


def _check_confirmation(data: dict, errors: list[str]) -> None:
    value = data.get("confirmed_by_user")
    if value is not True:
        errors.append(
            "Falta 'confirmed_by_user' o no es true. La confirmación humana explícita es obligatoria para publicar."
        )


def _cli(argv: list[str]) -> int:
    positional = [a for a in argv if not a.startswith("--")]
    flags = {a for a in argv if a.startswith("--")}

    if len(positional) != 1:
        print(
            "Uso: python -m src.validators <ruta.json> "
            "[--for-publishing] [--check-media]"
        )
        return 2

    path = Path(positional[0])
    if not path.exists():
        print(f"No existe: {path}")
        return 2

    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        print(f"JSON inválido en {path}: {e}")
        return 2

    for_publishing = "--for-publishing" in flags
    check_media = "--check-media" in flags
    base_dir = Path.cwd() if check_media else None

    result = validate_publication(
        data,
        for_publishing=for_publishing,
        media_base_dir=base_dir,
    )

    print(f"Validación: {path}")
    print(f"Para publicar: {for_publishing}")
    if check_media:
        print(f"Comprobar media en: {base_dir}")
    if result.ok:
        print("Resultado: OK")
        return 0

    print(f"Resultado: FALLO ({len(result.errors)} error(es))")
    for err in result.errors:
        print(f"  [FAIL] {err}")
    return 1


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
