# syntax=docker/dockerfile:1.5

FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH="/usr/local/bin:$PATH"

WORKDIR /app

# Install Python dependencies first for better cache reuse
COPY requirements.txt ./
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --upgrade pip \
    && pip install -r requirements.txt

# Copy source code
COPY src ./src
COPY config ./config
COPY scripts ./scripts

ENV PYTHONPATH=/app/src \
    UTOPIA_CONFIG_DIR=/app/config

EXPOSE 8000

CMD ["uvicorn", "utopia_indexer.service.api:app", "--host", "0.0.0.0", "--port", "8000"]
