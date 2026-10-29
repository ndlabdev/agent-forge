# Code sandbox for the code_execute tool (server.py). No app code, config or
# secrets in this image. The server runs as root only to give each run its own
# uid; compose drops every capability but the few that needs.
FROM python:3.12-slim
RUN apt-get update && \
    apt-get install -y --no-install-recommends nodejs procps && \
    rm -rf /var/lib/apt/lists/*
COPY server.py /srv/server.py
EXPOSE 8080
CMD ["python3", "-u", "/srv/server.py"]
