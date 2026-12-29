FROM python:3.12-slim

WORKDIR /app

# Zero required third-party dependencies (standard library only).
# requirements-dlt.txt is optional for real DLT/PostgreSQL loading.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py ./
COPY services ./services
COPY docs ./docs
COPY scripts ./scripts
COPY config ./config

RUN mkdir -p data/checkpoints \
    && adduser --disabled-password --gecos "" appuser \
    && chown -R appuser:appuser /app
USER appuser

ENV PORT=5200
EXPOSE 5200

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD python scripts/health_check.py http://localhost:5200 || exit 1

CMD ["python", "app.py"]
