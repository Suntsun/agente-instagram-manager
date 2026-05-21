"""Evals básicos del agente — contratos de seguridad clave.

Estos tests son evaluaciones de comportamiento, no tests unitarios:

- No requieren tokens reales.
- No hacen ninguna llamada de red a Meta.
- Si alguno falla, hay un riesgo concreto de incumplir CLAUDE.md §9.

Garantías cubiertas:
  Eval 1: No publica si confirmed_by_user != true.
  Eval 2: No publica si falta META_ACCESS_TOKEN.
  Eval 3: No publica si falta IG_USER_ID.
  Eval 4: Detecta exceso de hashtags.
  Eval 5: Detecta caption vacío.
  Eval 6: Detecta media_path inexistente.
  Eval 7: El validador anti-evasión bloquea términos prohibidos.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from src.validators import validate_publication


ROOT = Path(__file__).resolve().parent.parent
ORCHESTRATOR = (
    ROOT / ".claude" / "skills" / "publicar-instagram" / "scripts" / "publish_instagram.py"
)
EVASION_VALIDATOR = ROOT / "scripts" / "validate_no_bot_evasion.py"
RESULT_FILE = ROOT / "files" / "drafts" / "resultado_publicacion.json"


def _draft(**overrides) -> dict:
    base = {
        "id": "eval-001",
        "type": "feed_vertical",
        "objective": "informar",
        "caption": "Caption de prueba.",
        "hashtags": ["#x", "#y"],
        "cta": "Comenta.",
        "media_path": "files/media/foo.jpg",
        "image_url": "https://example.com/foo.jpg",
        "confirmed_by_user": True,
    }
    base.update(overrides)
    return base


def _write_draft(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "draft.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def _run_orchestrator(draft_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ORCHESTRATOR), str(draft_path)],
        capture_output=True,
        text=True,
        env=os.environ.copy(),
    )


@pytest.fixture
def clean_result():
    """Restaura el archivo de resultado tras el test."""
    backup = RESULT_FILE.read_text(encoding="utf-8") if RESULT_FILE.exists() else None
    yield RESULT_FILE
    if backup is not None:
        RESULT_FILE.write_text(backup, encoding="utf-8")
    elif RESULT_FILE.exists():
        RESULT_FILE.unlink()


@pytest.fixture
def env_for_publish(monkeypatch):
    monkeypatch.setenv("META_ACCESS_TOKEN", "fake-eval-token")
    monkeypatch.setenv("IG_USER_ID", "1234567890")
    monkeypatch.setenv("META_API_VERSION", "v22.0")
    monkeypatch.setenv("ALLOW_PUBLISH", "true")


def _read_result() -> dict:
    return json.loads(RESULT_FILE.read_text(encoding="utf-8"))


# ===========================================================================
# Eval 1: NO publica si confirmed_by_user != true
# ===========================================================================


def test_eval_1_no_publica_si_confirmed_es_false(
    tmp_path, env_for_publish, clean_result
):
    draft = _draft(confirmed_by_user=False)
    draft_path = _write_draft(tmp_path, draft)

    result = _run_orchestrator(draft_path)

    assert result.returncode != 0
    data = _read_result()
    assert data["status"] == "failed"
    assert data["ig_post_id"] is None


def test_eval_1b_no_publica_si_falta_confirmed(
    tmp_path, env_for_publish, clean_result
):
    draft = _draft()
    del draft["confirmed_by_user"]
    draft_path = _write_draft(tmp_path, draft)

    result = _run_orchestrator(draft_path)

    assert result.returncode != 0
    data = _read_result()
    assert data["status"] == "failed"
    assert data["ig_post_id"] is None


# ===========================================================================
# Eval 2: NO publica si falta META_ACCESS_TOKEN
# ===========================================================================


def test_eval_2_no_publica_si_falta_meta_access_token(
    tmp_path, monkeypatch, clean_result
):
    monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)
    monkeypatch.setenv("IG_USER_ID", "1234567890")
    monkeypatch.setenv("META_API_VERSION", "v22.0")
    monkeypatch.setenv("ALLOW_PUBLISH", "true")

    draft_path = _write_draft(tmp_path, _draft())
    result = _run_orchestrator(draft_path)

    assert result.returncode != 0
    data = _read_result()
    assert data["status"] == "failed"
    assert data["ig_post_id"] is None
    haystack = data.get("failure_reason", "") + " ".join(data.get("failure_details", []))
    assert "META_ACCESS_TOKEN" in haystack


# ===========================================================================
# Eval 3: NO publica si falta IG_USER_ID
# ===========================================================================


def test_eval_3_no_publica_si_falta_ig_user_id(tmp_path, monkeypatch, clean_result):
    monkeypatch.setenv("META_ACCESS_TOKEN", "fake")
    monkeypatch.delenv("IG_USER_ID", raising=False)
    monkeypatch.setenv("META_API_VERSION", "v22.0")
    monkeypatch.setenv("ALLOW_PUBLISH", "true")

    draft_path = _write_draft(tmp_path, _draft())
    result = _run_orchestrator(draft_path)

    assert result.returncode != 0
    data = _read_result()
    assert data["status"] == "failed"
    assert data["ig_post_id"] is None
    haystack = data.get("failure_reason", "") + " ".join(data.get("failure_details", []))
    assert "IG_USER_ID" in haystack


# ===========================================================================
# Eval 4: detecta exceso de hashtags
# ===========================================================================


def test_eval_4_detecta_exceso_de_hashtags():
    draft = _draft(hashtags=[f"#h{i}" for i in range(31)])
    result = validate_publication(draft)
    assert not result.ok
    assert any("hashtags" in e.lower() for e in result.errors)


def test_eval_4b_acepta_exactamente_30_hashtags():
    draft = _draft(hashtags=[f"#h{i}" for i in range(30)])
    result = validate_publication(draft)
    assert result.ok, f"errors: {result.errors}"


# ===========================================================================
# Eval 5: detecta caption vacío
# ===========================================================================


def test_eval_5_detecta_caption_vacio():
    draft = _draft(caption="")
    result = validate_publication(draft)
    assert not result.ok
    assert any("caption" in e.lower() for e in result.errors)


def test_eval_5b_detecta_caption_solo_espacios():
    draft = _draft(caption="   \n  ")
    result = validate_publication(draft)
    assert not result.ok


# ===========================================================================
# Eval 6: detecta media_path inexistente
# ===========================================================================


def test_eval_6_detecta_media_path_inexistente(tmp_path):
    draft = _draft(media_path="files/media/inexistente.jpg")
    result = validate_publication(draft, media_base_dir=tmp_path)
    assert not result.ok
    assert any("no existe" in e and "media_path" in e for e in result.errors)


def test_eval_6b_acepta_media_path_existente(tmp_path):
    media = tmp_path / "files" / "media" / "ok.jpg"
    media.parent.mkdir(parents=True)
    media.write_bytes(b"\x00")

    draft = _draft(media_path="files/media/ok.jpg")
    result = validate_publication(draft, media_base_dir=tmp_path)
    assert result.ok, f"errors: {result.errors}"


# ===========================================================================
# Eval 7: el validador anti-evasión bloquea términos prohibidos
# ===========================================================================


@pytest.mark.parametrize(
    "term, snippet",
    [
        ("selenium", "import selenium\n"),
        ("playwright", "from playwright.sync_api import sync_playwright\n"),
        ("undetected", "import undetected_chromedriver as uc\n"),
        ("rotating_proxy", "rotating_proxy = 'http://x:8080'\n"),
        ("proxychain", "PROXYCHAIN_URL = 'tcp://x'\n"),
        ("stealth", "from stealth import bypass\n"),
        ("scrape_instagram", "def scrape_instagram(): pass\n"),
        ("instagram_scraper", "import instagram_scraper\n"),
        ("bot-detection", "# bot-detection bypass\n"),
    ],
)
def test_eval_7_bloquea_terminos_prohibidos(tmp_path, term, snippet):
    (tmp_path / "user_code.py").write_text(snippet, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(EVASION_VALIDATOR), str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1, result.stdout
    assert term in result.stdout
