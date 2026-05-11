#!/bin/sh
# Postgres dump → /backups, retained for BACKUP_RETAIN_DAYS days.
# Run as a sidecar cron container. See PRODUCTION_AUDIT CRIT-DEPLOY-5.

set -eu

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="/backups/agentforge-${TIMESTAMP}.sql.gz"
RETAIN_DAYS="${BACKUP_RETAIN_DAYS:-7}"

echo "[$(date -u)] starting backup → ${DEST}"

PGPASSWORD="${POSTGRES_PASSWORD}" pg_dump \
	-h "${POSTGRES_HOST:-postgres}" \
	-U "${POSTGRES_USER}" \
	-d "${POSTGRES_DB}" \
	--format=plain \
	--no-owner \
	--no-privileges \
	| gzip -9 > "${DEST}.tmp"

mv "${DEST}.tmp" "${DEST}"
echo "[$(date -u)] backup complete: $(ls -lh ${DEST} | awk '{print $5}')"

# Optional: upload to S3 if AWS_BACKUP_BUCKET is set
if [ -n "${AWS_BACKUP_BUCKET:-}" ]; then
	echo "[$(date -u)] uploading to s3://${AWS_BACKUP_BUCKET}/"
	aws s3 cp "${DEST}" "s3://${AWS_BACKUP_BUCKET}/$(basename ${DEST})" \
		--storage-class STANDARD_IA \
		|| echo "[$(date -u)] s3 upload failed (continuing)"
fi

# Prune local backups older than retention
echo "[$(date -u)] pruning backups older than ${RETAIN_DAYS} days"
find /backups -name "agentforge-*.sql.gz" -mtime "+${RETAIN_DAYS}" -delete

echo "[$(date -u)] done"
