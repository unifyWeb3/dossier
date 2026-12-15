#!/usr/bin/env bash
# Start a HydraDB 0.5.0 node on 127.0.0.1 (bolt 7687, http 8443, admin 9090) with a fresh or existing store dir.
# Uses a throwaway root container for chown (no sudo). Token is generated once and never printed.
set -euo pipefail
cd "$(dirname "$0")/.."
IMG=ghcr.io/hydra-db/hydradb:0.5.0
STORE="${HYDRADB_STORE:-.hydradb/store-1}"
mkdir -p "$STORE"
if [ ! -f .hydradb/auth-token ]; then
  mkdir -p .hydradb && head -c 24 /dev/urandom | base64 | tr -d '\n' > .hydradb/auth-token
  chmod 600 .hydradb/auth-token
  docker run --rm --user 0 --entrypoint chown -v "$PWD/.hydradb:/h" $IMG 10001:10001 /h/auth-token
fi
docker run --rm --user 0 --entrypoint chown -v "$PWD/$STORE:/d" $IMG 10001:10001 /d
# readable copy for the Python client (gitignored); same secret
docker run --rm --user 0 --entrypoint cat -v "$PWD/.hydradb/auth-token:/t:ro" $IMG /t > .hydradb/auth-token.local
chmod 600 .hydradb/auth-token.local
docker rm -f hydradb >/dev/null 2>&1 || true
docker run -d --name hydradb --restart no \
  -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
  -v "$PWD/$STORE:/data" -v "$PWD/.hydradb/auth-token:/run/secrets/auth-token:ro" \
  -e GRAPH_NAMESPACE=default -e GRAPH_ID=default -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data \
  -e GRAPH_NODE_ID=node-0 -e GRAPH_ALLOW_PLAINTEXT=true -e RUST_LOG=info -e GRAPH_USAGE_REPORT_ENABLED=false $IMG >/dev/null
sleep 5; docker ps --filter name=hydradb --format 'hydradb: {{.Status}}'
