# pg_dump must be >= the server major version (Postgres 18).
FROM postgres:18-alpine

# Tiny sidecar that runs pg_dump on a cron schedule.
# See PRODUCTION_AUDIT CRIT-DEPLOY-5.

# Optional: aws-cli for off-host backup upload
RUN apk add --no-cache aws-cli dcron

COPY backup.sh /usr/local/bin/backup.sh
RUN chmod +x /usr/local/bin/backup.sh

# Cron: daily at 02:30 UTC. Override via BACKUP_CRON env if needed.
RUN echo "30 2 * * * /usr/local/bin/backup.sh >> /var/log/backup.log 2>&1" > /etc/crontabs/root

# Run cron in foreground; log file is also tail'd so logs reach docker logs
CMD ["sh", "-c", "touch /var/log/backup.log && crond -f -d 8 & tail -f /var/log/backup.log"]
