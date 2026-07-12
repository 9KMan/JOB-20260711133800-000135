"""Shell-exec tool — restricted to a sandbox directory, returns stdout/stderr.

Real Juliet uses Modal cloud sandboxes. For the demo, we shell out with a
very restricted `cwd` and a denylist of dangerous commands. This is intentionally
NOT production-safe — it's a demo safety net, not a security boundary.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from langchain_core.tools import tool

SANDBOX_ROOT = Path(os.environ.get("JULIET_SANDBOX", "/tmp/juliet-sandbox")).resolve()
SANDBOX_ROOT.mkdir(parents=True, exist_ok=True)

_DENY = ("rm -rf /", "mkfs", "dd if=", ":(){:|:&};:", "shutdown", "reboot", "poweroff")


@tool
def shell_exec(command: str) -> str:
    """Run a shell command in the sandboxed working directory.

    Args:
        command: A short bash command. Output is captured stdout/stderr (max 4 KiB).

    Returns:
        Captured stdout, or an error message if the command was rejected.
    """
    if any(bad in command for bad in _DENY):
        return f"REFUSED: command contains a blocked token"
    if len(command) > 512:
        return "REFUSED: command too long (>512 chars)"
    try:
        result = subprocess.run(
            command, shell=True, cwd=str(SANDBOX_ROOT),
            capture_output=True, text=True, timeout=15,
        )
        out = (result.stdout or "") + (result.stderr or "")
        return out[:4096] or "(no output)"
    except subprocess.TimeoutExpired:
        return "ERROR: command timed out (15s)"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
