"""Azure configuration loaded from environment variables.

No secrets are stored in source. Keys are excluded from ``repr`` so they are
not leaked through logging of the settings object.
"""

import os
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass, field

from knowledge_rag.errors import InvalidInputError

REQUIRED_ENV_VARS = (
    "AZURE_SEARCH_ENDPOINT",
    "AZURE_SEARCH_API_KEY",
    "AZURE_SEARCH_INDEX",
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_EMBEDDING_DEPLOYMENT",
    "AZURE_OPENAI_CHAT_DEPLOYMENT",
)
DEFAULT_SEARCH_API_VERSION = "2024-07-01"
DEFAULT_OPENAI_API_VERSION = "2024-10-21"


def _parse_https_url(url: str, label: str = "URL") -> urllib.parse.SplitResult:
    if not isinstance(url, str):
        raise InvalidInputError(f"{label} must be an absolute https:// URL")
    try:
        parsed = urllib.parse.urlsplit(url)
        port = parsed.port
    except ValueError:
        raise InvalidInputError(f"{label} must be an absolute https:// URL") from None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or port == 0
        or "%" in parsed.netloc
        or "\\" in url
        or any(char.isspace() or ord(char) < 32 for char in url)
    ):
        raise InvalidInputError(f"{label} must be an absolute https:// URL without user info")
    return parsed


def _service_endpoint(url: str, label: str = "Endpoint") -> str:
    parsed = _parse_https_url(url, label)
    if parsed.path not in ("", "/") or "?" in url or "#" in url:
        raise InvalidInputError(f"{label} must be an https:// service origin")
    return url.rstrip("/")


@dataclass(frozen=True, slots=True)
class AzureSettings:
    """Connection settings for Azure AI Search and Azure OpenAI.

    Attributes:
        search_endpoint: ``https://<service>.search.windows.net``.
        search_api_key: Azure AI Search admin or query key.
        search_index: Name of an existing vector-enabled index.
        openai_endpoint: ``https://<resource>.openai.azure.com``.
        openai_api_key: Azure OpenAI key.
        embedding_deployment: Embedding model deployment name.
        chat_deployment: Chat model deployment name.
        search_api_version: Azure AI Search REST API version.
        openai_api_version: Azure OpenAI REST API version.
    """

    search_endpoint: str
    search_api_key: str = field(repr=False)
    search_index: str
    openai_endpoint: str
    openai_api_key: str = field(repr=False)
    embedding_deployment: str
    chat_deployment: str
    search_api_version: str = DEFAULT_SEARCH_API_VERSION
    openai_api_version: str = DEFAULT_OPENAI_API_VERSION

    def __post_init__(self) -> None:
        """Validate endpoints for environment and direct construction."""
        search = _service_endpoint(self.search_endpoint, "AZURE_SEARCH_ENDPOINT")
        openai = _service_endpoint(self.openai_endpoint, "AZURE_OPENAI_ENDPOINT")
        object.__setattr__(self, "search_endpoint", search)
        object.__setattr__(self, "openai_endpoint", openai)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "AzureSettings":
        """Build settings from environment variables.

        Args:
            environ: Mapping to read from; defaults to ``os.environ``.

        Returns:
            Validated settings.

        Raises:
            InvalidInputError: If required variables are missing or an endpoint
                is not HTTPS. The message names variables, never values.
        """
        env = os.environ if environ is None else environ
        missing = [name for name in REQUIRED_ENV_VARS if not env.get(name, "").strip()]
        if missing:
            raise InvalidInputError(f"Missing required environment variables: {missing}")
        return cls(
            search_endpoint=env["AZURE_SEARCH_ENDPOINT"].strip(),
            search_api_key=env["AZURE_SEARCH_API_KEY"].strip(),
            search_index=env["AZURE_SEARCH_INDEX"].strip(),
            openai_endpoint=env["AZURE_OPENAI_ENDPOINT"].strip(),
            openai_api_key=env["AZURE_OPENAI_API_KEY"].strip(),
            embedding_deployment=env["AZURE_OPENAI_EMBEDDING_DEPLOYMENT"].strip(),
            chat_deployment=env["AZURE_OPENAI_CHAT_DEPLOYMENT"].strip(),
            search_api_version=env.get("AZURE_SEARCH_API_VERSION", "").strip()
            or DEFAULT_SEARCH_API_VERSION,
            openai_api_version=env.get("AZURE_OPENAI_API_VERSION", "").strip()
            or DEFAULT_OPENAI_API_VERSION,
        )
