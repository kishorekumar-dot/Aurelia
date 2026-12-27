# Production Dockerfile for AURELIA Backend (Google Cloud Run)
# Multi-stage/lean build using python:3.11-slim

FROM python:3.11-slim

# Set environment variables for Python in container
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PORT=8080 \
    ENVIRONMENT=production

# Install minimal OS dependencies for health probes
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first for caching efficiency
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application source code
COPY app /app/app

# Create non-root user and persistent scratch directories
RUN useradd -m -u 1000 appuser && \
    mkdir -p /tmp/aurelia_proc /var/data/aurelia/storage /app/storage && \
    chown -R appuser:appuser /app /tmp/aurelia_proc /var/data/aurelia/storage

USER appuser

EXPOSE 8080

# Run migrations deterministically before starting the ASGI server
CMD exec sh -c "python -m app.database.migration_runner && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"
