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

# Optional: upload to S3-compatible storage if AWS_BACKUP_BUCKET is set.
# Set AWS_S3_ENDPOINT_URL to point at Cloudflare R2, Backblaze B2, MinIO, etc.
# (omit to use AWS S3 directly). STANDARD_IA storage class is AWS-only —
# we drop it when an alternate endpoint is configured.
if [ -n "${AWS_BACKUP_BUCKET:-}" ]; then
	echo "[$(date -u)] uploading to s3://${AWS_BACKUP_BUCKET}/"
	if [ -n "${AWS_S3_ENDPOINT_URL:-}" ]; then
		aws s3 cp "${DEST}" "s3://${AWS_BACKUP_BUCKET}/$(basename ${DEST})" \
			--endpoint-url "${AWS_S3_ENDPOINT_URL}" \
			|| echo "[$(date -u)] s3 upload failed (continuing)"
	else
		aws s3 cp "${DEST}" "s3://${AWS_BACKUP_BUCKET}/$(basename ${DEST})" \
			--storage-class STANDARD_IA \
			|| echo "[$(date -u)] s3 upload failed (continuing)"
	fi
fi

# Prune local backups older than retention
echo "[$(date -u)] pruning backups older than ${RETAIN_DAYS} days"
find /backups -name "agentforge-*.sql.gz" -mtime "+${RETAIN_DAYS}" -delete

echo "[$(date -u)] done"
