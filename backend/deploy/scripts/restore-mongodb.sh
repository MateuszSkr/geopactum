#!/usr/bin/env bash
set -euo pipefail

# Restore MongoDB database from a local .archive.gz backup created by the mongodb-backup service.
# Usage: ./restore-mongodb.sh /path/to/geopactum_YYYYMMDDTHHMMSSZ.archive.gz [--yes]

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DEPLOY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-${DEPLOY_DIR}/docker-compose.yml}"

if [ -f "${DEPLOY_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${DEPLOY_DIR}/.env"
  set +a
fi

if [ $# -lt 1 ]; then
  echo "Usage: $0 <backup.archive.gz> [--yes]" >&2
  exit 1
fi

BACKUP_FILE="$1"
AUTO_CONFIRM="${2:-}"

if [ ! -s "${BACKUP_FILE}" ]; then
  echo "ERROR: Backup file does not exist or is empty: ${BACKUP_FILE}" >&2
  exit 1
fi

if [ "${AUTO_CONFIRM}" != "--yes" ]; then
  read -r -p "This will overwrite database '${MONGODB_DB:-strategy_game}' from '${BACKUP_FILE}'. Continue? [y/N] " REPLY
  if [[ ! "${REPLY}" =~ ^[Yy]$ ]]; then
    echo "Aborted."
    exit 0
  fi
fi

docker compose -f "${COMPOSE_FILE}" exec -T mongodb sh -c '
  umask 077
  CFG="$(mktemp /tmp/.mongorestore.XXXXXX.yml)"
  trap "rm -f \"$CFG\"" EXIT
  awk "BEGIN{pw=ENVIRON[\"MONGO_INITDB_ROOT_PASSWORD\"]; gsub(/\\047/, \"\\047\\047\", pw); printf \"password: \\047%s\\047\\n\", pw}" > "$CFG"
  mongorestore --config="$CFG" --username "$MONGO_INITDB_ROOT_USERNAME" --authenticationDatabase admin --nsInclude "${MONGO_INITDB_DATABASE:-strategy_game}.*" --drop --archive --gzip
' < "${BACKUP_FILE}"

echo "MongoDB restore completed from: ${BACKUP_FILE}"

