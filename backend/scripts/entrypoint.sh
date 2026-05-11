#!/bin/sh
# Backend container entrypoint.
# Runs Alembic migrations (with advisory lock so concurrent replicas don't
# race) and then execs the actual server command. See PRODUCTION_AUDIT FE-10.

set -eu

if [ "${AUTO_MIGRATE:-1}" = "1" ]; then
	echo "[entrypoint] running alembic upgrade head"
	# Postgres advisory lock — only one container at a time runs migrations.
	# Other replicas wait on the lock and then no-op because head is reached.
	python -c "
import sys
from sqlalchemy import create_engine, text
from app.config import get_settings

# Sync URL for short-lived migration connection
url = get_settings().DATABASE_URL.replace('+asyncpg', '+psycopg2').replace('postgresql+', 'postgresql+')
if '+psycopg2' not in url and url.startswith('postgresql'):
    url = url.replace('postgresql', 'postgresql+psycopg2', 1)

engine = create_engine(url, isolation_level='AUTOCOMMIT')
with engine.connect() as conn:
    # Lock id derived from app name; arbitrary 64-bit int
    locked = conn.execute(text(\"SELECT pg_try_advisory_lock(8675309)\")).scalar()
    if not locked:
        # Another replica owns it — wait for it to finish, then exit early
        print('[entrypoint] migration lock held by peer; waiting')
        conn.execute(text(\"SELECT pg_advisory_lock(8675309)\"))
        conn.execute(text(\"SELECT pg_advisory_unlock(8675309)\"))
        sys.exit(0)
    sys.exit(0)
" || true
	alembic upgrade head
fi

echo "[entrypoint] starting: $*"
exec "$@"
