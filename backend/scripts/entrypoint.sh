#!/bin/sh
# Backend container entrypoint.
# Runs Alembic migrations and execs the actual server command.
# See PRODUCTION_AUDIT FE-10.
#
# Alembic itself takes a row-level lock on `alembic_version` during upgrade,
# so concurrent replicas serialize naturally — the second container blocks
# briefly, then sees the head version is already current and exits the
# upgrade with no further work.

set -eu

if [ "${AUTO_MIGRATE:-1}" = "1" ]; then
	echo "[entrypoint] running alembic upgrade head"
	alembic upgrade head
fi

# The official Gallery listings follow their files (app/gallery/official). A
# bad file is reported and the server still starts, with the listings as they were.
if [ "${GALLERY_SYNC:-1}" = "1" ]; then
	echo "[entrypoint] syncing the Gallery"
	python -m scripts.sync_gallery || echo "[entrypoint] WARNING: Gallery sync failed — listings unchanged"
fi

# Multi-worker metrics (prometheus_client multiprocess mode): start from an
# empty directory so samples of processes from a previous start don't linger.
if [ -n "${PROMETHEUS_MULTIPROC_DIR:-}" ]; then
	rm -rf "$PROMETHEUS_MULTIPROC_DIR" && mkdir -p "$PROMETHEUS_MULTIPROC_DIR"
fi

echo "[entrypoint] starting: $*"
exec "$@"
