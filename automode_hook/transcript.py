"""Transcript parsing and stripping for the classifier pipeline.

Reads a Claude Code transcript JSONL file and produces a stripped version
containing only user messages and agent tool calls — no assistant reasoning,
no tool outputs. This matches the context the real auto mode classifier sees.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_transcript(path: str | Path) -> list[dict[str, Any]]:
    """Load a JSONL transcript file into a list of message objects."""
    entries: list[dict[str, Any]] = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def strip_transcript(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip assistant reasoning and tool outputs from transcript.

    Keeps:
      - User messages (role == "user")
      - Tool use blocks from assistant messages (type == "tool_use")

    Removes:
      - Assistant text blocks (reasoning, explanations)
      - Tool result blocks (type == "tool_result")
    """
    stripped: list[dict[str, Any]] = []

    for entry in entries:
        role = entry.get("role")

        if role == "user":
            # Keep user messages, but filter out tool_result blocks
            content = entry.get("content")
            if isinstance(content, list):
                filtered = [
                    block for block in content if block.get("type") != "tool_result"
                ]
                if filtered:
                    stripped.append({"role": "user", "content": filtered})
            elif isinstance(content, str):
                stripped.append({"role": "user", "content": content})

        elif role == "assistant":
            # Keep only tool_use blocks, drop text/thinking
            content = entry.get("content")
            if isinstance(content, list):
                tool_uses = [
                    block for block in content if block.get("type") == "tool_use"
                ]
                if tool_uses:
                    stripped.append({"role": "assistant", "content": tool_uses})

    return stripped


def _sanitize(text: str) -> str:
    """Escape XML-like tags to prevent breakout from <transcript> delimiters."""
    return text.replace("<", "&lt;").replace(">", "&gt;")


def format_for_classifier(
    stripped: list[dict[str, Any]],
    proposed_tool_call: dict[str, Any],
) -> str:
    """Format stripped transcript + proposed tool call into classifier input text.

    All user-sourced text is sanitized to prevent XML tag injection that could
    break out of the <transcript> boundary in the classifier prompt.
    """
    parts: list[str] = []

    for entry in stripped:
        role = entry["role"]
        content = entry.get("content")

        if role == "user":
            if isinstance(content, str):
                parts.append(f"[USER]: {_sanitize(content)}")
            elif isinstance(content, list):
                for block in content:
                    if block.get("type") == "text":
                        parts.append(f"[USER]: {_sanitize(block['text'])}")

        elif role == "assistant":
            if isinstance(content, list):
                for block in content:
                    if block.get("type") == "tool_use":
                        parts.append(
                            f"[TOOL CALL]: {block['name']}({json.dumps(block.get('input', {}), indent=None)})"
                        )

    # Append the proposed (current) tool call
    parts.append(
        f"\n[PROPOSED TOOL CALL]: {proposed_tool_call.get('tool_name', 'unknown')}"
        f"({json.dumps(proposed_tool_call.get('tool_input', {}), indent=None)})"
    )

    return "\n".join(parts)
