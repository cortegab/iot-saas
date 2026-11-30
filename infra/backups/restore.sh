#!/usr/bin/env bash
#
# restore.sh — restore a pg_dump custom-format backup (produced by backup.sh)
# into the running production TimescaleDB container.
#
# THIS IS DESTRUCTIVE: it drops and recreates every object in the target
# database before restoring. Never run it against a database you don't intend
# to fully replace. Confirmation is required (type the database name back).
#
# Usage:
#   bash infra/backups/restore.sh /var/backups/iot-saas/iot-20260101T000000Z.dump
#
# See infra/backups/RESTORE_RUNBOOK.md for the full drill, including how to
# rehearse this against a scratch database before you ever need it for real.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="$ROOT_DIR/infra/.env.prod"
COMPOSE="docker compose -f $ROOT_DIR/infra/docker-compose.prod.yml --env-file $ENV_FILE"

DUMP_FILE="${1:?Usage: restore.sh <path-to-dump-file>}"
[ -f "$DUMP_FILE" ] || { echo "No such file: $DUMP_FILE" >&2; exit 1; }
[ -f "$ENV_FILE" ] || { echo "Missing $ENV_FILE" >&2; exit 1; }
set -a; source "$ENV_FILE"; set +a

echo "About to restore ${DUMP_FILE} into database '${POSTGRES_DB}', REPLACING its"
echo "current contents. This cannot be undone."
read -r -p "Type the database name (${POSTGRES_DB}) to confirm: " confirm
[ "$confirm" = "$POSTGRES_DB" ] || { echo "Aborted."; exit 1; }

echo "==> Terminating other connections to ${POSTGRES_DB}"
$COMPOSE exec -T timescaledb psql -U "$POSTGRES_USER" -d postgres -c \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${POSTGRES_DB}' AND pid <> pg_backend_pid();"

# TimescaleDB's documented procedure: restore into an EMPTY database that
# already has the extension, in pre-restore mode (background jobs paused), with
# no --clean. --clean drops the timescaledb extension the dump depends on, and
# the restore then comes out without hypertables or rollups (found in the
# 2026-11-29 restore drill: 22 tables, no telemetry).
echo "==> Recreating ${POSTGRES_DB} empty, with TimescaleDB"
$COMPOSE exec -T timescaledb psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS \"${POSTGRES_DB}\" WITH (FORCE);" \
  -c "CREATE DATABASE \"${POSTGRES_DB}\";"
$COMPOSE exec -T timescaledb psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 \
  -c "CREATE EXTENSION IF NOT EXISTS timescaledb;" \
  -c "SELECT timescaledb_pre_restore();"

echo "==> Restoring ${DUMP_FILE}"
# Not fatal on its own: pg_restore reports harmless notices (e.g. the
# extension already existing) as errors. The counts below are the check.
$COMPOSE exec -T timescaledb pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  --no-owner < "$DUMP_FILE" || echo "pg_restore reported errors; check the counts below."

echo "==> timescaledb_post_restore()"
$COMPOSE exec -T timescaledb psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -c \
  "SELECT timescaledb_post_restore();"

# A new database loses database-level grants (they aren't in the dump); the
# app connects as iot_app (CLAUDE.md §8). Table grants come back with the dump.
echo "==> Granting iot_app access again"
$COMPOSE exec -T timescaledb psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 \
  -c "GRANT CONNECT ON DATABASE \"${POSTGRES_DB}\" TO iot_app;" \
  -c "GRANT USAGE ON SCHEMA public TO iot_app;"

echo "==> What came back"
$COMPOSE exec -T timescaledb psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
  "SELECT (SELECT count(*) FROM tenants) AS tenants, (SELECT count(*) FROM devices) AS devices, (SELECT count(*) FROM rules) AS rules, (SELECT count(*) FROM telemetry) AS telemetry, (SELECT max(time) FROM telemetry) AS latest_reading, (SELECT version_num FROM alembic_version) AS schema;"

echo "==> Done. Verify with: docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod exec timescaledb psql -U ${POSTGRES_USER} -d ${POSTGRES_DB} -c '\\dt'"
