#!/usr/bin/env bash
set -euo pipefail

# Create or update least-privilege MongoDB user for the backend app.
# Uses MONGO_INITDB_ROOT_*, MONGODB_DB, MONGODB_APP_USER/PASSWORD from .env.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DEPLOY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-${DEPLOY_DIR}/docker-compose.yml}"

if [ -f "${DEPLOY_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${DEPLOY_DIR}/.env"
  set +a
fi

: "${MONGODB_APP_PASSWORD:?MONGODB_APP_PASSWORD is required}"

MONGODB_APP_USER="${MONGODB_APP_USER:-geopactum_app}"
TARGET_DB="${MONGODB_DB:-strategy_game}"

docker compose -f "${COMPOSE_FILE}" exec -T \
  -e APP_USER="${MONGODB_APP_USER}" \
  -e APP_PASS="${MONGODB_APP_PASSWORD}" \
  -e TARGET_DB="${TARGET_DB}" \
  mongodb sh -c 'mongosh --quiet --norc <<EOF
const adminDb = db.getSiblingDB("admin");
if (!adminDb.auth(process.env.MONGO_INITDB_ROOT_USERNAME, process.env.MONGO_INITDB_ROOT_PASSWORD)) {
  throw new Error("Root MongoDB authentication failed");
}
const appDb = db.getSiblingDB(process.env.TARGET_DB);

if (appDb.getUser(process.env.APP_USER)) {
  appDb.updateUser(process.env.APP_USER, { pwd: process.env.APP_PASS, roles: [{ role: "readWrite", db: process.env.TARGET_DB }] });
} else {
  appDb.createUser({ user: process.env.APP_USER, pwd: process.env.APP_PASS, roles: [{ role: "readWrite", db: process.env.TARGET_DB }] });
}
EOF'

echo "MongoDB least-privilege user '${MONGODB_APP_USER}' ensured."

