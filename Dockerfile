FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Native runtime library used by numerical dependencies.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install dependencies before copying application code.
COPY requirements-docker.txt .
RUN python -m pip install --no-cache-dir -r requirements-docker.txt

# Run the application as a non-root user.
RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid appuser --create-home appuser

COPY --chown=appuser:appuser app ./app
COPY --chown=appuser:appuser evals ./evals
COPY --chown=appuser:appuser data/documents ./data/documents

# Writable locations for generated data and downloaded model files.
RUN mkdir -p \
        /app/data/processed \
        /app/data/chroma \
        /app/reports \
        /home/appuser/.cache \
    && chown -R appuser:appuser /app /home/appuser/.cache

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]