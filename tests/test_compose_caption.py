"""Tests de scripts/compose_caption.py.

Sin red: la llamada a Groq se mockea con monkeypatch sobre `call_groq`.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import compose_caption as cc  # noqa: E402


def _good_payload(**overrides) -> dict:
    base = {
        "caption": (
            "Dicen que Iorath tensa el arco antes que la voz.\n"
            "Cuando el clan del Norte la nombró arquera primera, solo el bosque escuchó.\n"
            "⚔️ ¿Y tú, en qué clan caerías?\n"
            "\n"
            "Imagen generada por IA."
        ),
        "hashtags": [
            "#RetratosFelinos",
            "#warriorcats",
            "#fantasyart",
            "#clanDelNorte",
            "#arqueraPrimera",
            "#leyendaFelina",
        ],
        "cta": "¿Y tú, en qué clan caerías?",
        "image_prompt": "epic fantasy painting of a cat warrior archer at dawn, cinematic lighting",
    }
    base.update(overrides)
    return base


class TestValidateLocal:

    def test_good_payload_passes(self):
        assert cc.validate_local(_good_payload()) == []

    def test_caption_too_long(self):
        bad = _good_payload(caption="a" * 2201)
        errors = cc.validate_local(bad)
        assert any("2200" in e for e in errors)

    def test_missing_disclaimer(self):
        bad = _good_payload(caption="Texto sin la línea final obligatoria.")
        errors = cc.validate_local(bad)
        assert any("disclaimer" in e for e in errors)

    def test_forbidden_word(self):
        caption = _good_payload()["caption"].replace("Iorath", "qué minino tan tierno")
        errors = cc.validate_local(_good_payload(caption=caption))
        assert any("minino" in e for e in errors)

    def test_forbidden_emoji(self):
        caption = _good_payload()["caption"].replace("⚔️", "🤣")
        errors = cc.validate_local(_good_payload(caption=caption))
        assert any("🤣" in e for e in errors)

    def test_malformed_hashtag(self):
        errors = cc.validate_local(_good_payload(hashtags=["#ok", "sin_almohadilla", "#x"]))
        assert any("malformado" in e for e in errors)

    def test_hashtag_with_space(self):
        errors = cc.validate_local(_good_payload(hashtags=["#con espacio", "#a", "#b", "#c", "#d"]))
        assert any("malformado" in e for e in errors)

    def test_spam_hashtag(self):
        hs = _good_payload()["hashtags"] + ["#follow4follow"]
        errors = cc.validate_local(_good_payload(hashtags=hs))
        assert any("spam" in e for e in errors)

    def test_too_many_hashtags(self):
        hs = [f"#h{i}" for i in range(31)]
        errors = cc.validate_local(_good_payload(hashtags=hs))
        assert any("30" in e for e in errors)

    def test_too_few_hashtags(self):
        errors = cc.validate_local(_good_payload(hashtags=["#a", "#b"]))
        assert any("mínimo" in e for e in errors)

    def test_no_procede_marker(self):
        bad = _good_payload(caption="[NO_PROCEDE] Idea incompatible con restricciones §5.")
        errors = cc.validate_local(bad)
        assert any("rechazó" in e for e in errors)

    def test_empty_caption(self):
        errors = cc.validate_local(_good_payload(caption=""))
        assert any("caption" in e for e in errors)

    def test_hashtags_not_list(self):
        errors = cc.validate_local(_good_payload(hashtags="#a #b"))
        assert any("hashtags" in e for e in errors)

    def test_missing_image_prompt(self):
        errors = cc.validate_local(_good_payload(image_prompt=""))
        assert any("image_prompt" in e for e in errors)


class TestBuildMessages:

    def test_includes_pillar_name(self):
        messages = cc.build_messages("Idea X", 1, "educar", "(CONTEXTO STUB)")
        system = messages[0]["content"]
        assert "Retratos heroicos" in system
        assert "educar" in messages[1]["content"]

    def test_includes_disclaimer_rule(self):
        messages = cc.build_messages("Idea X", 2, "inspirar", "(CONTEXTO STUB)")
        assert cc.DISCLAIMER_IA in messages[0]["content"]

    def test_includes_forbidden_words(self):
        messages = cc.build_messages("Idea X", 1, "educar", "(CONTEXTO STUB)")
        system = messages[0]["content"]
        for word in ["minino", "OMG", "link en bio"]:
            assert word in system

    def test_user_message_contains_idea(self):
        messages = cc.build_messages("Idea muy concreta del post", 3, "entretener", "(CONTEXTO STUB)")
        assert "Idea muy concreta del post" in messages[1]["content"]


class TestBuildDraft:

    def test_basic_structure(self):
        draft = cc.build_draft(_good_payload(), "una idea", 2, "educar", "20260521-2100-test", "llama-x")
        assert draft["id"] == "20260521-2100-test"
        assert draft["pilar"] == 2
        assert draft["pilar_nombre"] == "Microhistorias del clan"
        assert draft["objective"] == "educar"
        assert draft["idea"] == "una idea"
        assert draft["confirmed_by_user"] is False
        assert draft["status"] == "draft"
        assert draft["media_path"] == ""
        assert draft["image_url"] == ""
        assert draft["generated_by"].startswith("groq:")
        assert "generated_at" in draft


class TestCompose:

    def test_first_try_passes(self, monkeypatch):
        calls = []

        def fake_call(messages, api_key, model):
            calls.append(messages)
            return _good_payload()

        monkeypatch.setattr(cc, "call_groq", fake_call)
        payload, errors = cc.compose("idea", 1, "educar", "(CTX)", "key", "model", retries=1)
        assert errors == []
        assert payload is not None
        assert len(calls) == 1

    def test_retry_then_success(self, monkeypatch):
        responses = iter([
            _good_payload(caption="sin disclaimer"),  # fallará
            _good_payload(),                          # ok
        ])

        def fake_call(messages, api_key, model):
            return next(responses)

        monkeypatch.setattr(cc, "call_groq", fake_call)
        payload, errors = cc.compose("idea", 1, "educar", "(CTX)", "key", "model", retries=1)
        assert errors == []
        assert payload is not None

    def test_both_attempts_fail(self, monkeypatch):
        def fake_call(messages, api_key, model):
            return _good_payload(caption="sin disclaimer ni nada")

        monkeypatch.setattr(cc, "call_groq", fake_call)
        payload, errors = cc.compose("idea", 1, "educar", "(CTX)", "key", "model", retries=1)
        assert errors  # algún error queda
        assert payload is not None  # se devuelve igualmente para inspección


class TestLoadContext:

    def test_loads_real_context(self):
        text = cc.load_context(ROOT)
        # los 4 archivos están concatenados
        for name in cc.CONTEXT_FILES:
            assert name in text

    def test_missing_file_raises(self, tmp_path):
        # Estructura mínima incompleta
        (tmp_path / "context").mkdir()
        (tmp_path / "context" / "marca.md").write_text("x", encoding="utf-8")
        with pytest.raises(FileNotFoundError):
            cc.load_context(tmp_path)
