#!/bin/sh
# ChromaDB volume snapshot → /backups, retained for BACKUP_RETAIN_DAYS days.
#
# Chroma 0.6.3 stores data on disk as SQLite + parquet under /chroma/chroma.
# We tar the directory live: it's not transactionally consistent, but the
# scheduled 03:10 UTC window aligns with low write activity. A corrupted
# tarball at recovery time is detectable (tar tzf fails) and the previous
# day's snapshot is always available within the retention window.
#
# For stronger guarantees, switch Chroma to a managed backend (Hosted Chroma
# / Pinecone) or implement a `chroma export` cron once 0.7+ ships that API.

set -eu

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="/backups/chroma-${TIMESTAMP}.tar.gz"
RETAIN_DAYS="${BACKUP_RETAIN_DAYS:-7}"
SRC="${CHROMA_DATA_DIR:-/chroma/chroma}"

echo "[$(date -u)] starting backup → ${DEST}"

if [ ! -d "${SRC}" ]; then
	echo "[$(date -u)] WARN: source directory ${SRC} not found, skipping"
	exit 0
fi

tar -czf "${DEST}.tmp" -C "$(dirname "${SRC}")" "$(basename "${SRC}")"

# Sanity-check the archive before committing the name
if tar -tzf "${DEST}.tmp" > /dev/null; then
	mv "${DEST}.tmp" "${DEST}"
	echo "[$(date -u)] backup complete: $(ls -lh "${DEST}" | awk '{print $5}')"
else
	echo "[$(date -u)] ERR: archive failed validation, discarding"
	rm -f "${DEST}.tmp"
	exit 1
fi

# Optional offsite copy. Set AWS_S3_ENDPOINT_URL to push to Cloudflare R2 /
# Backblaze B2 / MinIO instead of AWS S3. STANDARD_IA is AWS-only and dropped
# when an alternate endpoint is configured.
if [ -n "${AWS_BACKUP_BUCKET:-}" ]; then
	echo "[$(date -u)] uploading to s3://${AWS_BACKUP_BUCKET}/"
	if [ -n "${AWS_S3_ENDPOINT_URL:-}" ]; then
		aws s3 cp "${DEST}" "s3://${AWS_BACKUP_BUCKET}/$(basename "${DEST}")" \
			--endpoint-url "${AWS_S3_ENDPOINT_URL}" \
			|| echo "[$(date -u)] s3 upload failed (continuing)"
	else
		aws s3 cp "${DEST}" "s3://${AWS_BACKUP_BUCKET}/$(basename "${DEST}")" \
			--storage-class STANDARD_IA \
			|| echo "[$(date -u)] s3 upload failed (continuing)"
	fi
fi

echo "[$(date -u)] pruning local backups older than ${RETAIN_DAYS} days"
find /backups -name "chroma-*.tar.gz" -mtime "+${RETAIN_DAYS}" -delete

echo "[$(date -u)] done"
