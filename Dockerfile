FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    SKA_MODEL_CACHE=/app/models HF_HUB_DISABLE_TELEMETRY=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# Download embedding + reranker models at build time so the container starts offline.
COPY ska/__init__.py ska/config.py ska/
RUN python -c "from fastembed import TextEmbedding; from fastembed.rerank.cross_encoder import TextCrossEncoder; \
from ska.config import get_settings as g; s=g(); \
TextEmbedding(s.embedding_model, cache_dir=str(s.model_cache)); \
TextCrossEncoder(s.reranker_model, cache_dir=str(s.model_cache))"

COPY ska ska
COPY scripts scripts
COPY eval eval
COPY tests tests
COPY data data
COPY config config

# Pre-compute document embeddings into the image (fast startup).
RUN python -c "from ska.service import KnowledgeService; KnowledgeService()"

RUN useradd --create-home --uid 10001 app && mkdir -p logs reports && chown -R app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "ska.api:app", "--host", "0.0.0.0", "--port", "8000"]
