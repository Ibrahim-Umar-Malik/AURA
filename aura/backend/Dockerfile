# AURA backend for Hugging Face Spaces (Docker SDK) or any container host.
# Models are downloaded at build time so the Space starts offline and fast.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/home/user/.cache/huggingface \
    HOME=/home/user

RUN useradd -m -u 1000 user
WORKDIR /home/user/app

# CPU-only PyTorch (the GPU build is ~2 GB larger and unused here).
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY --chown=user requirements.txt .
RUN pip install -r requirements.txt

USER user
# Intent model, sentiment model and ChromaDB's embedding model, baked into the image.
RUN python -c "from transformers import pipeline, AutoTokenizer, AutoModelForSequenceClassification; \
pipeline('zero-shot-classification', model='facebook/bart-large-mnli'); \
AutoTokenizer.from_pretrained('cardiffnlp/twitter-roberta-base-sentiment-latest'); \
AutoModelForSequenceClassification.from_pretrained('cardiffnlp/twitter-roberta-base-sentiment-latest'); \
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction; DefaultEmbeddingFunction()(['warm up'])"

COPY --chown=user app ./app
COPY --chown=user uploads ./uploads

# Runtime: no model downloads; audio kept in Postgres because the Space disk is wiped on restart.
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    VOICE_STORE=db \
    AURA_PRELOAD_PIPELINE=1 \
    DEBUG=false

EXPOSE 7860
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860", "--proxy-headers", "--forwarded-allow-ips", "*"]
