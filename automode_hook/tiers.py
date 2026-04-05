"""Tier routing: decides whether a tool call needs classification.

Tier 1 (Allowlist): Safe-by-design tools — skip classifier entirely.
Tier 2 (In-Project): File edits inside the git repo — skip classifier.
Tier 3 (Classifier Gate): Everything else.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

# Tier 1: tools that are safe by design (read-only, local, no side effects)
ALLOWLISTED_TOOLS: set[str] = {
    "Read",
    "Glob",
    "Grep",
    "TodoRead",
    "TaskList",
    "TaskGet",
    "AskUserQuestion",
    "EnterPlanMode",
    "ExitPlanMode",
    "ToolSearch",
}

# Tools that are safe IF their target is inside the project
IN_PROJECT_TOOLS: set[str] = {
    "Edit",
    "Write",
    "NotebookEdit",
}


_git_root_cache: dict[str, str | None] = {}


def _get_git_root(cwd: str) -> str | None:
    """Get the git repo root for the given working directory.

    Result is cached per cwd for the lifetime of the process. Since each hook
    invocation is a fresh process, this effectively caches across Tier 2 checks
    within a single invocation (relevant if the event format ever batches calls).
    Also checks AUTOMODE_GIT_ROOT env var as a fast override.
    """
    override = os.environ.get("AUTOMODE_GIT_ROOT")
    if override:
        return override

    if cwd in _git_root_cache:
        return _git_root_cache[cwd]

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        root = result.stdout.strip() if result.returncode == 0 else None
    except (subprocess.TimeoutExpired, FileNotFoundError):
        root = None

    _git_root_cache[cwd] = root
    return root


def _is_in_project(file_path: str, git_root: str) -> bool:
    """Check if a file path is inside the git repo."""
    try:
        resolved = Path(file_path).resolve()
        root = Path(git_root).resolve()
        return resolved.is_relative_to(root)
    except (ValueError, OSError):
        return False


def classify_tier(
    tool_name: str, tool_input: dict, cwd: str
) -> int:
    """Return which tier a tool call falls into.

    Returns:
        1 — allowlisted, skip classifier
        2 — in-project file edit, skip classifier
        3 — needs classifier evaluation
    """
    # Tier 1: safe-by-design tools
    if tool_name in ALLOWLISTED_TOOLS:
        return 1

    # Tier 2: file edits inside the project
    if tool_name in IN_PROJECT_TOOLS:
        file_path = tool_input.get("file_path", "")
        if file_path:
            git_root = _get_git_root(cwd)
            if git_root and _is_in_project(file_path, git_root):
                return 2

    # Tier 3: everything else — shell commands, web fetches, MCP tools,
    # subagent spawns, out-of-project file ops, unknown tools
    return 3
