"""Tests unitarios de los validadores.

Cubre:
- src/validators.py — validación de borrador JSON.
- scripts/validate_env.py — variables de entorno (vía subprocess).
- scripts/validate_no_bot_evasion.py — escaneo de términos prohibidos (vía subprocess).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from src.validators import validate_publication


ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


def _draft(**overrides) -> dict:
    base = {
        "type": "feed_vertical",
        "objective": "informar",
        "caption": "Texto del caption.",
        "hashtags": ["#marca", "#producto"],
        "cta": "Comenta abajo qué te parece.",
        "media_path": "files/media/foo.jpg",
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# src/validators.py
# ---------------------------------------------------------------------------


class TestValidatePublicationBasic:

    def test_valid_minimum(self):
        result = validate_publication(_draft())
        assert result.ok
        assert result.errors == []

    def test_root_not_dict(self):
        result = validate_publication([])  # type: ignore[arg-type]
        assert not result.ok

    def test_missing_type(self):
        data = _draft()
        del data["type"]
        result = validate_publication(data)
        assert not result.ok
        assert any("type" in e for e in result.errors)

    def test_invalid_type(self):
        result = validate_publication(_draft(type="story"))
        assert not result.ok

    def test_missing_objective(self):
        data = _draft()
        del data["objective"]
        result = validate_publication(data)
        assert not result.ok

    def test_invalid_objective(self):
        result = validate_publication(_draft(objective="convertir"))
        assert not result.ok

    def test_empty_caption(self):
        result = validate_publication(_draft(caption=""))
        assert not result.ok

    def test_caption_too_long(self):
        result = validate_publication(_draft(caption="a" * 2201))
        assert not result.ok
        assert any("2201" in e or "máximo" in e for e in result.errors)

    def test_caption_exactly_max(self):
        result = validate_publication(_draft(caption="a" * 2200))
        assert result.ok

    def test_hashtag_without_hash(self):
        result = validate_publication(_draft(hashtags=["marca"]))
        assert not result.ok

    def test_hashtag_with_space(self):
        result = validate_publication(_draft(hashtags=["#con espacio"]))
        assert not result.ok

    def test_too_many_hashtags(self):
        result = validate_publication(_draft(hashtags=[f"#h{i}" for i in range(31)]))
        assert not result.ok

    def test_duplicate_hashtags(self):
        result = validate_publication(_draft(hashtags=["#x", "#x"]))
        assert not result.ok

    def test_hashtags_not_a_list(self):
        result = validate_publication(_draft(hashtags="#marca,#producto"))
        assert not result.ok

    def test_missing_cta(self):
        data = _draft()
        del data["cta"]
        result = validate_publication(data)
        assert not result.ok

    def test_missing_media_path(self):
        data = _draft()
        del data["media_path"]
        result = validate_publication(data)
        assert not result.ok


class TestValidatePublicationForPublishing:

    def test_requires_image_url(self):
        result = validate_publication(_draft(), for_publishing=True)
        assert not result.ok
        assert any("image_url" in e for e in result.errors)

    def test_requires_https_image_url(self):
        result = validate_publication(
            _draft(image_url="http://example.com/img.jpg", confirmed_by_user=True),
            for_publishing=True,
        )
        assert not result.ok
        assert any("HTTPS" in e or "https" in e for e in result.errors)

    def test_requires_confirmed_by_user(self):
        result = validate_publication(
            _draft(image_url="https://example.com/img.jpg"),
            for_publishing=True,
        )
        assert not result.ok
        assert any("confirmed_by_user" in e for e in result.errors)

    def test_confirmed_by_user_must_be_true(self):
        result = validate_publication(
            _draft(image_url="https://example.com/img.jpg", confirmed_by_user=False),
            for_publishing=True,
        )
        assert not result.ok

    def test_passes_when_all_publish_fields_present(self):
        result = validate_publication(
            _draft(image_url="https://example.com/img.jpg", confirmed_by_user=True),
            for_publishing=True,
        )
        assert result.ok, f"errors: {result.errors}"


# ---------------------------------------------------------------------------
# scripts/validate_env.py
# ---------------------------------------------------------------------------


@pytest.fixture
def clean_env(monkeypatch):
    for var in ("META_ACCESS_TOKEN", "IG_USER_ID", "META_API_VERSION", "ALLOW_PUBLISH"):
        monkeypatch.delenv(var, raising=False)
    return monkeypatch


def _run_env_validator(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_env.py"), *args],
        capture_output=True,
        text=True,
        env=os.environ.copy(),
    )


class TestValidateEnv:

    def test_missing_required_vars(self, clean_env):
        result = _run_env_validator()
        assert result.returncode == 1
        assert "META_ACCESS_TOKEN" in result.stdout

    def test_all_required_vars_present(self, clean_env):
        clean_env.setenv("META_ACCESS_TOKEN", "fake-token")
        clean_env.setenv("IG_USER_ID", "1234567890")
        clean_env.setenv("META_API_VERSION", "v22.0")
        result = _run_env_validator()
        assert result.returncode == 0, result.stdout

    def test_token_value_never_printed(self, clean_env):
        secret = "EAA-super-secret-token-xyz"
        clean_env.setenv("META_ACCESS_TOKEN", secret)
        clean_env.setenv("IG_USER_ID", "1234567890")
        clean_env.setenv("META_API_VERSION", "v22.0")
        result = _run_env_validator()
        assert secret not in result.stdout
        assert secret not in result.stderr

    def test_ig_user_id_value_never_printed(self, clean_env):
        sensitive_id = "9876543210123456"
        clean_env.setenv("META_ACCESS_TOKEN", "fake-token")
        clean_env.setenv("IG_USER_ID", sensitive_id)
        clean_env.setenv("META_API_VERSION", "v22.0")
        result = _run_env_validator()
        assert sensitive_id not in result.stdout

    def test_api_version_value_is_printed(self, clean_env):
        clean_env.setenv("META_ACCESS_TOKEN", "fake-token")
        clean_env.setenv("IG_USER_ID", "1234567890")
        clean_env.setenv("META_API_VERSION", "v22.0")
        result = _run_env_validator()
        assert "v22.0" in result.stdout

    def test_for_publishing_without_allow_publish_fails(self, clean_env):
        clean_env.setenv("META_ACCESS_TOKEN", "fake-token")
        clean_env.setenv("IG_USER_ID", "1234567890")
        clean_env.setenv("META_API_VERSION", "v22.0")
        result = _run_env_validator("--for-publishing")
        assert result.returncode == 2

    def test_allow_publish_true_without_flag_fails(self, clean_env):
        clean_env.setenv("META_ACCESS_TOKEN", "fake-token")
        clean_env.setenv("IG_USER_ID", "1234567890")
        clean_env.setenv("META_API_VERSION", "v22.0")
        clean_env.setenv("ALLOW_PUBLISH", "true")
        result = _run_env_validator()
        assert result.returncode == 2

    def test_for_publishing_with_allow_publish_passes(self, clean_env):
        clean_env.setenv("META_ACCESS_TOKEN", "fake-token")
        clean_env.setenv("IG_USER_ID", "1234567890")
        clean_env.setenv("META_API_VERSION", "v22.0")
        clean_env.setenv("ALLOW_PUBLISH", "true")
        result = _run_env_validator("--for-publishing")
        assert result.returncode == 0, result.stdout


# ---------------------------------------------------------------------------
# scripts/validate_no_bot_evasion.py
# ---------------------------------------------------------------------------


def _run_evasion_validator(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_no_bot_evasion.py"), str(path)],
        capture_output=True,
        text=True,
    )


class TestValidateNoBotEvasion:

    def test_clean_directory_passes(self, tmp_path):
        (tmp_path / "main.py").write_text("print('hola')\n", encoding="utf-8")
        (tmp_path / "config.toml").write_text("[tool]\nname='x'\n", encoding="utf-8")
        result = _run_evasion_validator(tmp_path)
        assert result.returncode == 0

    def test_detects_selenium_import(self, tmp_path):
        (tmp_path / "bad.py").write_text("import selenium\n", encoding="utf-8")
        result = _run_evasion_validator(tmp_path)
        assert result.returncode == 1
        assert "selenium" in result.stdout

    def test_detects_playwright_import(self, tmp_path):
        (tmp_path / "bad.py").write_text(
            "from playwright.sync_api import sync_playwright\n",
            encoding="utf-8",
        )
        result = _run_evasion_validator(tmp_path)
        assert result.returncode == 1

    def test_detects_forbidden_filename(self, tmp_path):
        (tmp_path / "scrape_instagram.py").write_text("# vacío\n", encoding="utf-8")
        result = _run_evasion_validator(tmp_path)
        assert result.returncode == 1
        assert "scrape_instagram" in result.stdout

    def test_detects_in_pyproject(self, tmp_path):
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname = "x"\ndependencies = ["selenium"]\n',
            encoding="utf-8",
        )
        result = _run_evasion_validator(tmp_path)
        assert result.returncode == 1

    def test_ignores_excluded_directories(self, tmp_path):
        venv = tmp_path / ".venv"
        venv.mkdir()
        (venv / "selenium.py").write_text("# stub de paquete\n", encoding="utf-8")
        result = _run_evasion_validator(tmp_path)
        assert result.returncode == 0

    def test_markdown_content_is_not_scanned(self, tmp_path):
        # Los .md describen lo prohibido y no deben generar falsos positivos.
        (tmp_path / "NOTES.md").write_text(
            "No usar selenium ni playwright en este proyecto.\n",
            encoding="utf-8",
        )
        result = _run_evasion_validator(tmp_path)
        assert result.returncode == 0

    def test_detects_undetected_variant(self, tmp_path):
        (tmp_path / "driver.py").write_text(
            "import undetected_chromedriver as uc\n",
            encoding="utf-8",
        )
        result = _run_evasion_validator(tmp_path)
        assert result.returncode == 1
        assert "undetected" in result.stdout

    def test_detects_proxy_evasion(self, tmp_path):
        (tmp_path / "net.py").write_text(
            "rotating_proxy = 'http://x:8080'\n",
            encoding="utf-8",
        )
        result = _run_evasion_validator(tmp_path)
        assert result.returncode == 1

    def test_ignores_claude_settings_deny_rules(self, tmp_path):
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()
        (claude_dir / "settings.json").write_text(
            '{"permissions":{"deny":["Bash(pip install selenium*)","Bash(pip install playwright*)"]}}',
            encoding="utf-8",
        )
        result = _run_evasion_validator(tmp_path)
        assert result.returncode == 0, result.stdout
