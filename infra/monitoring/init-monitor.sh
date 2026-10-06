#!/bin/sh
# Idempotent: pg_stat_statements + a read-only-statistics role for the exporter.
set -eu
psql -v ON_ERROR_STOP=1 -v pw="$MONITOR_DB_PASSWORD" <<'SQL'
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
SELECT 'CREATE ROLE agentforge_monitor LOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentforge_monitor') \gexec
ALTER ROLE agentforge_monitor WITH LOGIN PASSWORD :'pw' CONNECTION LIMIT 3;
GRANT pg_monitor TO agentforge_monitor;
SQL
echo "monitoring role ready"
