#!/usr/bin/env bash
# bootstrap.sh — bring up the full Juliet clone stack from a clean host.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

echo "==> [1/5] Pre-flight: docker, curl, jq"
for cmd in docker curl jq; do
  if ! command -v "$cmd" >/dev/null; then
    echo "  missing dependency: $cmd" >&2
    exit 1
  fi
done

echo "==> [2/5] Build and start stack"
docker compose up -d --build

echo "==> [3/5] Wait for Postgres"
for i in $(seq 1 30); do
  if docker exec juliet-postgres pg_isready -U juliet >/dev/null 2>&1; then
    echo "  postgres: ready"
    break
  fi
  echo "  waiting for postgres... ($i/30)"
  sleep 2
done

echo "==> [4/5] Wait for Redis"
for i in $(seq 1 30); do
  if docker exec juliet-redis redis-cli ping >/dev/null 2>&1; then
    echo "  redis: ready"
    break
  fi
  echo "  waiting for redis... ($i/30)"
  sleep 1
done

echo "==> [5/5] Wait for API + agent"
for i in $(seq 1 30); do
  api_ok=$(curl -sf -m 2 http://localhost:3000/healthz >/dev/null && echo yes || echo no)
  agent_ok=$(curl -sf -m 2 http://localhost:8000/healthz >/dev/null && echo yes || echo no)
  if [ "$api_ok" = "yes" ] && [ "$agent_ok" = "yes" ]; then
    break
  fi
  echo "  waiting... api=$api_ok agent=$agent_ok ($i/30)"
  sleep 2
done

echo
echo "==> Done."
echo "  Open the demo UI:   http://localhost:8080"
echo "  Read the trace at:  http://localhost:3000/healthz / http://localhost:8000/healthz"
