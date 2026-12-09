# Skeleton Base

A personal knowledge base as a plain folder of Markdown files. Any AI tool can pick up your work from it: it reads
one short rules file, then only the pages the task needs. No app, no server, no account. Python 3.10+ standard
library only.

## Start here

- **Owner:** [wiki/how-this-base-works.md](wiki/how-this-base-works.md) (plain words: what each folder is, what syncs).
- **Every command:** `python3 tools/brain.py help`. The full reference (`docs/REFERENCE.md`: the sync rules, the tool
  matrix) and the list of changes (`CHANGELOG.md`) are in the Skeleton Base repository, not in an installed base.
- **Rules for the AI tools:** [AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md).
- **Security:** [SECURITY.md](SECURITY.md).

## Quick commands (run inside the base)

```
python3 tools/brain.py status      what is new since the last ingest
python3 tools/brain.py lint        check the pages
python3 tools/brain.py doctor      check the whole setup, with the fix for each problem
python3 tools/brain.py sessions    write wiki/sessions.md
python3 tools/brain.py products    write wiki/products.md (which release of each product is installed)
python3 tools/brain.py server      write wiki/server.md (what runs here)
python3 tools/brain.py plans       write wiki/plans.md (open plans; --close PATH finishes one)
python3 tools/brain.py recall "x"  past sessions: what was asked, changed, ended (0 tokens; --id, --file, --no-sub)
```

The `recall` command reads the AI tools' own transcripts (read-only). Nothing from them goes into a wiki page;
only a derived cache lives in `.brain/recall.json`.
Since 1.8.13 it also reads Claude Code subagent sessions and Hermes sessions (state.db, read-only), and a
PreToolUse hook (`recall-hook`) shows other sessions' changes to a file before an edit: Claude Code, and Codex
(`apply_patch`, installed by `connect`). `recall-hook --tool hermes` has no effect today (Hermes ignores its `context` key) and is not installed.
