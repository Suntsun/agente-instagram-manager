#!/usr/bin/env python3
"""publish_instagram — orquestador end-to-end de publicación.

Toma un borrador JSON y lo publica vía la Instagram Graph API oficial,
pasando por todas las comprobaciones obligatorias:

    1. Validar entorno          scripts/validate_env.py --for-publishing
    2. Validar anti-evasión     scripts/validate_no_bot_evasion.py
    3. Validar borrador         src.validators.validate_publication(for_publishing=True)
    4. confirmed_by_user=true   (comprobación explícita)
    5. ALLOW_PUBLISH=true       (comprobación explícita)
    6. Consultar límite         InstagramClient.get_content_publishing_limit()
    7. Crear contenedor         InstagramClient.create_media_container(image_url, caption)
    8. Publicar contenedor      InstagramClient.publish_media_container(creation_id)
    9. Guardar resultado        files/drafts/resultado_publicacion.json

Reglas (CLAUDE.md §9, §10):
- Si falta cualquier requisito, NO se publica.
- Cero reintentos automáticos: cada error sube y se persiste.
- Cero scraping, cero navegadores automatizados, cero proxies de evasión.
- El token nunca se logea ni se persiste en el archivo de resultado.

Uso:
    python publish_instagram.py <ruta/al/borrador.json>

Códigos de salida:
    0  publicado correctamente
    1  fallo de validación (algún requisito previo no se cumple)
    2  fallo en la llamada a la API
    3  error de argumentos o archivo no legible
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Resolución del project root (el script vive en .claude/skills/.../scripts/)
# ---------------------------------------------------------------------------


def _resolve_project_root() -> Path:
    here = Path(__file__).resolve().parent
    for candidate in [here, *here.parents]:
        if (candidate / "pyproject.toml").exists() and (candidate / "CLAUDE.md").exists():
            return candidate
    raise SystemExit("No se encontró el project root (pyproject.toml + CLAUDE.md).")


PROJECT_ROOT = _resolve_project_root()
sys.path.insert(0, str(PROJECT_ROOT))

# Importaciones tras ajustar sys.path
from src.instagram_client import (  # noqa: E402
    InstagramAPIError,
    InstagramClient,
    InstagramClientError,
)
from src.validators import validate_publication  # noqa: E402


# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------


RESULT_FILE = PROJECT_ROOT / "files" / "drafts" / "resultado_publicacion.json"
ENV_VALIDATOR = PROJECT_ROOT / "scripts" / "validate_env.py"
EVASION_VALIDATOR = PROJECT_ROOT / "scripts" / "validate_no_bot_evasion.py"

EXIT_OK = 0
EXIT_VALIDATION = 1
EXIT_API = 2
EXIT_ARGS = 3

TOTAL_STEPS = 9


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _print_step(idx: int, label: str, status: str, detail: str = "") -> None:
    line = f"  [{idx}/{TOTAL_STEPS}] {label:<28} {status}"
    if detail:
        line += f"  ({detail})"
    print(line)


def _save_result(payload: dict[str, Any]) -> None:
    RESULT_FILE.parent.mkdir(parents=True, exist_ok=True)
    RESULT_FILE.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _fail(
    *,
    draft_id: str | None,
    reason: str,
    details: list[str] | None = None,
    code: str | None = None,
    exit_code: int = EXIT_VALIDATION,
) -> int:
    payload = {
        "draft_id": draft_id,
        "status": "failed",
        "failed_at": _now_iso(),
        "failure_reason": reason,
        "failure_details": details or [],
        "failure_code": code,
        "ig_post_id": None,
        "ig_container_id": None,
    }
    _save_result(payload)
    print()
    print("Resultado: FAILED")
    print(f"Motivo:   {reason}")
    if code:
        print(f"Código:   {code}")
    if details:
        print("Detalles:")
        for line in details:
            print(f"  - {line}")
    try:
        print(f"Archivo:  {RESULT_FILE.relative_to(PROJECT_ROOT)}")
    except ValueError:
        print(f"Archivo:  {RESULT_FILE}")
    return exit_code


def _load_draft(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.exists():
        return None, f"No existe el archivo: {path}"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        return None, f"JSON inválido en {path}: {exc}"
    if not isinstance(data, dict):
        return None, "El JSON raíz debe ser un objeto."
    return data, None


def _run_external(script: Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env=os.environ.copy(),
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, output


def _output_lines(output: str, limit: int = 10) -> list[str]:
    lines = [line for line in output.splitlines() if line.strip()]
    return lines[:limit]


def _parse_limit(response: dict) -> tuple[int | None, int | None]:
    try:
        data = response.get("data", [])
        if not data:
            return None, None
        entry = data[0]
        usage = entry.get("quota_usage")
        total = entry.get("config", {}).get("quota_total")
        if isinstance(usage, int) and isinstance(total, int):
            return usage, total
    except (TypeError, AttributeError):
        pass
    return None, None


def _describe_api_error(exc: Exception) -> str:
    if isinstance(exc, InstagramAPIError):
        body = exc.body if isinstance(exc.body, dict) else {}
        err = body.get("error") if isinstance(body.get("error"), dict) else {}
        msg = err.get("message") or ""
        etype = err.get("type") or "APIError"
        return f"{etype} ({exc.status_code}): {msg}".strip(": ").strip()
    return str(exc) or type(exc).__name__


def _error_code(exc: Exception) -> str | None:
    if isinstance(exc, InstagramAPIError):
        body = exc.body if isinstance(exc.body, dict) else {}
        err = body.get("error") if isinstance(body.get("error"), dict) else {}
        code = err.get("code")
        if code is not None:
            return str(code)
        return f"http_{exc.status_code}"
    return type(exc).__name__


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Uso: python publish_instagram.py <ruta/al/borrador.json>")
        return EXIT_ARGS

    draft_path = Path(argv[0]).resolve()
    print("=== publish_instagram ===")
    print(f"Borrador: {draft_path}")
    print()

    draft, err = _load_draft(draft_path)
    if draft is None:
        print(f"Error: {err}")
        return EXIT_ARGS

    draft_id = draft.get("id") if isinstance(draft.get("id"), str) else None

    # [1] Validar entorno
    rc, output = _run_external(ENV_VALIDATOR, "--for-publishing")
    if rc != 0:
        _print_step(1, "Validar entorno", "FAIL")
        return _fail(
            draft_id=draft_id,
            reason="validate_env falló (--for-publishing)",
            details=_output_lines(output),
        )
    _print_step(1, "Validar entorno", "OK")

    # [2] Validar anti-evasión
    rc, output = _run_external(EVASION_VALIDATOR, str(PROJECT_ROOT))
    if rc != 0:
        _print_step(2, "Validar anti-evasión", "FAIL")
        return _fail(
            draft_id=draft_id,
            reason="validate_no_bot_evasion encontró coincidencias",
            details=_output_lines(output),
        )
    _print_step(2, "Validar anti-evasión", "OK")

    # [3] Validar borrador (incluye comprobación de que el media existe en disco)
    val = validate_publication(draft, for_publishing=True, media_base_dir=PROJECT_ROOT)
    if not val.ok:
        _print_step(3, "Validar borrador", "FAIL")
        return _fail(
            draft_id=draft_id,
            reason="borrador inválido",
            details=val.errors,
        )
    _print_step(3, "Validar borrador", "OK")

    # [4] confirmed_by_user (defensa explícita además de [3])
    if draft.get("confirmed_by_user") is not True:
        _print_step(4, "confirmed_by_user=true", "FAIL")
        return _fail(
            draft_id=draft_id,
            reason="confirmed_by_user no es true",
            details=["La confirmación humana explícita es obligatoria."],
        )
    _print_step(4, "confirmed_by_user=true", "OK")

    # [5] ALLOW_PUBLISH=true (defensa explícita además de [1])
    if os.environ.get("ALLOW_PUBLISH", "").strip().lower() != "true":
        _print_step(5, "ALLOW_PUBLISH=true", "FAIL")
        return _fail(
            draft_id=draft_id,
            reason="ALLOW_PUBLISH no es 'true'",
            details=["El flag debe activarse explícitamente para esta ejecución."],
        )
    _print_step(5, "ALLOW_PUBLISH=true", "OK")

    # ---- Fase API ----
    client: InstagramClient | None = None
    creation_id: str | None = None
    ig_post_id: str | None = None

    try:
        # [6] Consultar límite (también crea el cliente)
        try:
            client = InstagramClient()
            limit_response = client.get_content_publishing_limit()
        except (InstagramAPIError, InstagramClientError) as exc:
            _print_step(6, "Consultar límite", "FAIL")
            return _fail(
                draft_id=draft_id,
                reason=f"Fallo al consultar límite: {_describe_api_error(exc)}",
                code=_error_code(exc),
                exit_code=EXIT_API,
            )

        usage, quota = _parse_limit(limit_response)
        if usage is not None and quota is not None:
            if usage >= quota:
                _print_step(6, "Consultar límite", "FAIL", f"{usage}/{quota}")
                return _fail(
                    draft_id=draft_id,
                    reason="Quota de publicación agotada en la ventana de 24h",
                    details=[f"Usado {usage}/{quota}. Esperar a la siguiente ventana."],
                    exit_code=EXIT_API,
                )
            _print_step(6, "Consultar límite", "OK", f"{usage}/{quota} usadas")
        else:
            _print_step(6, "Consultar límite", "OK", "estructura desconocida")

        # [7] Crear contenedor
        try:
            container_response = client.create_media_container(
                image_url=draft["image_url"],
                caption=draft.get("caption", ""),
            )
        except (InstagramAPIError, InstagramClientError) as exc:
            _print_step(7, "Crear contenedor", "FAIL")
            return _fail(
                draft_id=draft_id,
                reason=f"Fallo al crear contenedor: {_describe_api_error(exc)}",
                code=_error_code(exc),
                exit_code=EXIT_API,
            )
        creation_id = container_response.get("id")
        if not creation_id:
            _print_step(7, "Crear contenedor", "FAIL")
            return _fail(
                draft_id=draft_id,
                reason="La respuesta no contiene 'id' del contenedor",
                exit_code=EXIT_API,
            )
        _print_step(7, "Crear contenedor", "OK", f"id={creation_id}")

        # [8] Publicar contenedor
        try:
            publish_response = client.publish_media_container(creation_id)
        except (InstagramAPIError, InstagramClientError) as exc:
            _print_step(8, "Publicar contenedor", "FAIL")
            return _fail(
                draft_id=draft_id,
                reason=f"Fallo al publicar: {_describe_api_error(exc)}",
                code=_error_code(exc),
                exit_code=EXIT_API,
            )
        ig_post_id = publish_response.get("id")
        if not ig_post_id:
            _print_step(8, "Publicar contenedor", "FAIL")
            return _fail(
                draft_id=draft_id,
                reason="La respuesta no contiene 'id' del post publicado",
                exit_code=EXIT_API,
            )
        _print_step(8, "Publicar contenedor", "OK", f"post_id={ig_post_id}")

    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass

    # [9] Guardar resultado
    result = {
        "draft_id": draft_id,
        "status": "published",
        "ig_post_id": ig_post_id,
        "ig_container_id": creation_id,
        "media_type": "IMAGE",
        "format": draft.get("type"),
        "objective": draft.get("objective"),
        "published_at": _now_iso(),
        "human_confirmation": "confirmed_by_user=true",
        "errors": None,
    }
    _save_result(result)
    _print_step(9, "Guardar resultado", "OK")

    print()
    print("Resultado: PUBLISHED")
    print(f"ig_post_id: {ig_post_id}")
    try:
        print(f"Archivo:    {RESULT_FILE.relative_to(PROJECT_ROOT)}")
    except ValueError:
        print(f"Archivo:    {RESULT_FILE}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
