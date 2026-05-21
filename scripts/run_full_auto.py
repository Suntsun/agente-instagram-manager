"""run_full_auto — orquesta una publicación end-to-end sin intervención humana.

Encadena los pasos que ya existen sueltos:

    [1] Componer caption con Groq                 (compose_caption.compose)
    [2] Generar imagen con Pollinations           (generate_image.fetch_pollinations)
    [3] Guardarla en files/media/<id>.jpg
    [4] Subirla a Cloudinary                      (upload_image.upload)
    [5] Escribir borrador final con confirmed_by_user=true en files/drafts/<id>.json
    [6] (Opcional, con --publish) Invocar publish_instagram.py con ALLOW_PUBLISH=true.

Tensión arquitectónica reconocida (HANDOFF §"Tensión arquitectónica"):
- CLAUDE.md §9.1 exige confirmación humana explícita por publicación.
- En full-auto la confirmación se delega al ACTO DE CONFIGURAR Y ACTIVAR EL CRON
  (no se publica si quien controla el repo no añade `--publish` y `ALLOW_PUBLISH`).
- Sin `--publish`, el script SOLO compone, genera imagen y deja el borrador en disco.
- La red de seguridad continua = src/validators.py (estructura, longitudes, HTTPS).

Uso:
    # Dry-run (no publica, solo deja el borrador listo):
    python scripts/run_full_auto.py --idea "Iorath, arquera del clan del Norte" \\
        --pilar 1 --objetivo educar

    # Publicación real:
    python scripts/run_full_auto.py --idea "..." --pilar 1 --objetivo educar --publish

Códigos de salida:
    0  OK
    1  entrada/configuración inválida
    2  fallo en compose (Groq)
    3  fallo al generar/alojar la imagen
    4  fallo en publicación (publish_instagram.py)
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import requests

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

import compose_caption as cc  # noqa: E402
import generate_image as gi  # noqa: E402
import upload_image as ui  # noqa: E402


PROJECT_ROOT = SCRIPTS_DIR.parent
DRAFTS_DIR = PROJECT_ROOT / "files" / "drafts"
MEDIA_DIR = PROJECT_ROOT / "files" / "media"
PUBLISHER = PROJECT_ROOT / ".claude" / "skills" / "publicar-instagram" / "scripts" / "publish_instagram.py"

DEFAULT_WIDTH = 1024
DEFAULT_HEIGHT = 1280  # 4:5 vertical (formato preferido en pilares_contenido §1).
DEFAULT_IMAGE_MODEL = "flux"

EXIT_OK = 0
EXIT_INPUT = 1
EXIT_COMPOSE = 2
EXIT_IMAGE = 3
EXIT_PUBLISH = 4


def _log(msg: str) -> None:
    print(f"[run_full_auto] {msg}", file=sys.stderr)


def make_draft_id(pilar: int) -> str:
    return time.strftime("%Y%m%d-%H%M") + f"-pilar{pilar}"


def generate_and_host_image(
    image_prompt: str,
    draft_id: str,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    model: str = DEFAULT_IMAGE_MODEL,
    seed: int | None = None,
    project_root: Path | None = None,
) -> tuple[Path, str]:
    """Devuelve (ruta local relativa al project_root, URL Cloudinary HTTPS)."""
    root = project_root if project_root is not None else PROJECT_ROOT
    media_dir = root / "files" / "media"
    media_dir.mkdir(parents=True, exist_ok=True)

    _log(f"Generando imagen con Pollinations ({width}x{height}, model={model})…")
    image_bytes = gi.fetch_pollinations(image_prompt, width, height, seed, model)

    suffix = ".jpg" if image_bytes[:3] == b"\xff\xd8\xff" else ".png"
    local_path = media_dir / f"{draft_id}{suffix}"
    local_path.write_bytes(image_bytes)
    _log(f"Imagen guardada en {local_path.relative_to(root)}")

    required = ["CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET"]
    missing = [v for v in required if not os.environ.get(v)]
    if missing:
        raise RuntimeError(f"Faltan variables Cloudinary: {', '.join(missing)}")

    _log("Subiendo a Cloudinary…")
    url = ui.upload(
        local_path,
        os.environ["CLOUDINARY_CLOUD_NAME"],
        os.environ["CLOUDINARY_API_KEY"],
        os.environ["CLOUDINARY_API_SECRET"],
    )
    if not url.startswith("https://"):
        raise RuntimeError(f"Cloudinary devolvió URL no HTTPS: {url}")

    relative = local_path.relative_to(root).as_posix()
    return Path(relative), url


def write_draft(draft: dict, project_root: Path | None = None) -> Path:
    root = project_root if project_root is not None else PROJECT_ROOT
    drafts_dir = root / "files" / "drafts"
    drafts_dir.mkdir(parents=True, exist_ok=True)
    out = drafts_dir / f"{draft['id']}.json"
    out.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def invoke_publisher(draft_path: Path, project_root: Path | None = None) -> int:
    """Llama a publish_instagram.py con ALLOW_PUBLISH=true. Hereda el resto del entorno."""
    root = project_root if project_root is not None else PROJECT_ROOT
    env = os.environ.copy()
    env["ALLOW_PUBLISH"] = "true"
    try:
        rel = PUBLISHER.relative_to(root)
    except ValueError:
        rel = PUBLISHER
    _log(f"Invocando publisher: {rel}")
    proc = subprocess.run(
        [sys.executable, str(PUBLISHER), str(draft_path)],
        env=env,
        cwd=str(root),
    )
    return proc.returncode


def assemble_draft(
    payload: dict,
    idea: str,
    pilar: int,
    objetivo: str,
    draft_id: str,
    model: str,
    media_path: Path,
    image_url: str,
) -> dict:
    draft = cc.build_draft(payload, idea, pilar, objetivo, draft_id, model)
    draft["media_path"] = media_path.as_posix()
    draft["image_url"] = image_url
    draft["confirmed_by_user"] = True
    draft["status"] = "approved"
    draft["human_confirmation"] = "delegated_to_cron"
    return draft


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Orquestador full-auto.")
    parser.add_argument("--idea", required=True)
    parser.add_argument("--pilar", type=int, required=True, choices=[1, 2, 3, 4])
    parser.add_argument("--objetivo", required=True, choices=sorted(cc.OBJETIVOS_VALIDOS))
    parser.add_argument("--publish", action="store_true",
                        help="Publica de verdad (activa ALLOW_PUBLISH e invoca el publisher).")
    parser.add_argument("--id", dest="draft_id", default=None)
    parser.add_argument("--model", default=cc.DEFAULT_MODEL)
    parser.add_argument("--retries", type=int, default=1)
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH)
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT)
    parser.add_argument("--image-model", default=DEFAULT_IMAGE_MODEL)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args(argv)

    if not args.idea.strip():
        _log("FALLO: --idea vacía.")
        return EXIT_INPUT

    ui._load_env(PROJECT_ROOT / ".env")

    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        _log("FALLO: GROQ_API_KEY no definida.")
        return EXIT_INPUT

    try:
        contexto = cc.load_context(PROJECT_ROOT)
    except FileNotFoundError as exc:
        _log(f"FALLO: {exc}")
        return EXIT_INPUT

    draft_id = args.draft_id or make_draft_id(args.pilar)

    # [1] Componer
    try:
        payload, errors = cc.compose(
            args.idea, args.pilar, args.objetivo, contexto, api_key, args.model, args.retries
        )
    except (RuntimeError, requests.RequestException) as exc:
        _log(f"FALLO compose (Groq): {exc}")
        return EXIT_COMPOSE
    if errors or payload is None:
        _log("FALLO compose: validación local no superada tras reintentos.")
        for e in errors:
            _log(f"  - {e}")
        return EXIT_COMPOSE
    _log("Caption compuesto y validado.")

    # [2]+[3]+[4] Imagen
    try:
        media_path, image_url = generate_and_host_image(
            payload["image_prompt"],
            draft_id,
            width=args.width,
            height=args.height,
            model=args.image_model,
            seed=args.seed,
        )
    except (RuntimeError, requests.RequestException) as exc:
        _log(f"FALLO imagen: {exc}")
        return EXIT_IMAGE
    _log(f"Imagen alojada en Cloudinary: {image_url}")

    # [5] Ensamblar y escribir borrador final
    draft = assemble_draft(
        payload, args.idea, args.pilar, args.objetivo,
        draft_id, args.model, media_path, image_url,
    )
    draft_path = write_draft(draft)
    try:
        rel = draft_path.relative_to(PROJECT_ROOT)
    except ValueError:
        rel = draft_path
    _log(f"Borrador guardado: {rel}")

    if not args.publish:
        _log("Modo dry-run: NO se invoca al publisher. Pasa --publish para publicar.")
        print(str(draft_path))
        return EXIT_OK

    # [6] Publicar
    rc = invoke_publisher(draft_path)
    if rc != 0:
        _log(f"FALLO publisher (exit {rc}). Ver files/drafts/resultado_publicacion.json.")
        return EXIT_PUBLISH

    _log("Publicación completada.")
    print(str(draft_path))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
