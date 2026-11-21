"""Azure AI Search and Azure OpenAI adapters over the REST APIs.

The adapters use the standard library HTTP client through an injectable
``post`` callable so request construction and response parsing can be tested
offline. They have not been verified against live Azure services in this
chunk; see README "Verified limitations".
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from http.client import HTTPException
from typing import Any

from knowledge_rag.config import AzureSettings, _parse_https_url, _service_endpoint
from knowledge_rag.errors import InvalidInputError, ProviderError
from knowledge_rag.models import Chunk, SearchHit
from knowledge_rag.pipeline import PipelineConfig, RagPipeline
from knowledge_rag.providers import _is_finite_number, _valid_search_hit

JsonPost = Callable[[str, Mapping[str, str], Mapping[str, Any]], dict[str, Any]]
DEFAULT_TIMEOUT_SECONDS = 30.0


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        """Reject redirects without forwarding API keys to the next hop."""
        return None


def urllib_post_json(
    url: str,
    headers: Mapping[str, str],
    payload: Mapping[str, Any],
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """POST JSON over HTTPS and return the decoded JSON object.

    Args:
        url: Absolute ``https://`` URL.
        headers: Request headers (for example ``api-key``).
        payload: JSON-serialisable request body.
        timeout: Socket timeout in seconds.

    Returns:
        The decoded response object.

    Raises:
        InvalidInputError: If ``url`` is not HTTPS.
        ProviderError: On HTTP errors (including redirects), network errors,
            timeouts, or a response that is not a JSON object.
    """
    _parse_https_url(url)
    request = urllib.request.Request(  # noqa: S310 - scheme restricted to https above
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        opener = urllib.request.build_opener(_NoRedirects())
        with opener.open(request, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        exc.close()
        raise ProviderError(f"Azure request failed with HTTP {exc.code}") from None
    except TimeoutError:
        raise ProviderError("Azure request timed out") from None
    except (OSError, HTTPException, ValueError):
        raise ProviderError("Azure request failed") from None
    try:
        decoded = json.loads(body) if body else {}
    except (ValueError, RecursionError):
        raise ProviderError("Azure returned an invalid JSON response") from None
    if not isinstance(decoded, dict):
        raise ProviderError("Azure response is not a JSON object")
    return decoded


def _as_vector(value: object) -> list[float]:
    if (
        not isinstance(value, list)
        or not value
        or not all(_is_finite_number(x) for x in value)
    ):
        raise ProviderError("Response contained a malformed embedding vector")
    return [float(x) for x in value]


class AzureOpenAIEmbeddingProvider:
    """Embeddings via an Azure OpenAI embedding deployment.

    Args:
        endpoint: Azure OpenAI resource endpoint.
        api_key: Azure OpenAI key.
        deployment: Embedding deployment name.
        api_version: REST API version.
        post: JSON POST transport.
    """

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        deployment: str,
        api_version: str,
        post: JsonPost = urllib_post_json,
    ) -> None:
        encoded_deployment = urllib.parse.quote(deployment, safe="")
        self._url = (
            f"{_service_endpoint(endpoint)}/openai/deployments/{encoded_deployment}"
            f"/embeddings?api-version={urllib.parse.quote(api_version)}"
        )
        self._headers = {"api-key": api_key}
        self._post = post

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed texts.

        Args:
            texts: Texts to embed.

        Returns:
            One vector per text in input order.

        Raises:
            ProviderError: On transport failure or malformed response.
        """
        if not texts:
            return []
        body = self._post(self._url, self._headers, {"input": list(texts)})
        data = body.get("data")
        if not isinstance(data, list) or len(data) != len(texts):
            raise ProviderError("Embedding response has wrong number of items")
        vectors: dict[int, list[float]] = {}
        for item in data:
            index = item.get("index") if isinstance(item, dict) else None
            if type(index) is not int or not 0 <= index < len(texts) or index in vectors:
                raise ProviderError("Embedding response has a missing or invalid item index")
            vectors[index] = _as_vector(item.get("embedding"))
        ordered = [vectors[index] for index in range(len(texts))]
        if len({len(vector) for vector in ordered}) != 1:
            raise ProviderError("Embedding response has inconsistent vector dimensions")
        return ordered


class AzureOpenAIChatProvider:
    """Chat completions via an Azure OpenAI chat deployment.

    Args:
        endpoint: Azure OpenAI resource endpoint.
        api_key: Azure OpenAI key.
        deployment: Chat deployment name.
        api_version: REST API version.
        max_tokens: Upper bound on completion tokens.
        post: JSON POST transport.
    """

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        deployment: str,
        api_version: str,
        max_tokens: int = 500,
        post: JsonPost = urllib_post_json,
    ) -> None:
        if type(max_tokens) is not int or max_tokens <= 0:
            raise InvalidInputError("max_tokens must be a positive integer")
        encoded_deployment = urllib.parse.quote(deployment, safe="")
        self._url = (
            f"{_service_endpoint(endpoint)}/openai/deployments/{encoded_deployment}"
            f"/chat/completions?api-version={urllib.parse.quote(api_version)}"
        )
        self._headers = {"api-key": api_key}
        self._max_tokens = max_tokens
        self._post = post

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Generate a completion with temperature set to zero.

        Args:
            system_prompt: Instructions for the model.
            user_prompt: Grounded question prompt.

        Returns:
            The completion text.

        Raises:
            ProviderError: On transport failure, content filtering, or
                malformed response.
        """
        payload = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0,
            "max_tokens": self._max_tokens,
        }
        body = self._post(self._url, self._headers, payload)
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ProviderError("Chat response has no choices")
        choice = choices[0]
        if choice.get("finish_reason") == "content_filter":
            raise ProviderError("Chat completion was blocked by the content filter")
        if choice.get("finish_reason") == "length":
            raise ProviderError("Chat completion was truncated")
        message = choice.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ProviderError("Chat response has no message content")
        return content


class AzureAISearchIndex:
    """Vector index backed by an existing Azure AI Search index.

    The index must already exist with fields ``id`` (key, string),
    ``content`` (string), ``source`` (string, filterable), ``chunk_index``
    (Int32) and a vector field (default ``content_vector``) whose dimensions
    match the embedding deployment. This class does not create indexes.

    Args:
        endpoint: Azure AI Search service endpoint.
        api_key: Azure AI Search key.
        index_name: Name of the index.
        api_version: REST API version.
        vector_field: Name of the vector field.
        post: JSON POST transport.
    """

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        index_name: str,
        api_version: str,
        vector_field: str = "content_vector",
        post: JsonPost = urllib_post_json,
    ) -> None:
        encoded_index = urllib.parse.quote(index_name, safe="")
        base = f"{_service_endpoint(endpoint)}/indexes/{encoded_index}/docs"
        query = f"?api-version={urllib.parse.quote(api_version)}"
        self._index_url = f"{base}/index{query}"
        self._search_url = f"{base}/search{query}"
        self._headers = {"api-key": api_key}
        self._vector_field = vector_field
        self._post = post

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        """Merge-or-upload chunks and vectors.

        Args:
            chunks: Chunks to store.
            vectors: One vector per chunk.

        Raises:
            InvalidInputError: If lengths differ.
            ProviderError: On transport failure or if any document fails to index.
        """
        if len(chunks) != len(vectors):
            raise InvalidInputError(
                f"Got {len(chunks)} chunks but {len(vectors)} vectors; counts must match"
            )
        if not chunks:
            return
        documents = [
            {
                "@search.action": "mergeOrUpload",
                "id": chunk.chunk_id,
                "content": chunk.text,
                "source": chunk.source,
                "chunk_index": chunk.index,
                self._vector_field: list(vector),
            }
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        body = self._post(self._index_url, self._headers, {"value": documents})
        results = body.get("value")
        if not isinstance(results, list) or any(
            not isinstance(result, dict)
            or not isinstance(result.get("key"), str)
            or not isinstance(result.get("status"), bool)
            for result in results
        ):
            raise ProviderError("Index response is malformed")
        if Counter(result["key"] for result in results) != Counter(c.chunk_id for c in chunks):
            raise ProviderError("Index response does not match the submitted documents")
        failed = sum(not result["status"] for result in results)
        if failed:
            raise ProviderError(f"{failed} of {len(documents)} documents failed to index")

    def search(self, vector: Sequence[float], top_k: int) -> list[SearchHit]:
        """Run a pure vector query.

        Args:
            vector: Query vector.
            top_k: Maximum number of hits.

        Returns:
            Hits ordered as returned by the service.

        Raises:
            ProviderError: On transport failure or malformed response.
        """
        payload = {
            "select": "id,content,source,chunk_index",
            "top": top_k,
            "vectorQueries": [
                {"kind": "vector", "vector": list(vector), "fields": self._vector_field, "k": top_k}
            ],
        }
        body = self._post(self._search_url, self._headers, payload)
        value = body.get("value")
        if not isinstance(value, list):
            raise ProviderError("Search response is malformed")
        hits: list[SearchHit] = []
        for item in value:
            try:
                chunk = Chunk(item["id"], item["source"], item["chunk_index"], item["content"])
                score = item["@search.score"]
            except (KeyError, TypeError):
                raise ProviderError("Search response item is malformed") from None
            hit = SearchHit(chunk, score)
            if not _valid_search_hit(hit):
                raise ProviderError("Search response item is malformed")
            hits.append(hit)
        return hits[:top_k]


def build_azure_pipeline(
    settings: AzureSettings, config: PipelineConfig | None = None
) -> RagPipeline:
    """Wire the Azure adapters into a :class:`RagPipeline`.

    Args:
        settings: Azure connection settings.
        config: Optional pipeline limits. ``min_score`` must be calibrated for
            Azure AI Search scoring before production use.

    Returns:
        A pipeline backed by Azure services. No network call is made here.
    """
    return RagPipeline(
        embedder=AzureOpenAIEmbeddingProvider(
            settings.openai_endpoint,
            settings.openai_api_key,
            settings.embedding_deployment,
            settings.openai_api_version,
        ),
        index=AzureAISearchIndex(
            settings.search_endpoint,
            settings.search_api_key,
            settings.search_index,
            settings.search_api_version,
        ),
        chat=AzureOpenAIChatProvider(
            settings.openai_endpoint,
            settings.openai_api_key,
            settings.chat_deployment,
            settings.openai_api_version,
        ),
        config=config,
    )
