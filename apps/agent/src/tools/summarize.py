"""Summarize tool — naive compression. Real Juliet would call an LLM here.

For the demo, we just take the first sentence of each line, which is good enough
to make the tool visibly different from web_search in the live trace.
"""
from langchain_core.tools import tool


@tool
def summarize(text: str) -> str:
    """Compress text to its key points.

    Args:
        text: Input text to summarize.

    Returns:
        A short summary with key bullet points.
    """
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return "(empty input)"
    # Naive: take first sentence of each line, max 8 lines.
    out = []
    for line in lines[:8]:
        first = line.split(".")[0].strip()
        if first:
            out.append(f"• {first}")
    return "\n".join(out) if out else "(could not extract key points)"
