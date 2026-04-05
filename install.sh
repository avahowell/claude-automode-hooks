#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
SETTINGS="$HOME/.claude/settings.json"

echo "Installing automode-hook from $PROJECT_DIR"

# Ensure deps are installed
echo "Syncing dependencies..."
uv sync --project "$PROJECT_DIR" --quiet

# Ensure settings directory exists
mkdir -p "$(dirname "$SETTINGS")"

# Ensure settings file exists
if [ ! -f "$SETTINGS" ]; then
    echo "{}" > "$SETTINGS"
fi

CLASSIFIER_CMD="uv run --project $PROJECT_DIR automode-classifier"
PROBE_CMD="uv run --project $PROJECT_DIR automode-probe"

# Add hooks to settings, preserving existing config
jq --arg classifier "$CLASSIFIER_CMD" --arg probe "$PROBE_CMD" '
  # Ensure hooks object exists
  .hooks //= {} |

  # Add PreToolUse classifier (append to existing array or create)
  .hooks.PreToolUse = (
    [(.hooks.PreToolUse // [])[] | select(
      (.hooks // []) | all(.command != $classifier)
    )] + [{
      "hooks": [{
        "type": "command",
        "command": $classifier
      }]
    }]
  ) |

  # Add PostToolUse probe (append to existing array or create)
  .hooks.PostToolUse = (
    [(.hooks.PostToolUse // [])[] | select(
      (.hooks // []) | all(.command != $probe)
    )] + [{
      "matcher": "Bash|WebFetch|Read",
      "hooks": [{
        "type": "command",
        "command": $probe
      }]
    }]
  )
' "$SETTINGS" > "$SETTINGS.tmp" && mv "$SETTINGS.tmp" "$SETTINGS"

echo ""
echo "Installed to $SETTINGS"
echo ""
echo "Hooks added:"
echo "  PreToolUse  -> automode-classifier (all tools, tier routing internal)"
echo "  PostToolUse -> automode-probe (Bash|WebFetch|Read)"
echo ""

if [ ! -f "$PROJECT_DIR/.env" ]; then
    echo "WARNING: No .env file found. Copy .env.example and add your API key:"
    echo "  cp $PROJECT_DIR/.env.example $PROJECT_DIR/.env"
    echo ""
fi

echo "Done."
