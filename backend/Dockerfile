FROM python:3.12-slim AS base

# Logs reach `docker logs` as they are written (stdout is block-buffered
# without a TTY: a process's output used to appear only when it exited).
ENV PYTHONUNBUFFERED=1

# Non-root user (security rule)
RUN groupadd -r appuser && useradd -r -g appuser -s /usr/sbin/nologin appuser

WORKDIR /app

# Unicode font for PDF export of reports (Vietnamese needs full Latin Extended).
# Tesseract (English + Vietnamese) reads scanned knowledge base PDFs when
# KB_OCR_ENABLED is on (app/core/kb_ocr.py).
RUN apt-get update && \
    apt-get install -y --no-install-recommends fonts-dejavu-core \
        tesseract-ocr tesseract-ocr-eng tesseract-ocr-vie && \
    rm -rf /var/lib/apt/lists/*

# Install dependencies as root, then switch user
COPY requirements.txt .
RUN pip3 install --no-cache-dir --upgrade pip && \
    pip3 install --no-cache-dir -r requirements.txt && \
    rm -rf /root/.cache

# Copy source code
COPY . .

# Make entrypoint executable + remove write permission on app files
RUN chmod +x /app/scripts/entrypoint.sh && \
    chown -R appuser:appuser /app

# Create upload directory with correct ownership
RUN mkdir -p /data/uploads && chown appuser:appuser /data/uploads

# Switch to non-root user
USER appuser

EXPOSE 8000

# Entrypoint runs Alembic migrations (with advisory lock for safe concurrent
# replicas) then execs the given command. See PRODUCTION_AUDIT FE-10.
# Set AUTO_MIGRATE=0 to skip (e.g. for worker containers).
ENTRYPOINT ["/app/scripts/entrypoint.sh"]

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
