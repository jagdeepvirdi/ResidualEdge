# Multi-stage build — Debian-slim, Python 3.11
# Stage 1: builder  — install all deps (including compile-heavy numpy/scipy)
# Stage 2: runtime  — copy only installed packages + source; no build tools

# ── Stage 1: builder ──────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

# Install OS build deps needed to compile Python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Copy requirements first so Docker layer cache is preserved when only source changes
COPY backend/requirements.txt .

# Install wheels into an isolated prefix — makes copying to runtime stage clean
RUN pip install --upgrade pip && \
    pip install --prefix=/install --no-cache-dir -r requirements.txt


# ── Stage 2: runtime ──────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

# Runtime OS deps only (libpq for psycopg2)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /install /usr/local

WORKDIR /app

# Copy backend source
COPY backend/ ./

# Copy seed data (equity universe, strategy configs)
COPY data/ ../data/

# Create directories expected at runtime
RUN mkdir -p data/logs data/cache data/signals data/strategy_c

# Non-root user for security
RUN useradd -m -u 1001 appuser && chown -R appuser /app
USER appuser

EXPOSE 8765

# Health-check: hit the /health endpoint every 30s
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8765/health')"

CMD ["uvicorn", "sse_server:app", "--host", "0.0.0.0", "--port", "8765", "--workers", "1"]
