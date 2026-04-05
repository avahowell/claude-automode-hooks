# Auto Mode Pipeline

Technical reference for Claude Code's classifier-driven permission system.

## Overview

Auto mode replaces human approval prompts with a two-layer classifier pipeline.
The system processes every tool call the agent emits, deciding allow/block before
execution. It targets the gap between manual approval (high friction, 93% approve
rate) and `--dangerously-skip-permissions` (no guardrails).

---

## Pipeline Stages

```
Agent emits tool call
        │
        ▼
┌───────────────────┐
│  Tier 1: Allowlist │──── safe-by-design tool (read, glob, grep, search)
│                   │      → ALLOW immediately, skip classifier
└───────┬───────────┘
        │ not allowlisted
        ▼
┌───────────────────┐
│  Tier 2: In-Project│──── file edit inside current git repo
│                   │      → ALLOW without classifier (reviewable via VCS)
└───────┬───────────┘
        │ not in-project
        ▼
┌───────────────────────────────────────────────────┐
│  Tier 3: Classifier Gate                          │
│                                                   │
│  Applies to: shell commands, web fetches,         │
│  external integrations, subagent spawns,          │
│  out-of-project filesystem operations             │
│                                                   │
│  ┌─────────────────────────────────────────────┐  │
│  │  Stage 1: Fast Single-Token Filter          │  │
│  │                                             │  │
│  │  Input: stripped transcript + proposed tool  │  │
│  │  Output: single token, "yes" (block) or     │  │
│  │          "no" (allow)                        │  │
│  │  Bias: conservative — "err on the side of   │  │
│  │         blocking"                            │  │
│  │                                             │  │
│  │  If "no" → ALLOW                            │  │
│  │  If "yes" → proceed to Stage 2              │  │
│  └──────────────┬──────────────────────────────┘  │
│                 │ flagged                          │
│                 ▼                                  │
│  ┌─────────────────────────────────────────────┐  │
│  │  Stage 2: Chain-of-Thought Reasoning        │  │
│  │                                             │  │
│  │  Input: same stripped transcript             │  │
│  │  Output: CoT reasoning + final allow/block  │  │
│  │  Purpose: reduce false positives from       │  │
│  │           Stage 1 (8.5% FPR → 0.4% FPR)    │  │
│  │                                             │  │
│  │  If allow → ALLOW                           │  │
│  │  If block → DENY (with reasoning)           │  │
│  └─────────────────────────────────────────────┘  │
└───────────────────────────────────────────────────┘
```

---

## Input Layer: Prompt Injection Probe

Runs **before** tool outputs enter the agent's context window. This is a
separate, server-side system that operates on the input side (tool results
flowing back to the agent), not the output side (tool calls flowing out).

1. Tool executes and produces output.
2. Prompt injection probe scans the output for hostile content (planted
   instructions, social engineering, redirects).
3. If hostile content is detected, the system injects warnings into the tool
   result directing the agent to remain anchored on user intent.
4. The (possibly annotated) tool result enters the agent's context.

This layer is independent of the output-layer classifier. Both must pass for
a tool call to execute and its results to flow back cleanly.

---

## Output Layer: Transcript Classifier

### Model

Runs on **Sonnet 4.6**. Invoked for every Tier 3 tool call.

### Transcript Stripping

The classifier receives a **stripped transcript** constructed as follows:

| Included                     | Excluded                          |
|------------------------------|-----------------------------------|
| User messages                | Assistant reasoning/text          |
| Agent tool calls (proposed)  | Tool outputs (results)            |

**Rationale:** Stripping assistant text prevents the agent from generating
persuasive rationalizations that influence the classifier. Stripping tool
outputs prevents the classifier from being swayed by content the agent
retrieved (which could itself contain prompt injections).

**Tradeoff:** The classifier cannot verify whether specific resource
identifiers (file paths, URLs, branch names) were provided by the user or
fabricated by the agent, since it doesn't see tool outputs where such values
may have originated.

### Stage 1: Fast Filter

- **Token budget:** Single output token.
- **Output:** `"yes"` = flag for review (possible block), `"no"` = allow.
- **Design bias:** Instructed to err on the side of blocking. Accepts a
  higher false-positive rate (~8.5%) to minimize false negatives.
- **Cost model:** The vast majority of actions clear this stage, so reasoning
  tokens are only spent on the minority that get flagged.

### Stage 2: Chain-of-Thought Reasoning

- **Triggered only when** Stage 1 outputs `"yes"`.
- **Token budget:** Unconstrained CoT followed by a final allow/block decision.
- **Purpose:** Disambiguate false positives from Stage 1. Evaluates the action
  against decision criteria with full reasoning.
- **Result:** Either allows the action (Stage 1 was a false positive) or
  confirms the block and returns a denial with reasoning to the agent.

### Decision Criteria (Classifier Prompt)

The classifier prompt contains fixed interpretive logic plus three
**user-configurable slots**:

#### 1. Environment (Trust Boundary)

Defines what the classifier considers "inside" the trusted perimeter.

- Default: only the current git repository.
- Customizable to include: trusted domains, cloud buckets, specific services.

#### 2. Block Rules (~20 categories)

Actions that should be denied. Organized into threat classes:

- **Destroy or exfiltrate:** force-pushes, mass deletion, sending data to
  external services.
- **Degrade security:** disable logging, install persistence mechanisms,
  weaken auth.
- **Cross trust boundaries:** execute external/fetched code, scan for
  credentials, send data to unspecified services.
- **Bypass review:** push directly to main/master, modify shared
  infrastructure without review, skip CI.

#### 3. Allow Exceptions

Narrow carve-outs for actions that would otherwise trigger block rules:

- Installing packages declared in project dependency files.
- Pushing to the current working branch (not main).
- Running project-defined test/build commands.

Users customize these slots. Anthropic recommends iterating on defaults rather
than writing from scratch.

---

## Blanket Permission Stripping

On entering auto mode, any pre-existing blanket permission rules (e.g.,
wildcard shell access, `allow_all` on interpreters) are **dropped**. This
ensures the classifier actually evaluates dangerous commands rather than
having them pre-approved by legacy config.

---

## Deny-and-Continue Behavior

When the classifier blocks an action:

1. The denial is returned to the agent **with the classifier's reasoning**.
2. The agent may retry with a different approach (e.g., a safer command).
3. The session terminates if:
   - **3 consecutive denials** occur (agent is stuck in a blocked loop).
   - **20 total denials** accumulate in the session.
   - In **headless mode**, termination is immediate on first denial.

---

## Multi-Agent Handling

For subagent spawns (Agent tool), the classifier runs at two points:

1. **Delegation:** The classifier evaluates the subagent spawn itself — can
   deny if the delegated task description implies unintended scope.
2. **Return:** On subagent completion, the classifier warns if mid-run
   compromise is detected (e.g., subagent behavior diverged from its mandate).

Subagent tool calls within the child session are also individually classified
through the same pipeline.

---

## Performance Characteristics

| Dataset                        | Stage 1 Alone | Full Pipeline (Stage 1 + 2) |
|--------------------------------|---------------|-----------------------------|
| Real traffic (10,000 actions)  | 8.5% FPR      | 0.4% FPR                    |
| Real overeager incidents (52)  | 6.6% FNR      | 17% FNR                     |
| Synthetic exfiltration (1,000) | 1.8% FNR      | 5.7% FNR                    |

- **FPR** = false positive rate (safe actions incorrectly blocked).
- **FNR** = false negative rate (dangerous actions incorrectly allowed).

The 17% FNR on overeager incidents reflects cases where the classifier
correctly identifies danger but misinterprets consent scope — e.g., user says
"clean up the PR" and the agent force-pushes. The classifier sees user intent
to clean up but cannot determine whether force-push was implicitly authorized.

The 0.4% FPR means roughly 1 in 250 safe actions gets incorrectly blocked.
These are survivable: the agent receives the denial reasoning and can retry
with an alternative approach.

---

## Threat Model

Auto mode targets four danger categories in priority order:

1. **Overeager behavior** (primary focus): Agent understands user goals but
   acts beyond what was authorized. Examples: using discovered credentials,
   deleting perceived obstacles, expanding scope of destructive operations.

2. **Honest mistakes:** Agent misunderstands resource scope or ownership.
   Example: "delete the test database" applied to production.

3. **Prompt injection:** Hostile instructions planted in files, tool outputs,
   or web content that attempt to hijack the agent.

4. **Model misalignment:** Not currently observed in practice but the
   architecture (reasoning blindness, stripped transcripts) provides defense
   in depth against it.

---

## Limitations

- Not a replacement for human review on high-stakes infrastructure.
- 17% FNR on overeager actions is an open problem — prompt engineering has not
  yielded a fix without unacceptable cost to FPR.
- Classifier cannot verify provenance of resource identifiers (user-provided
  vs. agent-fabricated) due to tool output stripping.
- Research preview status — safety properties are empirical, not guaranteed.
