# C06 application image: one image, two processes.
#   API (default command):  uvicorn knowledge_rag.api:app on port 8000
#   UI  (command override): streamlit run streamlit_app.py on port 8501
# No secrets are baked in. The image defaults to the D1 public demonstration:
# OFFLINE mode with the public-demo restrictions, which reject any other mode.
# A private LIVE deployment must override both settings explicitly and needs
# separate authorization (docs/DEPLOYMENT.md).
#
# Base image pinned by digest for reproducible builds. To take security
# updates, resolve the current python:3.12-slim digest, rebuild, and rerun
# the full test and smoke procedure before replacing this value.
FROM python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b

LABEL org.opencontainers.image.source="https://github.com/dmortalla/dm-aiep-capstone-track-03" \
      org.opencontainers.image.description="Knowledge Intelligence System: OFFLINE public demo (FastAPI + Streamlit)" \
      org.opencontainers.image.licenses="NOASSERTION"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src \
    KNOWLEDGE_RAG_MODE=offline \
    KNOWLEDGE_RAG_PUBLIC_DEMO=true \
    KNOWLEDGE_RAG_API_URL=http://127.0.0.1:8000 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_CLIENT_SHOW_ERROR_DETAILS=none

WORKDIR /app

COPY requirements-app.txt ./
RUN pip install --no-compile -r requirements-app.txt

COPY src ./src
COPY streamlit_app.py ./
COPY .streamlit/config.toml ./.streamlit/config.toml
# Approved branding artwork, read locally by streamlit_app.py (no remote assets).
COPY assets/brand-header.png assets/ad-astra-logo.png assets/favicon.png ./assets/

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser
USER 10001

EXPOSE 8000 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; url = 'http://127.0.0.1:8501/_stcore/health' if os.environ.get('KNOWLEDGE_RAG_HEALTH_ROLE') == 'ui' else 'http://127.0.0.1:8000/health'; urllib.request.urlopen(url, timeout=4).close()"

CMD ["uvicorn", "knowledge_rag.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
