"""Thin HTTP client the Streamlit UI uses to reach the FastAPI backend.

The UI never imports the service or the RAG components directly. Every
operation goes through these backend contracts.
"""

import os
from typing import Any

import httpx

API_URL_ENV_VAR = "KNOWLEDGE_RAG_API_URL"
DEFAULT_API_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT_SECONDS = 60.0
LIVE_TIMEOUT_SECONDS = 75.0


class BackendError(Exception):
    """A backend call failed. ``message`` is safe to show to the reviewer."""

    def __init__(self, status: int | None, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class ApiClient:
    """Calls the knowledge API.

    Args:
        client: An ``httpx.Client`` whose base URL points at the backend. In
            tests this can be FastAPI's ``TestClient``.
    """

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    @classmethod
    def from_env(cls) -> "ApiClient":
        """Build a client for ``KNOWLEDGE_RAG_API_URL`` (default ``http://127.0.0.1:8000``).

        Returns:
            The client.

        Raises:
            BackendError: If the URL is not an http(s) URL.
        """
        try:
            url = httpx.URL(os.environ.get(API_URL_ENV_VAR, DEFAULT_API_URL).strip())
        except (httpx.InvalidURL, ValueError):
            raise BackendError(
                None, "bad_config", f"{API_URL_ENV_VAR} must be an HTTP origin"
            ) from None
        if (
            url.scheme not in ("http", "https")
            or not url.host
            or url.userinfo
            or url.path != "/"
            or url.query
            or url.fragment
        ):
            raise BackendError(None, "bad_config", f"{API_URL_ENV_VAR} must be an HTTP origin")
        return cls(httpx.Client(base_url=url, timeout=DEFAULT_TIMEOUT_SECONDS, trust_env=False))

    def _call(
        self,
        method: str,
        path: str,
        json: dict[str, object] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        try:
            if timeout is None:
                response = self._client.request(method, path, json=json)
            else:
                response = self._client.request(method, path, json=json, timeout=timeout)
        except httpx.HTTPError:
            raise BackendError(None, "unreachable", "The backend API is unreachable.") from None
        try:
            body = response.json()
        except ValueError:
            body = None
        if response.status_code >= 400:
            error = body.get("error", {}) if isinstance(body, dict) else {}
            if not isinstance(error, dict):
                error = {}
            if response.status_code == 503 and isinstance(body, dict) and "ready" in body:
                error = {"code": "not_ready", "message": body.get("detail", "not ready")}
            raise BackendError(
                response.status_code,
                str(error.get("code", "http_error")),
                str(error.get("message", f"Backend returned HTTP {response.status_code}.")),
            )
        if not isinstance(body, dict):
            raise BackendError(response.status_code, "bad_response", "Backend returned non-JSON.")
        return body

    def status(self) -> dict[str, Any]:
        """GET /api/v1/status."""
        return self._call("GET", "/api/v1/status")

    def ingest_samples(self, names: list[str]) -> dict[str, Any]:
        """POST /api/v1/ingest/samples."""
        return self._call("POST", "/api/v1/ingest/samples", {"names": names})

    def ask(self, question: str, top_k: int = 3) -> dict[str, Any]:
        """POST /api/v1/ask."""
        return self._call("POST", "/api/v1/ask", {"question": question, "top_k": top_k})

    def agent(self, question: str) -> dict[str, Any]:
        """POST /api/v1/agent."""
        return self._call("POST", "/api/v1/agent", {"question": question})

    def orchestrate(self, question: str) -> dict[str, Any]:
        """POST /api/v1/orchestrate."""
        return self._call("POST", "/api/v1/orchestrate", {"question": question})

    def evaluation(self) -> dict[str, Any]:
        """GET /api/v1/evaluation."""
        return self._call("GET", "/api/v1/evaluation")

    # LIVE BYOK. The connection (including keys) is sent per call and is never
    # stored on this shared client: no attributes, headers or cookies.

    def live_validate(
        self, connection: dict[str, str], session_handle: str | None
    ) -> dict[str, Any]:
        """POST /api/v1/live/validate with explicit consent and cost acknowledgement."""
        body: dict[str, object] = {
            "connection": connection, "consent": True, "cost_acknowledged": True,
        }
        if session_handle:
            body["session_handle"] = session_handle
        return self._call("POST", "/api/v1/live/validate", body, timeout=LIVE_TIMEOUT_SECONDS)

    def _live_run(
        self,
        operation: str,
        connection: dict[str, str],
        session_handle: str,
        authorization: str,
        question: str,
    ) -> dict[str, Any]:
        body: dict[str, object] = {
            "connection": connection,
            "consent": True,
            "cost_acknowledged": True,
            "session_handle": session_handle,
            "authorization": authorization,
            "question": question,
        }
        return self._call("POST", f"/api/v1/live/{operation}", body, timeout=LIVE_TIMEOUT_SECONDS)

    def live_ask(
        self, connection: dict[str, str], session_handle: str, authorization: str, question: str
    ) -> dict[str, Any]:
        """POST /api/v1/live/ask."""
        return self._live_run("ask", connection, session_handle, authorization, question)

    def live_agent(
        self, connection: dict[str, str], session_handle: str, authorization: str, question: str
    ) -> dict[str, Any]:
        """POST /api/v1/live/agent."""
        return self._live_run("agent", connection, session_handle, authorization, question)

    def live_orchestrate(
        self, connection: dict[str, str], session_handle: str, authorization: str, question: str
    ) -> dict[str, Any]:
        """POST /api/v1/live/orchestrate."""
        return self._live_run("orchestrate", connection, session_handle, authorization, question)

    def live_revoke(self, session_handle: str) -> dict[str, Any]:
        """POST /api/v1/live/revoke (no keys)."""
        return self._call("POST", "/api/v1/live/revoke", {"session_handle": session_handle})
