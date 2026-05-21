"""Genera una imagen desde un prompt y devuelve una URL pública lista para Meta.

Pipeline:
    [prompt] → Pollinations.ai (generación) → Cloudinary (hosting) → URL HTTPS

Pollinations es gratuito, sin API key. Cloudinary aloja el resultado para
que Meta pueda descargarlo de forma estable (las URLs de Pollinations
funcionan, pero alojar en Cloudinary nos da control y URL fija).

Variables de entorno requeridas (leídas de `.env`):
    CLOUDINARY_CLOUD_NAME
    CLOUDINARY_API_KEY
    CLOUDINARY_API_SECRET

Uso:
    python scripts/generate_image.py "<prompt>" [--seed N] [--width N] [--height N] [--model NAME]

Por defecto: 1024x1024, modelo flux, sin logo, sin enhance automático.

Salida:
    stdout → URL pública HTTPS (Cloudinary).
    stderr → mensajes de progreso y errores.
Códigos de salida:
    0 OK · 1 entrada inválida · 2 fallo Pollinations · 3 fallo Cloudinary
"""

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from upload_image import _load_env, upload as cloudinary_upload  # type: ignore


POLLINATIONS_BASE = "https://image.pollinations.ai/prompt"


def fetch_pollinations(
    prompt: str,
    width: int,
    height: int,
    seed: int | None,
    model: str,
) -> bytes:
    encoded = quote(prompt, safe="")
    url = f"{POLLINATIONS_BASE}/{encoded}"
    params = {
        "width": str(width),
        "height": str(height),
        "model": model,
        "nologo": "true",
        "enhance": "false",
    }
    if seed is not None:
        params["seed"] = str(seed)

    print(f"Generando imagen con Pollinations (modelo={model}, {width}x{height})…", file=sys.stderr)
    resp = requests.get(url, params=params, timeout=120)
    if resp.status_code != 200:
        raise RuntimeError(f"Pollinations HTTP {resp.status_code}: {resp.text[:200]}")
    if not resp.content:
        raise RuntimeError("Pollinations devolvió respuesta vacía.")
    return resp.content


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Genera imagen y la sube a Cloudinary.")
    parser.add_argument("prompt", help="Prompt en lenguaje natural para la imagen.")
    parser.add_argument("--seed", type=int, default=None, help="Semilla para reproducibilidad.")
    parser.add_argument("--width", type=int, default=1024, help="Ancho en píxeles (def. 1024).")
    parser.add_argument("--height", type=int, default=1024, help="Alto en píxeles (def. 1024).")
    parser.add_argument("--model", default="flux", help="Modelo Pollinations (def. flux).")
    args = parser.parse_args(argv)

    if not args.prompt.strip():
        print("FALLO: prompt vacío.", file=sys.stderr)
        return 1

    project_root = Path(__file__).resolve().parent.parent
    _load_env(project_root / ".env")

    required = ["CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET"]
    missing = [v for v in required if not os.environ.get(v)]
    if missing:
        print(f"FALLO: faltan variables de Cloudinary: {', '.join(missing)}", file=sys.stderr)
        return 1

    try:
        image_bytes = fetch_pollinations(
            args.prompt, args.width, args.height, args.seed, args.model
        )
    except (RuntimeError, requests.RequestException) as exc:
        print(f"FALLO Pollinations: {exc}", file=sys.stderr)
        return 2

    suffix = ".jpg" if image_bytes[:3] == b"\xff\xd8\xff" else ".png"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir=project_root / "files" / "media") as tmp:
        tmp.write(image_bytes)
        tmp_path = Path(tmp.name)

    try:
        print("Subiendo a Cloudinary…", file=sys.stderr)
        url = cloudinary_upload(
            tmp_path,
            os.environ["CLOUDINARY_CLOUD_NAME"],
            os.environ["CLOUDINARY_API_KEY"],
            os.environ["CLOUDINARY_API_SECRET"],
        )
    except RuntimeError as exc:
        print(f"FALLO Cloudinary: {exc}", file=sys.stderr)
        return 3
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass

    print(url)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
