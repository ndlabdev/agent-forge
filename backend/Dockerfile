FROM python:3.12-slim AS base

# Non-root user (security rule)
RUN groupadd -r appuser && useradd -r -g appuser -s /usr/sbin/nologin appuser

WORKDIR /app

# Install dependencies as root, then switch user
COPY requirements.txt .
RUN pip3 install --no-cache-dir --upgrade pip && \
    pip3 install --no-cache-dir -r requirements.txt && \
    rm -rf /root/.cache

# Copy source code
COPY . .

# Remove write permission on app files
RUN chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
