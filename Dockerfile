# =============================================================================
# Multi-stage Dockerfile for Crypto HFT Bot
#
# Stage 1: Build C++20 order book extension (pybind11)
# Stage 2: Slim Python runtime with compiled .so
#
# Build:  docker build -t crypto-hft .
# Run:    docker run --env-file .env crypto-hft paper
# =============================================================================

# ── Stage 1: C++ Builder ────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        g++ \
        python3-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY pyproject.toml setup.py ./
COPY cpp/ ./cpp/
COPY src/ ./src/

RUN pip install --no-cache-dir 'pybind11>=2.12' 'setuptools>=68.0' \
    && python setup.py build_ext --inplace 2>/dev/null || echo "C++ build skipped (optional)"

# ── Stage 2: Runtime ────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

LABEL maintainer="meril" \
      description="Crypto HFT Bot — market making + cross-exchange arbitrage" \
      version="0.1.0"

RUN apt-get update && apt-get install -y --no-install-recommends \
        tini \
        curl \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash trader

WORKDIR /app

# Install Python dependencies directly (avoids triggering C++ build)
RUN pip install --no-cache-dir \
        'ccxt>=4.0' \
        'aiohttp>=3.9' \
        'pydantic>=2.0' \
        'structlog>=24.0' \
        'aiosqlite>=0.19' \
        'rich>=13.0'

# Copy compiled C++ extension from builder (if built)
COPY --from=builder /build/src/orderbook/ ./src/orderbook/

# Copy application code and config
COPY src/ ./src/
COPY config/ ./config/

# Data volume for trade journal and logs
RUN mkdir -p /app/data/logs && chown -R trader:trader /app/data
VOLUME ["/app/data"]

ENV PYTHONPATH=/app

USER trader

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python3 -c "import src; print('ok')" || exit 1

ENTRYPOINT ["tini", "--"]
CMD ["python", "-m", "src", "paper"]
