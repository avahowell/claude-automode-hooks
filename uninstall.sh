#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
SETTINGS="$HOME/.claude/settings.json"

if [ ! -f "$SETTINGS" ]; then
    echo "No settings file at $SETTINGS, nothing to uninstall."
    exit 0
fi

CLASSIFIER_CMD="uv run --project $PROJECT_DIR automode-classifier"
PROBE_CMD="uv run --project $PROJECT_DIR automode-probe"

# Remove our hook entries, leave everything else intact
jq --arg classifier "$CLASSIFIER_CMD" --arg probe "$PROBE_CMD" '
  # Remove classifier from PreToolUse
  (if .hooks.PreToolUse then
    .hooks.PreToolUse = [
      .hooks.PreToolUse[] | select(
        (.hooks // []) | all(.command != $classifier)
      )
    ]
  else . end) |

  # Remove probe from PostToolUse
  (if .hooks.PostToolUse then
    .hooks.PostToolUse = [
      .hooks.PostToolUse[] | select(
        (.hooks // []) | all(.command != $probe)
      )
    ]
  else . end) |

  # Clean up empty arrays
  (if .hooks.PreToolUse  == [] then del(.hooks.PreToolUse)  else . end) |
  (if .hooks.PostToolUse == [] then del(.hooks.PostToolUse) else . end) |
  (if .hooks == {}          then del(.hooks)                else . end)
' "$SETTINGS" > "$SETTINGS.tmp" && mv "$SETTINGS.tmp" "$SETTINGS"

echo "Removed automode-hook from $SETTINGS"
