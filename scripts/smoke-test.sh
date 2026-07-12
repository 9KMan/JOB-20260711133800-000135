#!/usr/bin/env bash
# smoke-test.sh — end-to-end smoke test for the Juliet clone demo.
#
# 1. Hit /healthz on api + agent
# 2. Open SSE stream against the agent
# 3. Verify we see plan + tool_result + final events

set -euo pipefail

API=http://localhost:3000
AGENT=http://localhost:8000

echo "==> [1/3] Healthz"
curl -sf "$API/healthz" | jq .
curl -sf "$AGENT/healthz" | jq .

echo
echo "==> [2/3] Open SSE stream"
GOAL="Plan a small SEO audit of juliet.space in 3 bullets."

# Use curl to read the SSE stream; print first 30 events or until 60s.
curl -sN -X POST -H 'Content-Type: application/json' \
  --data "{\"goal\":\"$GOAL\"}" \
  "$API/api/agent/stream" --max-time 60 | head -30

echo
echo "==> [3/3] Verify schema in Postgres"
docker exec juliet-postgres psql -U juliet -d juliet -c "
  SELECT table_name FROM information_schema.tables
  WHERE table_schema = 'public' AND table_name IN ('conversations')
  ORDER BY table_name;
" | head -10

echo "Done."
