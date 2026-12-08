"""C06 tests: container and runtime configuration (static, offline)."""

import importlib.metadata as md
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
DOCKERIGNORE = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()


def test_image_runs_as_non_root_user() -> None:
    users = re.findall(r"^USER\s+(\S+)", DOCKERFILE, re.MULTILINE)
    assert users and users[-1] not in ("root", "0")
    assert DOCKERFILE.index("USER") < DOCKERFILE.index("CMD")


def test_image_has_api_healthcheck_and_default_offline_mode() -> None:
    assert re.search(r"^HEALTHCHECK .*\n?.*127\.0\.0\.1:8000/health", DOCKERFILE, re.MULTILINE)
    assert "KNOWLEDGE_RAG_MODE=offline" in DOCKERFILE
    assert '"knowledge_rag.api:app"' in DOCKERFILE
    assert "127.0.0.1:8501/_stcore/health" in DOCKERFILE
    assert "KNOWLEDGE_RAG_HEALTH_ROLE=ui" in (ROOT / "docs/DEPLOYMENT.md").read_text(
        encoding="utf-8"
    )


def test_image_contains_no_secret_material() -> None:
    assert not re.search(r"AZURE_\w*(KEY|SECRET)", DOCKERFILE)
    assert "secrets.toml" not in DOCKERFILE.replace(".streamlit/secrets.toml", "")
    for pattern in (".env", "EVIDENCE", ".venv", ".git", ".streamlit/secrets.toml"):
        assert pattern in DOCKERIGNORE, pattern


def test_streamlit_telemetry_and_error_details_are_off() -> None:
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert config["browser"]["gatherUsageStats"] is False
    assert config["client"]["showErrorDetails"] == "none"
    assert config["server"]["address"] == "127.0.0.1"
    assert "STREAMLIT_BROWSER_GATHER_USAGE_STATS=false" in DOCKERFILE


def test_requirements_pin_exactly_the_tested_versions() -> None:
    pins = {}
    for line in (ROOT / "requirements-app.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            name, version = line.split("==")
            pins[name.lower().replace("_", "-")] = version
    for package in ("fastapi", "starlette", "uvicorn", "httpx", "streamlit", "pydantic"):
        assert pins[package] == md.version(package), package
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    for spec in pyproject["project"]["optional-dependencies"]["app"]:
        name, version = spec.split("==")
        assert pins[name] == version, spec


BRAND_ASSETS = {
    "brand-header.png": "bdd3afff4bf1d944229f610c9fb2e308ce83cc6cde97d681cb7151fd9f97161b",
    "ad-astra-logo.png": "6cf855e6f7d2d5155c54475a03c487b3f138cf6c47acb93d2edb0dbcada9f638",
    "favicon.png": "6c3af6864a10a6f465dc9b106bfd6e6dbf157eeacb74049b394e102895467e87",
}


def test_image_packages_the_exact_branding_assets_and_theme() -> None:
    """C07: the approved artwork and the native theme ship in the image unchanged."""
    import hashlib

    copies = re.findall(r"^COPY\s+(.+?)\s+(\S+)$", DOCKERFILE, re.MULTILINE)
    copied = {src: dest for line_src, dest in copies for src in line_src.split()}
    for name, digest in BRAND_ASSETS.items():
        assert hashlib.sha256((ROOT / "assets" / name).read_bytes()).hexdigest() == digest
        assert copied.get(f"assets/{name}") == "./assets/"
    assert copied.get(".streamlit/config.toml") == "./.streamlit/config.toml"
    assert copied.get("streamlit_app.py") == "./"
    for pattern in DOCKERIGNORE:
        assert not pattern.strip().startswith("assets"), pattern
