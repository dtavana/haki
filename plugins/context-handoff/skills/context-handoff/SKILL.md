---
name: context-handoff
description: >-
  Checkpoint conversation state to HANDOFF.md in per-conversation temporary
  storage before compacting, and resume cleanly from HANDOFF.md after
  compaction.
---

# Context Handoff

Use this skill to manually save a structured checkpoint before compacting a
long conversation, or to resume work from an existing checkpoint afterward.

## Storage Location

Always store handoff files in the current conversation's temporary scratch
directory so project repositories remain clean:

```text
<artifactDirectoryPath>/scratch/HANDOFF.md
```

(If you are running in a project workspace, do not write `HANDOFF.md` inside the
workspace directory.)

## Checkpointing Before Compaction

When checkpointing the current conversation:

1. Write (overwrite) `<artifactDirectoryPath>/scratch/HANDOFF.md` with these
   five sections:
   - **Goal & User Requirements**: What the user asked for and acceptance
     criteria.
   - **Completed Work**: Exact file paths created or modified, commands run, and
     verified outcomes.
   - **Key Decisions, Constraints & Pitfalls**: Architecture choices, user rules,
     and gotchas encountered.
   - **Current State**: Active branch/bookmark, uncommitted changes, running
     background tasks, or open questions.
   - **Ordered Next Steps**: Exact remaining steps needed to resume without
     re-discovering context.
2. Briefly confirm to the user that `HANDOFF.md` has been saved and let them
   know they can run `/compact` now (or let auto-compaction trigger).

## Resuming After Compaction

When resuming from a handoff (either manually or when prompted by the
`context-handoff` hook after compaction):

1. Read `<artifactDirectoryPath>/scratch/HANDOFF.md` using `read_file`.
2. Reconstruct active step tracking if needed and continue directly with the
   first pending item in **Ordered Next Steps** without asking the user to
   repeat context.
