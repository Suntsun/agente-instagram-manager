"""Cliente HTTP para la Instagram Graph API oficial (Meta).

Solo realiza llamadas HTTPS a graph.facebook.com vía la API oficial.

Restricciones (CLAUDE.md §4, §9):
- No hace scraping.
- No usa navegadores automatizados.
- No usa proxies de evasión.
- Nunca imprime ni loguea secrets (token, IG_USER_ID).

Variables de entorno (validables con `scripts/validate_env.py`):
- META_ACCESS_TOKEN   token de larga duración.
- IG_USER_ID          Instagram Business Account ID.
- META_API_VERSION    p.ej. "v22.0".
"""

from __future__ import annotations

import os
from typing import Any

import requests


DEFAULT_TIMEOUT: tuple[float, float] = (5.0, 30.0)
DEFAULT_BASE_URL = "https://graph.facebook.com"


class InstagramClientError(Exception):
    """Error del cliente: config, red, parseo. No es un error de Meta."""


class InstagramAPIError(InstagramClientError):
    """Meta devolvió un código no-2xx. Lleva `status_code` y `body` saneado."""

    def __init__(self, status_code: int, body: Any, message: str = "") -> None:
        self.status_code = status_code
        self.body = body
        super().__init__(message or f"Meta API error {status_code}")


class InstagramClient:
    """Cliente para la Instagram Graph API.

    Los argumentos del constructor tienen prioridad sobre el entorno.
    Si no se pasan, se leen de `META_ACCESS_TOKEN`, `IG_USER_ID` y
    `META_API_VERSION`.
    """

    def __init__(
        self,
        access_token: str | None = None,
        ig_user_id: str | None = None,
        api_version: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: tuple[float, float] | float = DEFAULT_TIMEOUT,
        session: requests.Session | None = None,
    ) -> None:
        self._access_token = (access_token or os.environ.get("META_ACCESS_TOKEN") or "").strip()
        self._ig_user_id = (ig_user_id or os.environ.get("IG_USER_ID") or "").strip()
        self._api_version = (api_version or os.environ.get("META_API_VERSION") or "").strip()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._session = session if session is not None else requests.Session()

        if not self._access_token:
            raise InstagramClientError("META_ACCESS_TOKEN no está definido.")
        if not self._ig_user_id:
            raise InstagramClientError("IG_USER_ID no está definido.")
        if not self._api_version:
            raise InstagramClientError("META_API_VERSION no está definido.")

    # ---------- API pública ----------

    def create_media_container(self, image_url: str, caption: str = "") -> dict:
        """POST /{ig_user_id}/media — crea un contenedor de imagen."""
        if not isinstance(image_url, str) or not image_url.startswith("https://"):
            raise InstagramClientError(
                "image_url debe ser una URL HTTPS accesible por Meta."
            )
        return self._request(
            "POST",
            f"{self._ig_user_id}/media",
            data={"image_url": image_url, "caption": caption},
        )

    def publish_media_container(self, creation_id: str) -> dict:
        """POST /{ig_user_id}/media_publish — publica un contenedor existente."""
        if not isinstance(creation_id, str) or not creation_id.strip():
            raise InstagramClientError("creation_id no puede estar vacío.")
        return self._request(
            "POST",
            f"{self._ig_user_id}/media_publish",
            data={"creation_id": creation_id},
        )

    def get_content_publishing_limit(self) -> dict:
        """GET /{ig_user_id}/content_publishing_limit — quota usada vs total (50/24h)."""
        return self._request(
            "GET",
            f"{self._ig_user_id}/content_publishing_limit",
            params={"fields": "config,quota_usage"},
        )

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> "InstagramClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def __repr__(self) -> str:
        return (
            f"InstagramClient(ig_user_id=<hidden>, "
            f"api_version={self._api_version!r}, "
            f"base_url={self._base_url!r})"
        )

    # ---------- Interno ----------

    def _url(self, path: str) -> str:
        return f"{self._base_url}/{self._api_version}/{path.lstrip('/')}"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._access_token}"}

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        data: dict | None = None,
    ) -> dict:
        url = self._url(path)
        try:
            response = self._session.request(
                method=method,
                url=url,
                params=params,
                data=data,
                headers=self._headers(),
                timeout=self._timeout,
            )
        except requests.Timeout:
            raise InstagramClientError("Timeout contra la API de Meta.") from None
        except requests.ConnectionError:
            raise InstagramClientError("Error de conexión con la API de Meta.") from None
        except requests.RequestException as exc:
            raise InstagramClientError(
                f"Error HTTP contra Meta: {type(exc).__name__}."
            ) from None

        if response.status_code >= 400:
            raise InstagramAPIError(response.status_code, _safe_body(response))

        try:
            return response.json()
        except ValueError as exc:
            raise InstagramClientError(
                "La respuesta de Meta no es JSON válido."
            ) from exc


def _safe_body(response: requests.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        text = getattr(response, "text", "")
        return text[:500] if isinstance(text, str) else ""
