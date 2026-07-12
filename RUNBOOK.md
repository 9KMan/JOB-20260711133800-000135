# RUNBOOK — Juliet clone PoC

Operator guide for bringing up, monitoring, and recovering the Juliet mini-clone demo.

---

## Bring-up

```bash
# One-shot
bash scripts/bootstrap.sh

# Manual (one step at a time)
cd /home/deploy/squad/build-worker/JOB-20260711133800-000135
docker compose up -d --build
docker compose ps     # wait for all 5 services Up
```

The script waits for each service to be ready in dependency order:

1. Postgres (must `pg_isready`)
2. Redis (must `redis-cli ping`)
3. Agent + API (must hit `/healthz`)

Total time on a warm cache: **~60s**. Cold cache: **3-5 min** (Python pip install + npm install in the build step).

---

## Monitoring

### Liveness checks

```bash
curl -sf http://localhost:3000/healthz   # NestJS API
curl -sf http://localhost:8000/healthz   # LangGraph agent (FastAPI)
curl -sf http://localhost:8080/         # Demo UI (HTML body)
```

### Resource usage

```bash
docker stats --no-stream juliet-api juliet-agent juliet-postgres juliet-redis juliet-web
```

### Agent throughput

```bash
# Recent agent logs
docker logs --tail 100 juliet-agent

# Latency per run
docker exec juliet-postgres psql -U juliet -d juliet -c "
  SELECT thread_id, turn_count, last_turn_at, last_event_kind
    FROM conversations ORDER BY last_turn_at DESC LIMIT 20;
"
```

---

## Common failure modes

### F1. Agent: `ModuleNotFoundError: No module named 'langgraph'`

**Cause:** `pip install` failed during build. The image builds off a slim base.

**Fix:**
```bash
docker compose build --no-cache agent
```

### F2. Agent: `openai.AuthenticationError` on every request

**Cause:** no `OPENAI_API_KEY` set; the demo falls back to a stub LLM that emits hardcoded plans.

**Fix:** set `OPENAI_API_KEY` in `.env` (cp `.env.example .env` first), then restart.

### F3. NestJS: `ECONNREFUSED 127.0.0.1:8000`

**Cause:** NestJS started before the agent container was ready.

**Fix:** NestJS will retry on its own. If persistent:
```bash
docker compose restart api
```

### F4. Postgres: `FATAL: password authentication failed`

**Cause:** mismatch between `PG_PASSWORD` env var and `POSTGRES_PASSWORD` in compose.

**Fix:** ensure both match. Default is `juliet/juliet`.

### F5. SSE stalls mid-run, never emits `done`

**Cause:** the Python agent hung mid-graph (often because the LLM call timed out).

**Fix:**
```bash
# Find hung process
docker exec juliet-agent bash -c "ps aux | grep python | grep -v grep"

# Kill it; the NestJS bridge will see EOF on the fetch and close the browser stream
docker exec juliet-agent bash -c "kill -9 <pid>"

# Browser will see the SSE close and resume on next click
```

### F6. Demo UI loads but the "Run" button does nothing

**Cause:** `fetch('/api/agent/stream')` failed silently (browser blocked by CORS).

**Fix:** check that `app.enableCors({ origin: true })` is in `apps/api/src/main.ts`. Default is `origin: '*'`, which allows any origin.

### F7. Redis: `ERR wrong number of arguments`

**Cause:** the quota module sent an unexpected command. Check `apps/api/src/quota/quota.service.ts` and ensure the `INCR` and `EXPIRE` keys are well-formed strings.

---

## Recovery procedures

### R1. Restart only the API (most common change)

```bash
docker compose restart api
```

The browser will reconnect on the next click; in-flight streams terminate gracefully.

### R2. Wipe Postgres and start fresh

```bash
docker compose down -v
docker compose up -d --build
```

**Destructive — clears all conversation metadata and LangGraph checkpoints.**

### R3. Wipe just the conversation metadata (keep checkpoints)

```bash
docker exec juliet-postgres psql -U juliet -d juliet -c "TRUNCATE conversations;"
```

### R4. Replay a past conversation by thread_id

The conversation table is metadata; the actual transcript lives in LangGraph's checkpointer. To inspect:

```bash
docker exec juliet-agent python3 -c "
import asyncio, os
from apps.agent.src.agent.graph import build_graph
# ... custom replay script (not provided in the demo)
"
```

For a production system, expose a `GET /api/conversations/:thread_id` endpoint backed by the checkpointer.

### R5. Replace the LLM provider

Edit `apps/agent/src/agent/graph.py` — the `ChatOpenAI` instantiation is the only place. Swap to `ChatAnthropic` or `ChatGoogleGenerativeAI` from `langchain_anthropic` / `langchain_google_genai`. Restart the agent:

```bash
docker compose restart agent
```

---

## Production hardening checklist

If you fork this PoC into a real system, here's the path:

- [ ] Set real `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY`
- [ ] Move the agent to Modal serverless (the runtime contract is identical)
- [ ] Add LangSmith (or Helicone / Langfuse) for traces + eval datasets
- [ ] Add row-level security on Postgres via Supabase
- [ ] Switch the API from `@Sse()` to `@Sse({ pingInterval: 30s })` for browser keepalive
- [ ] Add `Last-Event-Id` header support for SSE reconnect
- [ ] Add a JWT-based auth on the agent endpoints (Supabase auth row)
- [ ] Add Stripe webhook → quota module (replace sliding-hour with credits)
- [ ] Add a circuit breaker between NestJS and the Python agent (Polly / opossum)
- [ ] Run a load test (k6) at 100 concurrent SSE streams and check Postgres + Redis CPU

---

## Operational metrics worth tracking

| Metric | Where to look | Healthy |
|---|---|---|
| Postgres CPU | `docker stats` | < 70% at 50 concurrent runs |
| Redis memory | `docker stats juliet-redis` | < 256 MiB at 30/min quota |
| Agent latency p99 | `docker logs juliet-agent` | < 5s end-to-end |
| SSE reconnect rate | browser console | < 5% of runs |
| LangGraph checkpointer size | `docker exec juliet-postgres du -sh /var/lib/postgresql/data` | < 1 GB / 1000 conversations |

If any of these drifts, drop to **R2** above and re-evaluate.

---

## License

MIT. Demo only — not production-hardened. Documented gaps listed in SPEC §7.
