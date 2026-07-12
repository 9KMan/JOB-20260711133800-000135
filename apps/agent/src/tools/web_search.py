"""Web-search tool — stub returns deterministic synthetic results.

Real Juliet would call Brave Search API, Perplexity, or scrape.
For the demo, we return canned results so the demo works offline and is
deterministic for screenshots / tests.
"""
from langchain_core.tools import tool


@tool
def web_search(query: str) -> str:
    """Search the web for the given query. Returns the top 3 hits as a string.

    Args:
        query: What to search for.

    Returns:
        A newline-separated list of "title — url — snippet".
    """
    # Deterministic canned response — replace with real search API call in prod.
    canned = [
        ("Juliet AI Marketing Platform", "https://juliet.space", "Juliet is an AI that runs marketing end-to-end."),
        ("LangGraph Documentation", "https://langchain-ai.github.io/langgraph/", "LangGraph is a framework for building stateful, multi-actor LLM applications."),
        ("NestJS Stream SSE", "https://docs.nestjs.com/techniques/server-sent-events", "Server-Sent Events can be returned from any NestJS handler returning an Observable."),
    ]
    lines = [f"{t} — {u} — {s}" for t, u, s in canned]
    return "\n".join(lines)
