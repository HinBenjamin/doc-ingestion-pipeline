# Offline image (build with --platform linux/amd64): PyTorch CPU, Docling models baked in, no network needed at run time.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# CPU wheels only: the CUDA build would add ~3 GB for a server with no GPU.
RUN pip install torch==2.16.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
COPY deploy/requirements.lock.txt /tmp/requirements.lock.txt
RUN pip install -r /tmp/requirements.lock.txt

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-deps .

RUN docling-tools models download layout tableformer -o /models
# Docling downloads "main": a truncated or changed model reads PDFs badly without any error.
COPY deploy/models.sha256 /models.sha256
RUN sha256sum -c /models.sha256

# Most avis use Arial, Helvetica or Times without embedding them: with no font, the layout model sees empty boxes.
RUN apt-get update && apt-get install -y --no-install-recommends fonts-liberation fonts-liberation-sans-narrow \
    && rm -rf /var/lib/apt/lists/*

# Fixed uid: the host folders /var/lib/veille/{published,cache} belong to 10001.
RUN groupadd --system --gid 10001 ingest && useradd --system --uid 10001 --gid ingest --no-create-home ingest \
    && mkdir -p /cache /published && chown ingest:ingest /cache /published
USER ingest

ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 DOCLING_ARTIFACTS_PATH=/models TABLE_MODE=accurate

# A folder of its own: /cache itself holds the conversions made without fonts (image 1.0.0).
ENTRYPOINT ["ingest", "build", "--inbox", "/inbox", "--cache", "/cache/polices", "--published", "/published", "--reports", "/published/reports"]
