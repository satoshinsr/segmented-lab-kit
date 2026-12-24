#!/usr/bin/env bash
# Create random broker passwords for the TLS profile.
# Writes .env (for the clients), broker/passwords (hashed, for the broker) and,
# if it is missing, broker/acl.conf. Git ignores all three.
set -euo pipefail

IMAGE=eclipse-mosquitto:2.1.4-alpine
cd "$(dirname "$0")/.."

case "${1:-}" in
  ""|--force) ;;
  *) echo "usage: $0 [--force]" >&2; exit 2 ;;
esac
for tool in docker openssl; do
  command -v "$tool" >/dev/null 2>&1 || { echo "error: $tool not found" >&2; exit 1; }
done
if [ -e .env ] && [ "${1:-}" != "--force" ]; then
  echo "error: .env already exists. Use --force to replace it." >&2
  exit 1
fi

umask 077
SENSOR_PASSWORD="$(openssl rand -hex 16)"
COLLECTOR_PASSWORD="$(openssl rand -hex 16)"
export SENSOR_PASSWORD COLLECTOR_PASSWORD

# Hash inside the broker image, so nothing extra is needed on the host.
hashes="$(docker run --rm -e SENSOR_PASSWORD -e COLLECTOR_PASSWORD --entrypoint sh "$IMAGE" -c '
  cd "$(mktemp -d)" &&
  mosquitto_passwd -b -c p sensor-sim "$SENSOR_PASSWORD" >&2 &&
  mosquitto_passwd -b p collector "$COLLECTOR_PASSWORD" >&2 &&
  cat p')"
if [ "$(printf '%s\n' "$hashes" | grep -cE '^(sensor-sim|collector):\$')" -ne 2 ]; then
  echo "error: mosquitto_passwd did not return two password hashes" >&2
  exit 1
fi

printf '%s\n' "$hashes" > broker/passwords
printf 'SENSOR_PASSWORD=%s\nCOLLECTOR_PASSWORD=%s\n' "$SENSOR_PASSWORD" "$COLLECTOR_PASSWORD" > .env
[ -e broker/acl.conf ] || cp broker/acl.conf.example broker/acl.conf

# The broker drops to its own user, so it must be able to read these two.
chmod 0644 broker/passwords broker/acl.conf

echo "wrote .env, broker/passwords and broker/acl.conf"
