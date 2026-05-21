"""Sube una imagen local a Cloudinary y devuelve la URL pública HTTPS.

Pensado para servir como puente: una vez subida, la URL es la que se
pone en `image_url` del borrador para que Meta pueda descargar la imagen.

Variables de entorno requeridas (leídas de `.env` si existen):
    CLOUDINARY_CLOUD_NAME
    CLOUDINARY_API_KEY
    CLOUDINARY_API_SECRET

Uso:
    python scripts/upload_image.py <ruta_a_imagen>

Salida:
    stdout → la URL pública HTTPS (secure_url) si todo va bien.
    stderr → mensajes de error.
Códigos de salida:
    0 OK · 1 entrada/configuración inválida · 2 error en Cloudinary
"""

import hashlib
import os
import sys
import time
from pathlib import Path

import requests


def _load_env(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip()


def upload(file_path: Path, cloud_name: str, api_key: str, api_secret: str) -> str:
    timestamp = str(int(time.time()))
    params_to_sign = {"timestamp": timestamp}
    sorted_params = "&".join(f"{k}={v}" for k, v in sorted(params_to_sign.items()))
    signature = hashlib.sha1((sorted_params + api_secret).encode("utf-8")).hexdigest()

    url = f"https://api.cloudinary.com/v1_1/{cloud_name}/image/upload"
    with open(file_path, "rb") as f:
        files = {"file": (file_path.name, f)}
        data = {"api_key": api_key, "timestamp": timestamp, "signature": signature}
        resp = requests.post(url, files=files, data=data, timeout=60)

    if resp.status_code != 200:
        msg = "(sin mensaje)"
        try:
            msg = resp.json().get("error", {}).get("message", msg)
        except ValueError:
            msg = resp.text[:200]
        raise RuntimeError(f"Cloudinary HTTP {resp.status_code}: {msg}")

    body = resp.json()
    secure_url = body.get("secure_url")
    if not secure_url:
        raise RuntimeError("Cloudinary no devolvió secure_url en la respuesta.")
    return secure_url


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Uso: python scripts/upload_image.py <ruta_a_imagen>", file=sys.stderr)
        return 1

    file_path = Path(argv[0]).expanduser().resolve()
    if not file_path.exists() or not file_path.is_file():
        print(f"FALLO: archivo no encontrado o no es un fichero: {file_path}", file=sys.stderr)
        return 1

    project_root = Path(__file__).resolve().parent.parent
    _load_env(project_root / ".env")

    required = ["CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET"]
    missing = [v for v in required if not os.environ.get(v)]
    if missing:
        print(f"FALLO: faltan variables de Cloudinary: {', '.join(missing)}", file=sys.stderr)
        return 1

    try:
        url = upload(
            file_path,
            os.environ["CLOUDINARY_CLOUD_NAME"],
            os.environ["CLOUDINARY_API_KEY"],
            os.environ["CLOUDINARY_API_SECRET"],
        )
    except RuntimeError as exc:
        print(f"FALLO: {exc}", file=sys.stderr)
        return 2

    print(url)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
