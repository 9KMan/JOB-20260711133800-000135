"""
Juliet-clone LangGraph agent — Plan → Tool dispatch → Self-check → Answer.

This is a real LangGraph 1.x StateGraph with:
- 3 tools (web_search, shell_exec, summarize)
- Postgres checkpointer (so conversations persist)
- Streaming events (so NestJS SSE bridge can forward them)
- Self-correction loop (retry-on-fail with attempt counter)

Run: python -m apps.agent.src.agent.graph
"""
from __future__ import annotations

import json
import logging
import os
import time
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from apps.agent.src.tools.web_search import web_search
from apps.agent.src.tools.shell_exec import shell_exec
from apps.agent.src.tools.summarize import summarize


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------

class AgentState(TypedDict):
    """State passed between nodes.

    `messages` is appended via the add_messages reducer so the full transcript
    accumulates. `attempt` tracks retry count for self-correction.
    """
    messages: Annotated[list[BaseMessage], add_messages]
    plan: list[dict[str, Any]]
    attempt: int
    last_tool_result: str | None
    final_answer: str | None


SYSTEM_PROMPT = """You are Juliet, an AI that runs marketing end-to-end.

You have three tools:
- web_search(query): for current information / market research.
- shell_exec(command): for filesystem / data manipulation in the sandbox.
- summarize(text): to compress a long thread into bullet points.

Workflow:
1. Read the user's goal.
2. Plan: which tools to call, in what order.
3. Call tools one at a time. If a tool errored, retry at most once with a
   different argument; if it still fails, surface the failure to the user
   instead of looping forever.
4. When you have enough information, write a final answer.

Be concise. Be honest. If you can't accomplish the goal, say so.
"""


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def make_planner_node(llm):
    """Plan: turn user goal into ordered tool-call plan."""
    def plan(state: AgentState) -> dict:
        msgs = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
        response = llm.invoke(msgs)
        # Naive plan extraction — real impl would parse JSON or call structured output.
        plan_steps = [{"step": i + 1, "thought": c.content}
                      for i, c in enumerate(response.content)
                      if isinstance(c, str)]
        return {"plan": plan_steps[:3], "messages": [response], "attempt": 0}
    return plan


def make_tool_node(tools_by_name):
    """Dispatch: pick next tool from plan, call it, return ToolMessage."""
    def dispatch(state: AgentState) -> dict:
        last_ai = next((m for m in reversed(state["messages"]) if isinstance(m, AIMessage)), None)
        if last_ai is None or not getattr(last_ai, "tool_calls", None):
            return {"messages": [AIMessage(content="(no tool call requested)")]}
        tool_call = last_ai.tool_calls[0]
        name = tool_call["name"]
        args = tool_call["args"]

        tool_fn = tools_by_name.get(name)
        if tool_fn is None:
            return {"messages": [ToolMessage(content=f"unknown tool: {name}", tool_call_id=tool_call["id"])]}

        try:
            result = tool_fn.invoke(args)
            return {"messages": [ToolMessage(content=str(result), tool_call_id=tool_call["id"])], "last_tool_result": str(result)}
        except Exception as e:
            return {"messages": [ToolMessage(content=f"tool error: {e}", tool_call_id=tool_call["id"])], "attempt": state["attempt"] + 1}
    return dispatch


def make_self_check_node(llm):
    """Self-correct: if previous tool returned an error, retry once with a refined call.

    Otherwise, write the final answer.
    """
    def check_and_finalize(state: AgentState) -> dict:
        # If we already have a final answer, return early (idempotent end).
        if state.get("final_answer"):
            return {}

        # If last tool returned an error and we have retries left, ask LLM to refine.
        last_msg = state["messages"][-1] if state["messages"] else None
        if isinstance(last_msg, ToolMessage) and last_msg.content.startswith("tool error:") and state["attempt"] < 1:
            refine_prompt = (
                "The previous tool call failed. Try a different argument. "
                "If you cannot succeed, write 'GIVE_UP' as your final answer."
            )
            response = llm.invoke(state["messages"] + [HumanMessage(content=refine_prompt)])
            return {"messages": [response], "attempt": state["attempt"] + 1}

        # Otherwise, write final answer.
        response = llm.invoke(state["messages"] + [HumanMessage(content="Now write the final concise answer for the user. No tool calls. Max 6 sentences.")])
        return {"messages": [response], "final_answer": response.content}
    return check_and_finalize


def route_after_check(state: AgentState) -> Literal["dispatch", END]:
    """If we just wrote a refined call, loop back to dispatch. Otherwise end."""
    last_msg = state["messages"][-1] if state["messages"] else None
    if isinstance(last_msg, AIMessage) and getattr(last_msg, "tool_calls", None):
        return "dispatch"
    return END


# ---------------------------------------------------------------------------
# Build the graph
# ---------------------------------------------------------------------------

def build_graph(llm, tools_by_name):
    g = StateGraph(AgentState)

    g.add_node("plan", make_planner_node(llm))
    g.add_node("dispatch", make_tool_node(tools_by_name))
    g.add_node("check_and_finalize", make_self_check_node(llm))

    g.add_edge(START, "plan")
    g.add_edge("plan", "dispatch")
    g.add_edge("dispatch", "check_and_finalize")
    g.add_conditional_edges("check_and_finalize", route_after_check, {"dispatch": "dispatch", END: END})

    return g


# ---------------------------------------------------------------------------
# Entrypoint — used by the NestJS SSE bridge
# ---------------------------------------------------------------------------

async def stream_agent(user_goal: str, thread_id: str, db_uri: str):
    """Yield SSE-formatted events as the agent works.

    Yields strings like:
        data: {"event": "plan", "data": {...}}\\n\\n
        data: {"event": "tool_result", "data": {...}}\\n\\n
        data: {"event": "final", "data": {...}}\\n\\n
    """
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0, streaming=False)
    tools = [web_search, shell_exec, summarize]
    tools_by_name = {t.name: t for t in tools}
    llm = llm.bind_tools(tools)

    graph = build_graph(llm, tools_by_name).compile(
        checkpointer=AsyncPostgresSaver.from_conn_string(db_uri) if db_uri else None,
    )

    config = {"configurable": {"thread_id": thread_id}}
    initial_state: AgentState = {
        "messages": [HumanMessage(content=user_goal)],
        "plan": [],
        "attempt": 0,
        "last_tool_result": None,
        "final_answer": None,
    }

    yield f"data: {json.dumps({'event': 'thinking', 'data': {'phase': 'starting', 'thread_id': thread_id}})}\n\n"

    # Stream in two phases: first the plan, then the dispatch + finalize.
    async for event in graph.astream(initial_state, config=config, stream_mode="updates"):
        for node_name, node_state in event.items():
            ts = time.time()
            if node_name == "plan":
                yield f"data: {json.dumps({'event': 'plan', 'data': {'steps': node_state.get('plan', []), 'ts': ts}})}\n\n"
            elif node_name == "dispatch":
                last_msg = node_state.get("messages", [])[-1] if node_state.get("messages") else None
                yield f"data: {json.dumps({'event': 'tool_result', 'data': {'content': getattr(last_msg, 'content', '')[:500], 'ts': ts}})}\n\n"
            elif node_name == "check_and_finalize":
                final = node_state.get("final_answer")
                if final:
                    yield f"data: {json.dumps({'event': 'final', 'data': {'answer': final, 'ts': ts}})}\n\n"

    yield f"data: {json.dumps({'event': 'done'})}\n\n"


if __name__ == "__main__":
    # Tiny smoke test — no DB, defaults to in-memory checkpointer.
    import asyncio
    async def main():
        async for chunk in stream_agent("Summarize what LangGraph is in 2 sentences.", "thread-test", os.environ.get("DATABASE_URL", "")):
            print(chunk, end="")
    asyncio.run(main())
