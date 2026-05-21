"""Tests del orquestador full-auto.

Sin red: mockeamos compose, fetch_pollinations, upload y subprocess.run.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import compose_caption as cc  # noqa: E402
import run_full_auto as rfa  # noqa: E402


def _good_payload(**overrides) -> dict:
    base = {
        "caption": (
            "Dicen que Iorath tensa el arco antes que la voz.\n"
            "Bajo la luna creciente, el clan del Norte la nombró arquera primera.\n"
            "⚔️ ¿Y tú, en qué clan caerías?\n"
            "\n"
            "Imagen generada por IA."
        ),
        "hashtags": [
            "#RetratosFelinos", "#warriorcats", "#fantasyart",
            "#clanDelNorte", "#arqueraPrimera", "#leyendaFelina",
        ],
        "cta": "¿Y tú, en qué clan caerías?",
        "image_prompt": "epic fantasy painting of a cat warrior archer, cinematic lighting",
    }
    base.update(overrides)
    return base


class TestMakeDraftId:

    def test_format(self):
        draft_id = rfa.make_draft_id(1)
        assert draft_id.endswith("-pilar1")
        date_part = draft_id.split("-pilar")[0]
        assert len(date_part) == 13  # YYYYMMDD-HHMM
        assert date_part[8] == "-"


class TestAssembleDraft:

    def test_marks_confirmed_and_approved(self):
        draft = rfa.assemble_draft(
            _good_payload(), "idea", 1, "educar",
            "20260521-2200-pilar1", "llama-x",
            Path("files/media/20260521-2200-pilar1.jpg"),
            "https://res.cloudinary.com/x/image/upload/y.jpg",
        )
        assert draft["confirmed_by_user"] is True
        assert draft["status"] == "approved"
        assert draft["human_confirmation"] == "delegated_to_cron"
        assert draft["media_path"] == "files/media/20260521-2200-pilar1.jpg"
        assert draft["image_url"].startswith("https://")
        assert draft["pilar"] == 1
        assert draft["caption"]
        assert len(draft["hashtags"]) >= 5


class TestWriteDraft:

    def test_writes_json_to_drafts_dir(self, tmp_path):
        draft = {"id": "abc", "caption": "x", "hashtags": ["#a"]}
        out = rfa.write_draft(draft, project_root=tmp_path)
        assert out == tmp_path / "files" / "drafts" / "abc.json"
        loaded = json.loads(out.read_text(encoding="utf-8"))
        assert loaded["id"] == "abc"


class TestGenerateAndHostImage:

    def test_happy_path(self, tmp_path, monkeypatch):
        # Mockear Pollinations: bytes de JPG falsos.
        def fake_fetch(prompt, width, height, seed, model):
            assert width == 1024 and height == 1280
            return b"\xff\xd8\xff" + b"fake-jpeg-bytes"

        def fake_upload(file_path, cloud_name, api_key, api_secret):
            assert Path(file_path).exists()
            return f"https://res.cloudinary.com/{cloud_name}/image/upload/v1/x.jpg"

        monkeypatch.setattr(rfa.gi, "fetch_pollinations", fake_fetch)
        monkeypatch.setattr(rfa.ui, "upload", fake_upload)
        monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "test_cloud")
        monkeypatch.setenv("CLOUDINARY_API_KEY", "k")
        monkeypatch.setenv("CLOUDINARY_API_SECRET", "s")

        media_path, url = rfa.generate_and_host_image(
            "epic fantasy painting", "20260521-2300-pilar1",
            project_root=tmp_path,
        )
        assert media_path.as_posix() == "files/media/20260521-2300-pilar1.jpg"
        assert (tmp_path / media_path).exists()
        assert url.startswith("https://res.cloudinary.com/test_cloud/")

    def test_rejects_missing_cloudinary_env(self, tmp_path, monkeypatch):
        monkeypatch.setattr(rfa.gi, "fetch_pollinations",
                            lambda *a, **k: b"\xff\xd8\xfffake")
        for v in ["CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET"]:
            monkeypatch.delenv(v, raising=False)

        with pytest.raises(RuntimeError, match="Cloudinary"):
            rfa.generate_and_host_image(
                "prompt", "id-x", project_root=tmp_path,
            )

    def test_rejects_non_https_url(self, tmp_path, monkeypatch):
        monkeypatch.setattr(rfa.gi, "fetch_pollinations",
                            lambda *a, **k: b"\xff\xd8\xfffake")
        monkeypatch.setattr(rfa.ui, "upload", lambda *a, **k: "http://insecure")
        monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "c")
        monkeypatch.setenv("CLOUDINARY_API_KEY", "k")
        monkeypatch.setenv("CLOUDINARY_API_SECRET", "s")

        with pytest.raises(RuntimeError, match="HTTPS"):
            rfa.generate_and_host_image(
                "prompt", "id-x", project_root=tmp_path,
            )


class TestInvokePublisher:

    def test_sets_allow_publish_in_env(self, tmp_path, monkeypatch):
        captured = {}

        class FakeProc:
            returncode = 0

        def fake_run(cmd, env, cwd):
            captured["env"] = env
            captured["cmd"] = cmd
            captured["cwd"] = cwd
            return FakeProc()

        monkeypatch.setattr(rfa.subprocess, "run", fake_run)
        rc = rfa.invoke_publisher(tmp_path / "draft.json", project_root=tmp_path)
        assert rc == 0
        assert captured["env"]["ALLOW_PUBLISH"] == "true"
        assert "draft.json" in captured["cmd"][-1]


class TestMainDryRun:

    def _patch_externals(self, monkeypatch, tmp_path):
        # compose devuelve payload bueno
        monkeypatch.setattr(rfa.cc, "compose",
                            lambda *a, **k: (_good_payload(), []))
        # load_context no toca disco real
        monkeypatch.setattr(rfa.cc, "load_context", lambda root: "(CTX)")
        # imagen e idiomas
        monkeypatch.setattr(rfa.gi, "fetch_pollinations",
                            lambda *a, **k: b"\xff\xd8\xfffake")
        monkeypatch.setattr(rfa.ui, "upload",
                            lambda *a, **k: "https://res.cloudinary.com/x/y.jpg")
        monkeypatch.setattr(rfa.ui, "_load_env", lambda p: None)
        # env requerido
        monkeypatch.setenv("GROQ_API_KEY", "gsk_fake")
        monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "c")
        monkeypatch.setenv("CLOUDINARY_API_KEY", "k")
        monkeypatch.setenv("CLOUDINARY_API_SECRET", "s")
        # apuntar las constantes globales del módulo al tmp_path
        monkeypatch.setattr(rfa, "PROJECT_ROOT", tmp_path)
        monkeypatch.setattr(rfa, "DRAFTS_DIR", tmp_path / "files" / "drafts")
        monkeypatch.setattr(rfa, "MEDIA_DIR", tmp_path / "files" / "media")

    def test_dry_run_creates_draft_and_skips_publisher(self, tmp_path, monkeypatch):
        self._patch_externals(monkeypatch, tmp_path)
        publisher_calls = []
        monkeypatch.setattr(rfa, "invoke_publisher",
                            lambda *a, **k: publisher_calls.append(a) or 0)

        rc = rfa.main([
            "--idea", "Iorath del clan del Norte",
            "--pilar", "1",
            "--objetivo", "educar",
            "--id", "20260521-2300-pilar1",
        ])
        assert rc == 0
        assert publisher_calls == []
        draft_path = tmp_path / "files" / "drafts" / "20260521-2300-pilar1.json"
        assert draft_path.exists()
        draft = json.loads(draft_path.read_text(encoding="utf-8"))
        assert draft["confirmed_by_user"] is True
        assert draft["status"] == "approved"
        assert draft["image_url"].startswith("https://")
        assert draft["media_path"].startswith("files/media/")

    def test_publish_flag_invokes_publisher(self, tmp_path, monkeypatch):
        self._patch_externals(monkeypatch, tmp_path)
        publisher_calls = []

        def fake_publisher(draft_path, project_root=None):
            publisher_calls.append(draft_path)
            return 0

        monkeypatch.setattr(rfa, "invoke_publisher", fake_publisher)

        rc = rfa.main([
            "--idea", "Iorath",
            "--pilar", "1",
            "--objetivo", "educar",
            "--id", "20260521-2300-pilar1",
            "--publish",
        ])
        assert rc == 0
        assert len(publisher_calls) == 1
        assert publisher_calls[0].name == "20260521-2300-pilar1.json"

    def test_publisher_failure_propagates(self, tmp_path, monkeypatch):
        self._patch_externals(monkeypatch, tmp_path)
        monkeypatch.setattr(rfa, "invoke_publisher", lambda *a, **k: 1)

        rc = rfa.main([
            "--idea", "Iorath",
            "--pilar", "1",
            "--objetivo", "educar",
            "--publish",
        ])
        assert rc == rfa.EXIT_PUBLISH

    def test_missing_groq_key_fails(self, tmp_path, monkeypatch):
        self._patch_externals(monkeypatch, tmp_path)
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        rc = rfa.main([
            "--idea", "x", "--pilar", "1", "--objetivo", "educar",
        ])
        assert rc == rfa.EXIT_INPUT

    def test_compose_validation_failure_returns_compose_exit(self, tmp_path, monkeypatch):
        self._patch_externals(monkeypatch, tmp_path)
        monkeypatch.setattr(rfa.cc, "compose",
                            lambda *a, **k: (_good_payload(caption="malo"),
                                             ["falta el disclaimer obligatorio"]))
        rc = rfa.main([
            "--idea", "x", "--pilar", "1", "--objetivo", "educar",
        ])
        assert rc == rfa.EXIT_COMPOSE
