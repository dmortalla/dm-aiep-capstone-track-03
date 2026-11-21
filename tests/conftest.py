from pathlib import Path

import pytest

from knowledge_rag import NO_ANSWER_TEXT, PipelineConfig, RagPipeline, load_directory
from knowledge_rag.local import (
    ExtractiveChatProvider,
    HashingEmbeddingProvider,
    InMemorySearchIndex,
)

SAMPLE_DOCS = {
    "refund_policy.md": (
        "# Refund Policy\n\n"
        "Customers may request a full refund within 30 days of purchase. "
        "Refunds are issued to the original payment method within 5 business days. "
        "Digital gift cards are not eligible for refunds."
    ),
    "security/handbook.txt": (
        "Employees must enable multi-factor authentication on all company accounts. "
        "Passwords must be at least 14 characters long. "
        "Lost laptops must be reported to the security team within 24 hours."
    ),
    "onboarding.md": (
        "New hires receive their equipment on the first day. "
        "The onboarding buddy program pairs each new hire with a senior colleague for 90 days."
    ),
}


class SpyChat:
    """Records prompts and returns a scripted reply (or the extractive default)."""

    def __init__(self, reply: str | None = None) -> None:
        self.reply = reply
        self.calls: list[tuple[str, str]] = []
        self._default = ExtractiveChatProvider(NO_ANSWER_TEXT)

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        if self.reply is not None:
            return self.reply
        return self._default.complete(system_prompt, user_prompt)


@pytest.fixture
def docs_dir(tmp_path: Path) -> Path:
    root = tmp_path / "docs"
    for relative, text in SAMPLE_DOCS.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def config() -> PipelineConfig:
    return PipelineConfig(chunk_size=200, chunk_overlap=40, top_k=3, max_context_chars=1000)


@pytest.fixture
def chat() -> SpyChat:
    return SpyChat()


@pytest.fixture
def index() -> InMemorySearchIndex:
    return InMemorySearchIndex()


@pytest.fixture
def pipeline(
    docs_dir: Path, config: PipelineConfig, chat: SpyChat, index: InMemorySearchIndex
) -> RagPipeline:
    rag = RagPipeline(HashingEmbeddingProvider(), index, chat, config)
    rag.ingest(load_directory(docs_dir))
    return rag
