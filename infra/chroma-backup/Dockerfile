FROM alpine:3.20

# Cron sidecar that snapshots the chroma volume daily.

RUN apk add --no-cache aws-cli dcron tar gzip

COPY backup.sh /usr/local/bin/backup.sh
RUN chmod +x /usr/local/bin/backup.sh

# Daily at 03:10 UTC — after postgres-backup (02:30) so they don't compete
# for disk I/O on the same node.
RUN echo "10 3 * * * /usr/local/bin/backup.sh >> /var/log/backup.log 2>&1" > /etc/crontabs/root

CMD ["sh", "-c", "touch /var/log/backup.log && crond -f -d 8 & tail -f /var/log/backup.log"]
