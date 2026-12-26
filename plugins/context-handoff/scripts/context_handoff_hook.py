#!/usr/bin/env python3
"""Antigravity PreInvocation hook for automatic context checkpointing and handoff.

Monitors live conversation token usage from `transcript.jsonl`, prompts the agent
to checkpoint state to `<artifactDirectoryPath>/scratch/HANDOFF.md` when reaching
the configured context threshold, and instructs the agent to resume from
`HANDOFF.md` after compaction drops the token count.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from typing import Any

CONTEXT_LIMIT = int(os.environ.get("AGY_CONTEXT_LIMIT", "256000"))
CHECKPOINT_RATIO = float(os.environ.get("AGY_HANDOFF_THRESHOLD", "0.85"))
COMPACTION_DROP_RATIO = 0.65
MIN_DROP_TOKENS = 25000

DEFAULT_STATE: dict[str, Any] = {
    "peak_tokens": 0,
    "last_tokens": 0,
    "checkpoint_requested_at_tokens": None,
    "resumed_after_drop_at_step": None,
}


def read_latest_token_usage(transcript_path: Path) -> tuple[int, int] | None:
    """Tail-read transcript.jsonl to find the latest entry with token counts.

    Returns `(current_tokens, step_index)` or `None` if no token entry exists.
    """
    file_size = transcript_path.stat().st_size
    if file_size == 0:
        return None

    chunk_sizes = (256 * 1024, 1024 * 1024, 4 * 1024 * 1024, file_size)
    seen_full_file = False

    with transcript_path.open("rb") as fh:
        for chunk_size in chunk_sizes:
            if seen_full_file:
                break
            read_size = min(chunk_size, file_size)
            offset = file_size - read_size
            if offset == 0:
                seen_full_file = True

            fh.seek(offset)
            raw = fh.read(read_size)
            text = raw.decode("utf-8", errors="replace")
            lines = text.splitlines()
            if offset > 0 and lines:
                # Discard partial leading line when starting mid-file.
                lines = lines[1:]

            for line in reversed(lines):
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(entry, dict):
                    continue

                has_tokens = (
                    entry.get("input_tokens") is not None
                    or entry.get("cache_read_tokens") is not None
                )
                is_planner = entry.get("type") == "PLANNER_RESPONSE"
                if (is_planner or "input_tokens" in entry) and has_tokens:
                    input_tokens = int(entry.get("input_tokens") or 0)
                    cache_read_tokens = int(entry.get("cache_read_tokens") or 0)
                    step_index = int(entry.get("step_index", -1))
                    return input_tokens + cache_read_tokens, step_index

    return None


def load_state(state_path: Path) -> dict[str, Any]:
    """Load persisted per-conversation hook state, or return defaults."""
    if not state_path.exists():
        return dict(DEFAULT_STATE)
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            merged = dict(DEFAULT_STATE)
            merged.update(data)
            return merged
    except Exception:
        pass
    return dict(DEFAULT_STATE)


def save_state(state_path: Path, state: dict[str, Any]) -> None:
    """Atomically persist per-conversation hook state."""
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_name(f"{state_path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, state_path)


def emit_system_message(system_message: str, user_markdown: str) -> None:
    """Emit a strict PreInvocationHookResult payload with a single systemMessage step."""
    result = {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": system_message,
                    "metadata": {
                        "user_markdown": user_markdown,
                    },
                }
            }
        ]
    }
    print(json.dumps(result))


def main() -> None:
    raw_stdin = sys.stdin.read().strip()
    if not raw_stdin:
        print("{}")
        return

    payload = json.loads(raw_stdin)
    if not isinstance(payload, dict):
        print("{}")
        return

    transcript_raw = payload.get("transcriptPath")
    artifact_raw = payload.get("artifactDirectoryPath")
    if not transcript_raw or not artifact_raw:
        print("{}")
        return

    transcript_path = Path(transcript_raw)
    if not transcript_path.is_file():
        print("{}")
        return

    usage = read_latest_token_usage(transcript_path)
    if usage is None:
        print("{}")
        return

    current_tokens, latest_step_index = usage
    scratch_dir = Path(artifact_raw) / "scratch"
    handoff_path = scratch_dir / "HANDOFF.md"
    state_path = scratch_dir / ".context_handoff_state.json"

    state = load_state(state_path)
    peak_tokens = int(state.get("peak_tokens") or 0)

    # 1. Detect conversation compaction via significant token drop.
    if (
        peak_tokens > 0
        and current_tokens < peak_tokens * COMPACTION_DROP_RATIO
        and (peak_tokens - current_tokens) >= MIN_DROP_TOKENS
    ):
        old_peak = peak_tokens
        state["peak_tokens"] = current_tokens
        state["last_tokens"] = current_tokens
        state["checkpoint_requested_at_tokens"] = None

        if handoff_path.exists() and state.get("resumed_after_drop_at_step") != latest_step_index:
            state["resumed_after_drop_at_step"] = latest_step_index
            save_state(state_path, state)
            emit_system_message(
                system_message=(
                    f"Conversation compaction was detected (context dropped from "
                    f"{old_peak:,} to {current_tokens:,} tokens). Immediately read "
                    f"`{handoff_path}` using `read_file` to restore full task state, "
                    f"decisions, modified files, and next steps, then resume work "
                    f"seamlessly without asking the user to repeat context."
                ),
                user_markdown=(
                    f"> **Context Handoff:** Compaction detected "
                    f"({old_peak:,} \u2192 {current_tokens:,} tokens). "
                    f"Resuming from `HANDOFF.md`."
                ),
            )
            return

        save_state(state_path, state)
        print("{}")
        return

    # 2. Detect crossing of the checkpoint threshold.
    threshold_tokens = int(CONTEXT_LIMIT * CHECKPOINT_RATIO)
    new_peak = max(peak_tokens, current_tokens)
    changed = new_peak != peak_tokens or state.get("last_tokens") != current_tokens
    state["peak_tokens"] = new_peak
    state["last_tokens"] = current_tokens

    if current_tokens >= threshold_tokens and state.get("checkpoint_requested_at_tokens") is None:
        state["checkpoint_requested_at_tokens"] = current_tokens
        save_state(state_path, state)
        pct = (current_tokens / CONTEXT_LIMIT) * 100
        emit_system_message(
            system_message=(
                f"Context usage has reached {current_tokens:,} / {CONTEXT_LIMIT:,} tokens "
                f"({pct:.0f}%). Before continuing other work, write (overwrite) a comprehensive, "
                f"self-contained checkpoint to `{handoff_path}` covering:\n"
                f"1. Goal & user requirements\n"
                f"2. Completed work (exact file paths modified/created, commands run, verified results)\n"
                f"3. Key decisions, constraints, and pitfalls discovered\n"
                f"4. Current state (branch/bookmark, uncommitted changes, active background tasks)\n"
                f"5. Exact ordered next steps to resume seamlessly\n\n"
                f"After writing `{handoff_path}`, briefly tell the user the checkpoint is saved "
                f"and that they can run `/compact` now (or continue and let auto-compaction trigger; "
                f"either way you will automatically resume from `HANDOFF.md` afterward)."
            ),
            user_markdown=(
                f"> **Context Handoff ({pct:.0f}%):** Context reached "
                f"{current_tokens:,} / {CONTEXT_LIMIT:,} tokens. Checkpointing state to "
                f"`HANDOFF.md` \u2014 run `/compact` once saved (or let auto-compaction trigger) "
                f"to resume automatically."
            ),
        )
        return

    # 3. Normal turn: update state if needed and emit empty hook result.
    if changed or not state_path.exists():
        save_state(state_path, state)
    print("{}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("{}")
        sys.exit(0)
