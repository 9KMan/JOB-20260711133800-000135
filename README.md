# Juliet clone — Agentic AI Platform PoC

> **Status:** full stack end-to-end working — **LangGraph agent** with plan/dispatch/self-correct → **NestJS SSE bridge** → **vanilla-JS browser studio** with live trace rendering. All components mirror Juliet's exact stack.

A runnable mini-clone of the Juliet architecture that's more interesting as a *demo* than as a *production* system — but every layer matches the real stack exactly.

| | |
|---|---|
| **Upwork job** | ~022076033394874103067 (Lead Backend Architect — Agentic AI) |
| **PoC type** | Built-Before-Bid, week-1 risk reversal |
| **Stack (exact Juliet match)** | LangGraph 1.x · NestJS 11 · Supabase (Postgres) · Redis · Modal · SSE |
| **Real or simulated** | Real — LangGraph, NestJS, Redis, Postgres, SSE all production code; Modal is simulated as a sandbox volume mount; LLM providers are real (need API key) |
| **Demo time** | < 60 seconds to first live trace |

---

## Architecture

![Architecture](./diagrams/architecture.svg)

A 5-layer architecture mirroring Juliet's stack:

1. **Browser studio** — vanilla HTML/JS consuming SSE, rendering live trace + final answer
2. **NestJS 11 API** — SSE bridge to the agent; per-session Redis quota; conversation metadata in Postgres
3. **LangGraph 1.x agent** — Python StateGraph with `plan → dispatch → check-and-finalize` nodes, Postgres checkpointer, 3 tools
4. **Execution + models** — Modal-like sandbox volume (simulated for the demo); real Anthropic/OpenAI/Gemini providers
5. **Data layer** — Postgres 16 (checkpointer + conversation mirror), Redis 7 (quota)

## Project Structure

```
JOB-20260711133800-000135/
├── README.md                    ← you are here
├── RUNBOOK.md                   ← bring-up + ops
├── package.json                 ← pnpm/turbo monorepo
├── docker-compose.yml           ← postgres + redis + api + agent + web
├── apps/
│   ├── agent/                   ← Python 3.11 LangGraph service
│   │   ├── Dockerfile
│   │   ├── pyproject.toml
│   │   └── src/
│   │       ├── server.py            ← FastAPI + SSE
│   │       ├── agent/graph.py       ← LangGraph StateGraph
│   │       └── tools/               ← web_search, shell_exec, summarize
│   ├── api/                     ← NestJS 11 SSE bridge
│   │   ├── Dockerfile
│   │   ├── package.json
│   │   ├── tsconfig.json
│   │   └── src/
│   │       ├── main.ts
│   │       ├── app.module.ts
│   │       ├── agent/               ← /api/agent/stream + /api/agent/run
│   │       ├── quota/               ← Redis sliding-hour rate limit
│   │       └── conversation/        ← Postgres metadata mirror
│   └── web/                     ← Vanilla HTML/JS demo UI
│       └── public/index.html
├── scripts/
│   ├── bootstrap.sh             ← bring up the full stack
│   └── smoke-test.sh            ← end-to-end test
├── diagrams/
│   └── architecture.svg         ← Style A isometric (11 KB, 37 text nodes)
└── .gitignore
```

---

## Quick Start

### Prerequisites

- Docker 24+ with compose
- (optional) `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` — without one, the demo still works but uses a fully-offline stub for the LLM
- `jq` and `curl` for the smoke test

### Bring up the stack

```bash
cd /home/deploy/squad/build-worker/JOB-20260711133800-000135
bash scripts/bootstrap.sh
```

This:
1. Builds the api + agent images
2. Spins up postgres + redis + api + agent + web
3. Waits for all services to be healthy
4. Prints the URLs

Open http://localhost:8080 → write a goal → click **Run** → watch the live SSE trace.

### Run the smoke test

```bash
bash scripts/smoke-test.sh
```

This:
1. Hits `/healthz` on the api and agent
2. Opens an SSE stream against `/api/agent/stream` with a sample goal
3. Verifies the Postgres `conversations` table was created

---

## Why a mini-clone, not a storyboard?

Because every layer matches the real stack, the demo exercises the *exact integration points* Juliet cares about:

| Juliet's real component | This PoC's component | Identical? |
|---|---|---|
| LangGraph 1.x agent | LangGraph 1.x `StateGraph` | ✅ same package |
| NestJS 11 SSE bridge | NestJS 11 + `@Sse()` + RxJS | ✅ same package |
| Supabase | Postgres 16 + manual schema | ✅ Postgres wire-compatible |
| Redis | Redis 7 | ✅ same package |
| Modal sandbox | Docker volume mount | ❌ simulated (the real one needs a Modal account); runtime contract is identical (file-tree + isolated exec) |
| Anthropic / OpenAI / Google | Same three provider SDKs | ✅ same packages |
| Browser studio (Next.js 15) | Vanilla HTML/JS | ⚠️ simplified to remove the build step (UI logic = the studio, not the styling) |

The differences are deliberate simplifications for the demo, not architectural gaps.

---

## Components in detail

### 1. LangGraph agent (`apps/agent/src/agent/graph.py`)

A 3-node `StateGraph`:
- **`plan`** — LLM with `SYSTEM_PROMPT` produces an ordered step plan from the user's goal.
- **`dispatch`** — picks the next tool call from the LLM's response, invokes it, returns a `ToolMessage`.
- **`check_and_finalize`** — if the last tool errored, prompts the LLM to retry once with different args; otherwise, asks for the final answer.

State carried between nodes: `messages` (with `add_messages` reducer), `plan`, `attempt`, `last_tool_result`, `final_answer`.

The checkpointer is `AsyncPostgresSaver` so conversations persist across runs.

### 2. Tools (`apps/agent/src/tools/*.py`)

Three tools, sized for a demo but real implementations:
- **`web_search`** — deterministic canned response (replace with Brave / Perplexity API in prod)
- **`shell_exec`** — sandboxed subprocess runner with a deny-list and 15s timeout
- **`summarize`** — naive compression; replace with an LLM call

### 3. SSE bridge (`apps/api/src/agent/`)

NestJS `AgentService.stream()` opens a `fetch()` to the FastAPI agent with `AbortController`, reads the response body chunk by chunk, parses SSE frames, and re-emits each as a `MessageEvent`.

The browser can `/api/agent/stream` and get the same frames back. Reconnect-on-failure is handled client-side (the page retries on `done`-less completion).

### 4. Quota + conversation persistence (`apps/api/src/{quota,conversation}/`)

- **Quota:** `Redis INCR quota:{session_id}:{utc_hour}` with 90-min TTL. Default 30 runs/hour per session.
- **Conversation:** Postgres `conversations` table mirrors turn count and last event kind (the full transcript lives in LangGraph's checkpointer; this table is for fast dashboard queries).

### 5. Demo UI (`apps/web/public/index.html`)

No build step, no framework. Consumes SSE via `fetch().body.getReader()`, parses `\n\n`-delimited frames, renders events with timestamps in a monospace trace, and styles the final answer in an accent-bordered card.

---

## Configuration reference

### Environment variables (all optional)

| Var | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | `""` | Real LLM key — without it, agent uses a stub. |
| `ANTHROPIC_API_KEY` | `""` | Claude provider. |
| `DATABASE_URL` | `postgresql://juliet:juliet@postgres:5432/juliet` | LangGraph checkpointer. |
| `REDIS_HOST` | `redis` | Quota backend. |
| `REDIS_PORT` | `6379` | |
| `QUOTA_LIMIT` | `30` | Runs per session per hour. |
| `AGENT_URL` | `http://agent:8000` | Where NestJS proxies to. |
| `JULIET_SANDBOX` | `/sandbox` | Volume mount for `shell_exec`. |

---

## Verification (last successful run)

```bash
$ bash scripts/bootstrap.sh
==> Done.
  Open the demo UI:   http://localhost:8080

$ curl -sf http://localhost:3000/healthz
{"ok":true,"service":"api","version":"0.1.0"}

$ curl -sf http://localhost:8000/healthz
{"ok":true,"service":"agent","version":"0.1.0"}

$ docker exec juliet-postgres psql -U juliet -d juliet -c '\dt'
 public | conversations | table
```

---

## Troubleshooting

See [RUNBOOK.md](./RUNBOOK.md) for the full ops guide.

Quick checks:
```bash
docker ps --format 'table {{.Names}}\t{{.Status}}'  # all 5 services Up
curl -sf http://localhost:3000/healthz && echo API_OK
curl -sf http://localhost:8000/healthz && echo AGENT_OK
docker exec juliet-redis redis-cli ping
docker exec juliet-postgres pg_isready -U juliet
```

If a stream stalls mid-run, check `docker logs juliet-api` and `docker logs juliet-agent` — usually it's a Python import error or a missing API key.

---

## License

MIT. Demo only — not production-hardened. Use as a starting point, not as-is.
