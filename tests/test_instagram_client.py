"""Tests del cliente Instagram Graph API.

Mockean `requests.Session.request` — no se hace ninguna llamada de red real.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
import requests

from src.instagram_client import (
    InstagramAPIError,
    InstagramClient,
    InstagramClientError,
)


REQUIRED_ENV = {
    "META_ACCESS_TOKEN": "fake-token-do-not-leak",
    "IG_USER_ID": "1234567890",
    "META_API_VERSION": "v22.0",
}


@pytest.fixture
def env(monkeypatch):
    for var, value in REQUIRED_ENV.items():
        monkeypatch.setenv(var, value)
    monkeypatch.delenv("ALLOW_PUBLISH", raising=False)
    return monkeypatch


def _mock_response(status_code: int = 200, json_data=None, text: str = "") -> MagicMock:
    response = MagicMock(spec=requests.Response)
    response.status_code = status_code
    response.text = text
    if json_data is None:
        response.json.side_effect = ValueError("no json")
    else:
        response.json.return_value = json_data
    return response


def _client_with(response):
    session = MagicMock(spec=requests.Session)
    session.request.return_value = response
    return InstagramClient(session=session), session


# ---------------------------------------------------------------------------
# Inicialización
# ---------------------------------------------------------------------------


class TestInit:

    def test_reads_from_env(self, env):
        client = InstagramClient()
        assert client._api_version == "v22.0"

    @pytest.mark.parametrize("missing_var", list(REQUIRED_ENV.keys()))
    def test_fails_when_var_missing(self, env, missing_var):
        env.delenv(missing_var, raising=False)
        with pytest.raises(InstagramClientError, match=missing_var):
            InstagramClient()

    def test_constructor_args_override_env(self, env):
        client = InstagramClient(
            access_token="arg-token",
            ig_user_id="arg-id",
            api_version="v21.0",
        )
        assert client._api_version == "v21.0"
        assert client._ig_user_id == "arg-id"


# ---------------------------------------------------------------------------
# Confidencialidad (no leak de secrets)
# ---------------------------------------------------------------------------


class TestSecretsNotLeaked:

    def test_token_not_in_repr(self, env):
        client = InstagramClient()
        token = REQUIRED_ENV["META_ACCESS_TOKEN"]
        assert token not in repr(client)
        assert token not in str(client)

    def test_ig_user_id_not_in_repr(self, env):
        client = InstagramClient()
        assert REQUIRED_ENV["IG_USER_ID"] not in repr(client)

    def test_token_not_in_timeout_error(self, env):
        session = MagicMock(spec=requests.Session)
        session.request.side_effect = requests.Timeout("upstream timeout")
        client = InstagramClient(session=session)
        with pytest.raises(InstagramClientError) as exc_info:
            client.get_content_publishing_limit()
        assert REQUIRED_ENV["META_ACCESS_TOKEN"] not in str(exc_info.value)

    def test_token_not_in_connection_error(self, env):
        session = MagicMock(spec=requests.Session)
        session.request.side_effect = requests.ConnectionError("conn refused")
        client = InstagramClient(session=session)
        with pytest.raises(InstagramClientError) as exc_info:
            client.get_content_publishing_limit()
        assert REQUIRED_ENV["META_ACCESS_TOKEN"] not in str(exc_info.value)


# ---------------------------------------------------------------------------
# create_media_container
# ---------------------------------------------------------------------------


class TestCreateMediaContainer:

    def test_returns_json_on_success(self, env):
        client, _ = _client_with(_mock_response(200, {"id": "container-123"}))
        result = client.create_media_container("https://example.com/img.jpg", "caption")
        assert result == {"id": "container-123"}

    def test_calls_correct_endpoint_and_payload(self, env):
        client, session = _client_with(_mock_response(200, {"id": "x"}))
        client.create_media_container("https://example.com/img.jpg", "hola")
        call = session.request.call_args
        assert call.kwargs["method"] == "POST"
        assert call.kwargs["url"] == (
            "https://graph.facebook.com/v22.0/1234567890/media"
        )
        assert call.kwargs["data"] == {
            "image_url": "https://example.com/img.jpg",
            "caption": "hola",
        }
        assert call.kwargs["headers"]["Authorization"] == (
            f"Bearer {REQUIRED_ENV['META_ACCESS_TOKEN']}"
        )
        assert call.kwargs["timeout"] is not None

    def test_rejects_non_https_image_url(self, env):
        client, session = _client_with(_mock_response(200, {"id": "x"}))
        with pytest.raises(InstagramClientError, match="HTTPS"):
            client.create_media_container("http://example.com/img.jpg", "")
        session.request.assert_not_called()

    def test_rejects_non_string_image_url(self, env):
        client, _ = _client_with(_mock_response(200, {"id": "x"}))
        with pytest.raises(InstagramClientError):
            client.create_media_container(None, "")  # type: ignore[arg-type]

    def test_raises_api_error_on_400(self, env):
        body = {"error": {"message": "bad parameter", "code": 100}}
        client, _ = _client_with(_mock_response(400, body))
        with pytest.raises(InstagramAPIError) as exc_info:
            client.create_media_container("https://example.com/img.jpg", "")
        assert exc_info.value.status_code == 400
        assert exc_info.value.body == body


# ---------------------------------------------------------------------------
# publish_media_container
# ---------------------------------------------------------------------------


class TestPublishMediaContainer:

    def test_calls_correct_endpoint_and_payload(self, env):
        client, session = _client_with(_mock_response(200, {"id": "post-123"}))
        result = client.publish_media_container("container-abc")
        assert result == {"id": "post-123"}
        call = session.request.call_args
        assert call.kwargs["method"] == "POST"
        assert call.kwargs["url"] == (
            "https://graph.facebook.com/v22.0/1234567890/media_publish"
        )
        assert call.kwargs["data"] == {"creation_id": "container-abc"}

    def test_rejects_empty_creation_id(self, env):
        client, session = _client_with(_mock_response(200, {"id": "x"}))
        with pytest.raises(InstagramClientError):
            client.publish_media_container("")
        with pytest.raises(InstagramClientError):
            client.publish_media_container("   ")
        session.request.assert_not_called()


# ---------------------------------------------------------------------------
# get_content_publishing_limit
# ---------------------------------------------------------------------------


class TestGetContentPublishingLimit:

    def test_calls_correct_endpoint_with_fields(self, env):
        payload = {"data": [{"quota_usage": 3, "config": {"quota_total": 50}}]}
        client, session = _client_with(_mock_response(200, payload))
        result = client.get_content_publishing_limit()
        assert result == payload
        call = session.request.call_args
        assert call.kwargs["method"] == "GET"
        assert call.kwargs["url"] == (
            "https://graph.facebook.com/v22.0/1234567890/content_publishing_limit"
        )
        assert call.kwargs["params"] == {"fields": "config,quota_usage"}


# ---------------------------------------------------------------------------
# Manejo de errores
# ---------------------------------------------------------------------------


class TestErrorHandling:

    def test_5xx_raises_api_error(self, env):
        client, _ = _client_with(_mock_response(503, {"error": {"message": "down"}}))
        with pytest.raises(InstagramAPIError) as exc_info:
            client.get_content_publishing_limit()
        assert exc_info.value.status_code == 503

    def test_timeout_raises_client_error(self, env):
        session = MagicMock(spec=requests.Session)
        session.request.side_effect = requests.Timeout()
        client = InstagramClient(session=session)
        with pytest.raises(InstagramClientError, match="Timeout"):
            client.get_content_publishing_limit()

    def test_connection_error_raises_client_error(self, env):
        session = MagicMock(spec=requests.Session)
        session.request.side_effect = requests.ConnectionError()
        client = InstagramClient(session=session)
        with pytest.raises(InstagramClientError, match="conexión"):
            client.get_content_publishing_limit()

    def test_non_json_response_raises_client_error(self, env):
        client, _ = _client_with(_mock_response(200, json_data=None, text="<html>"))
        with pytest.raises(InstagramClientError, match="JSON"):
            client.get_content_publishing_limit()

    def test_api_error_body_is_preserved(self, env):
        body = {"error": {"message": "perm denied", "code": 10, "type": "OAuthException"}}
        client, _ = _client_with(_mock_response(403, body))
        with pytest.raises(InstagramAPIError) as exc_info:
            client.publish_media_container("c-1")
        assert exc_info.value.body == body


# ---------------------------------------------------------------------------
# Context manager
# ---------------------------------------------------------------------------


class TestContextManager:

    def test_close_calls_session_close(self, env):
        session = MagicMock(spec=requests.Session)
        client = InstagramClient(session=session)
        client.close()
        session.close.assert_called_once()

    def test_with_block_closes_session(self, env):
        session = MagicMock(spec=requests.Session)
        with InstagramClient(session=session):
            pass
        session.close.assert_called_once()
