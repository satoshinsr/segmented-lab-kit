#!/usr/bin/env bash
# Generate a throwaway CA and the broker and client certificates for the TLS profile.
# Usage: scripts/gen_certs.sh [--force] [output-dir]     (default output: certs/)
set -euo pipefail

DAYS=30
BROKER_DNS=mqtt-broker
BROKER_IP=10.10.10.10

usage() { echo "usage: $0 [--force] [output-dir]"; }

force=0
out_dir=""
for arg in "$@"; do
  case "$arg" in
    --force) force=1 ;;
    -h|--help) usage; exit 0 ;;
    -*) usage >&2; exit 2 ;;
    *) [ -z "$out_dir" ] || { usage >&2; exit 2; }; out_dir="$arg" ;;
  esac
done
repo_dir="$(cd "$(dirname "$0")/.." && pwd)"
out_dir="${out_dir:-$repo_dir/certs}"

command -v openssl >/dev/null 2>&1 || { echo "error: openssl not found" >&2; exit 1; }

# Stops Git Bash on Windows from rewriting "/CN=..." as a file path.
export MSYS_NO_PATHCONV=1

umask 077
mkdir -p "$out_dir"
cd "$out_dir"

# Starting the TLS profile before this script makes Docker create an empty
# directory in place of each missing file. Stop before writing anything.
blocked=()
for file in {ca,broker,sensor-sim,collector}.{crt,key}; do
  [ ! -d "$file" ] || blocked+=("$file")
done
if [ "${#blocked[@]}" -gt 0 ]; then
  here="${PWD#"$repo_dir"/}"
  as_root=""
  [ -w . ] || as_root="sudo "
  force_flag=" --force"
  if [ -z "$(find . -mindepth 1 ! -type d)" ]; then
    # No real files here, so the output directory can go as well.
    force_flag=""
    blocked+=("")
  fi
  {
    echo "error: found directories where certificate files should be in $PWD"
    echo "Docker creates these when the TLS profile starts before the certificates exist."
    echo "To recover, run:"
    echo
    printf '  cd %q\n' "$repo_dir"
    echo "  docker compose --profile routed down"
    printf '  %srmdir' "$as_root"
    printf ' %q' "${blocked[@]/#/$here/}"
    printf '\n  bash scripts/gen_certs.sh%s %q\n' "$force_flag" "$here"
  } >&2
  exit 1
fi

if [ -e ca.key ] && [ "$force" -ne 1 ]; then
  echo "error: $out_dir already has a CA. Use --force to replace it." >&2
  exit 1
fi

run_openssl() {
  local output
  if ! output="$(openssl "$@" 2>&1)"; then
    printf 'error: openssl %s failed:\n%s\n' "$1" "$output" >&2
    exit 1
  fi
}

cleanup() { rm -f -- *.csr *.ext ca.srl; }
trap cleanup EXIT

cat > ca.ext <<EOF
[req]
distinguished_name = dn
x509_extensions = v3_ca
prompt = no
[dn]
CN = segmented-lab-kit throwaway CA
[v3_ca]
basicConstraints = critical, CA:TRUE, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
EOF
run_openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days "$DAYS" \
  -config ca.ext -keyout ca.key -out ca.crt

# issue <name> <extendedKeyUsage> [subjectAltName]
issue() {
  local name="$1" usage="$2" san="${3:-}"
  run_openssl req -newkey rsa:2048 -nodes -sha256 -subj "/CN=$name" \
    -keyout "$name.key" -out "$name.csr"
  {
    echo "basicConstraints = critical, CA:FALSE"
    echo "keyUsage = critical, digitalSignature, keyEncipherment"
    echo "extendedKeyUsage = $usage"
    echo "subjectKeyIdentifier = hash"
    echo "authorityKeyIdentifier = keyid"
    [ -z "$san" ] || echo "subjectAltName = $san"
  } > "$name.ext"
  run_openssl x509 -req -in "$name.csr" -CA ca.crt -CAkey ca.key -CAcreateserial \
    -sha256 -days "$DAYS" -extfile "$name.ext" -out "$name.crt"
  run_openssl verify -CAfile ca.crt "$name.crt"
}

issue broker serverAuth "DNS:$BROKER_DNS,DNS:localhost,IP:$BROKER_IP,IP:127.0.0.1"
issue sensor-sim clientAuth
issue collector clientAuth

# Containers run as other users, so the files they mount must be world-readable.
# This directory is mode 0700, which keeps other host users out. ca.key stays 0600.
chmod 0700 .
chmod 0644 ./*.crt broker.key sensor-sim.key collector.key

echo "wrote CA, broker, sensor-sim and collector certificates to $out_dir (valid $DAYS days)"
