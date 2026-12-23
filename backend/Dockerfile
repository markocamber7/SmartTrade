# syntax=docker/dockerfile:1
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml ./
# Optional build secret "extra_ca": a CA bundle for networks behind a TLS-intercepting proxy (not stored in the image).
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    mkdir -p app engine lab && pip install --no-cache-dir -e .
# Optional ML extras for the TimesFM volatility forecast (round 37). Off by default: torch CPU + timesfm add ~1 GB.
ARG WITH_ML=0
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    if [ "$WITH_ML" = "1" ]; then \
      pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch \
      && pip install --no-cache-dir "timesfm[torch]==3.0.2"; \
    fi
COPY . .
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    pip install --no-cache-dir --no-deps -e . && useradd -m appuser \
    && mkdir -p /app/lab/output/backups /tmp/smarttrade-cache \
    && chown -R appuser /app/lab/output/backups /tmp/smarttrade-cache
USER appuser
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
