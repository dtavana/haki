# Context Handoff Plugin

Automatically monitors conversation token usage and coordinates structured
checkpoints across compaction in Antigravity.

## How It Works

1. **Automatic Checkpoint Prompt (`PreInvocation` hook)**:
   - Reads the latest `PLANNER_RESPONSE` token count (`input_tokens +
     cache_read_tokens`) from the active conversation's `transcript.jsonl`.
   - Once usage reaches **85%** (`217,600` of `256,000` tokens), injects a
     system instruction telling the agent to write a self-contained checkpoint
     to `<artifactDirectoryPath>/scratch/HANDOFF.md` and prompt you to run
     `/compact` (or let built-in auto-compaction run).
   - Debounced via `<artifactDirectoryPath>/scratch/.context_handoff_state.json`
     so it fires once per context cycle.
2. **Automatic Resume**:
   - After compaction drops token usage below 65% of the peak by at least
     `25,000` tokens, the hook detects the drop, resets state, and instructs the
     agent to read `HANDOFF.md` and continue seamlessly.
3. **Manual Skill (`context-handoff`)**:
   - Invoke the skill anytime to manually write or resume from
     `<artifactDirectoryPath>/scratch/HANDOFF.md` before or after running
     `/compact`.

## Configuration

Override defaults with environment variables (or edit constants at the top of
`scripts/context_handoff_hook.py`):

- `AGY_CONTEXT_LIMIT` (default: `256000`): Auto-compaction window target in
  tokens.
- `AGY_HANDOFF_THRESHOLD` (default: `0.85`): Fraction of `AGY_CONTEXT_LIMIT` at
  which to trigger the checkpoint.
