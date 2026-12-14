#!/usr/bin/env bash
set -euo pipefail

# Generate a self-signed TLS certificate for local 1:1 Nginx HTTPS testing.
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SSL_DIR="${SCRIPT_DIR}/../nginx/ssl"
DOMAIN="${1:-localhost}"

mkdir -p "${SSL_DIR}"

openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
  -keyout "${SSL_DIR}/privkey.pem" \
  -out "${SSL_DIR}/fullchain.pem" \
  -subj "/CN=${DOMAIN}" \
  -addext "subjectAltName=DNS:${DOMAIN},DNS:localhost,IP:127.0.0.1"

echo "Generated local TLS cert in ${SSL_DIR} for ${DOMAIN}"

