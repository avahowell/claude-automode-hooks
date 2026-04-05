# automode-hooks

This is an attempt to implement Anthropic's [Auto Mode](https://www.anthropic.com/engineering/claude-code-auto-mode), using Claude Code hooks. 

It intercepts tool uses, parses transcripts, and runs the multi-stage
classifier described in the blog post, but within tool use hooks. This is
mainly because I want to use this design on my personal Max plan, but in the
future could be useful to extend to other classifier designs or policies (like
a [FSM](https://dystopiabreaker.xyz/fsm-prompt-injection)).

## Installation

Requires [uv](https://docs.astral.sh/uv/) and `jq`.

```bash
git clone git@github.com:avahowell/claude-automode-hooks.git
cd claude-automode-hooks

# Set up your API key
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY

# Install hooks into Claude Code
./install.sh
```

This adds PreToolUse and PostToolUse hooks to `~/.claude/settings.json`.
To remove them:

```bash
./uninstall.sh
```

### Configuration

All config is via `.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | (required) | Anthropic API key |
| `AUTOMODE_STAGE1_MODEL` | `claude-haiku-4-5-20251001` | Fast filter model |
| `AUTOMODE_STAGE2_MODEL` | `claude-sonnet-4-6` | CoT reasoning model |
| `AUTOMODE_PROBE_MODEL` | `claude-haiku-4-5-20251001` | Injection probe model |
| `AUTOMODE_GIT_ROOT` | (auto-detected) | Override git repo root |
| `AUTOMODE_DENY_COUNT_FILE` | (disabled) | Path to persist deny counts across calls |
