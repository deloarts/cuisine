#!/bin/sh
set -e

# Out-of-process CLI commands, dispatched before migrations run: recovery
# must work even when the schema is mid-upgrade. `maintenance` is the
# sidecar's command (docker-compose.yml, service "maintenance"): it never
# migrates and never touches the app, it just blocks so `docker compose
# exec` has somewhere to run `admin` from. Allowlisted explicitly; an
# arbitrary module name is never dispatched.
case "$1" in
  admin)
    shift
    exec python -m src.bootstrap.cli.admin "$@"
    ;;
  maintenance)
    exec sleep infinity
    ;;
esac

# Ark's duties before the migrations: open the database after a restore,
# ensure the backup role, and take a pre-migration dump when migrations are
# pending. A failure stops the start before anything was migrated; the
# command says why. CUISINE_SKIP_PRE_MIGRATION_DUMP=true skips the dump for
# an operator who has taken a backup by other means. Debug mode (the dev
# stack) may run without Ark.
if [ "${DEBUG:-false}" = "true" ]; then
  prepare_flags="--dev"
else
  prepare_flags=""
fi
# shellcheck disable=SC2086
if ! python -m src.bootstrap.cli.ark prepare $prepare_flags; then
  echo "ERROR: no migration was applied and the backend does not start; see above." >&2
  exit 1
fi

# Concurrent starts are safe: alembic/env.py holds an advisory lock while it
# migrates, so a second container waits and then finds nothing to do. The
# pre-migration dump above is the way back from a migration gone wrong
# (docs/OPERATIONS.md).
alembic upgrade head

# Tells Ark where the files live. A failure is logged and does not stop the
# start: the backend sends the list again every hour.
python -m src.bootstrap.cli.ark sources || true

exec "$@"
