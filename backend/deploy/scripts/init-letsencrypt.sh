#!/usr/bin/env bash
set -euo pipefail

# Bootstrap initial Let's Encrypt TLS certificate for Geopactum using webroot ACME challenge.
# Usage: DOMAIN=example.com CERTBOT_EMAIL=admin@example.com ./init-letsencrypt.sh

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DEPLOY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-${DEPLOY_DIR}/docker-compose.yml}"
SSL_DIR="${DEPLOY_DIR}/nginx/ssl"

if [ -f "${DEPLOY_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${DEPLOY_DIR}/.env"
  set +a
fi

DOMAIN="${DOMAIN:-}"
CERTBOT_EMAIL="${CERTBOT_EMAIL:-}"

if [ -z "${DOMAIN}" ] || [ "${DOMAIN}" = "localhost" ] || [ "${DOMAIN}" = "your-domain.example.com" ]; then
  echo "ERROR: Set a real DOMAIN in environment or .env before issuing a Let's Encrypt certificate." >&2
  exit 1
fi

if [ -z "${CERTBOT_EMAIL}" ]; then
  echo "ERROR: Set CERTBOT_EMAIL for Let's Encrypt registration." >&2
  exit 1
fi

mkdir -p "${SSL_DIR}" "${DEPLOY_DIR}/certbot/www" "${DEPLOY_DIR}/certbot/conf"

# Ensure Nginx has a temporary self-signed cert before starting the TLS profile;
# the `certbot` service in docker-compose.yml handles ACME issuance, renewal, and SSL copy.
if [ ! -s "${SSL_DIR}/fullchain.pem" ] || [ ! -s "${SSL_DIR}/privkey.pem" ]; then
  "${SCRIPT_DIR}/generate-local-cert.sh" "${DOMAIN}"
fi

docker compose -f "${COMPOSE_FILE}" --profile tls up -d nginx certbot
echo "Started nginx and certbot (TLS profile) for ${DOMAIN}"

