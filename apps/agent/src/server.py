"""FastAPI bridge — exposes the LangGraph agent over HTTP + SSE.

The NestJS API forwards HTTP requests from the browser here, and SSE streams
back plan / tool_result / final events. The agent runs in Python because
LangGraph 1.x is Python-only today.

Run: uvicorn apps.agent.src.server:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from apps.agent.src.agent.graph import stream_agent

log = logging.getLogger("juliet.agent")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(title="Juliet Agent (LangGraph 1.x)", version="0.1.0")


DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://juliet:juliet@localhost:5432/juliet",
)


class AgentRequest(BaseModel):
    goal: str = Field(..., min_length=1, max_length=2000)
    thread_id: str | None = None


class AgentResponse(BaseModel):
    thread_id: str
    answer: str
    events: list[dict]


@app.get("/healthz")
async def healthz():
    return {"ok": True, "service": "agent", "version": "0.1.0"}


@app.post("/agent/run")
async def run_agent(req: AgentRequest):
    """Stream SSE events to the client."""
    thread_id = req.thread_id or f"thread-{uuid.uuid4().hex[:8]}"

    async def event_gen():
        buffer = []
        try:
            async for chunk in stream_agent(req.goal, thread_id, DATABASE_URL):
                # Buffer non-empty event payloads so we can also return the final answer.
                payload = chunk.removeprefix("data: ").strip()
                if payload and payload != '{"event": "done"}':
                    try:
                        buffer.append(json.loads(payload))
                    except Exception:
                        pass
                yield chunk
                await asyncio.sleep(0)  # yield to event loop
        except Exception as e:
            log.exception("agent stream failed")
            yield f"data: {json.dumps({'event': 'error', 'data': {'message': str(e)}})}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream",
                              headers={"X-Thread-Id": thread_id, "Cache-Control": "no-cache"})


@app.post("/agent/run-sync", response_model=AgentResponse)
async def run_agent_sync(req: AgentRequest):
    """Run to completion and return the final answer plus the event trace.

    Useful for the demo UI on slow connections where SSE keeps getting dropped.
    """
    thread_id = req.thread_id or f"thread-{uuid.uuid4().hex[:8]}"
    events: list[dict] = []
    final_answer = ""
    try:
        async for chunk in stream_agent(req.goal, thread_id, DATABASE_URL):
            payload = chunk.removeprefix("data: ").strip()
            if payload and payload != '{"event": "done"}':
                try:
                    parsed = json.loads(payload)
                    events.append(parsed)
                    if parsed.get("event") == "final":
                        final_answer = parsed["data"]["answer"]
                except Exception:
                    pass
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return AgentResponse(thread_id=thread_id, answer=final_answer, events=events)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
