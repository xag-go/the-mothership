# Changelog

Changes to the skeleton structure and tools (not to anyone's content).

## v1.9.2 - 2026-12-15
- A Hermes auth.json that holds only credential-pool metadata (no token) is no longer treated as a secret file; doctor lists it as kept in place.

## v1.9.1 - 2026-12-15
- `init` and updates now replace the kit files (including `tools/brain.py` itself) in one step: a program that reads a file while it is being replaced, or a crash in the middle, can no longer see a half-written file.
 With `"vault_readable_by_agents": true`, a vaulted folder that a tool replaced with a real folder is now quarantined in `<vault>/.quarantine/<date>/`, like a file, instead of being copied back into the vault. It waits until nothing inside has changed for a few seconds, is skipped (and tried again next run) when it holds a link or a special file, and is not copied twice when the same content is already quarantined. `doctor` reports each file inside it as an ERROR until you move it to a real vault and add one `.cleared` marker next to the folder.

## v1.9.0 - 2026-12-15
- A `.npmrc` or `.pypirc` file now counts as a secret file only when its content holds a credential (a token, password or `_auth` line). A plugin file that only names a registry is no longer reported by `doctor` or moved to the vault by `watch`, so plugin updates stop looping.
 The check also reads `.pypirc` the way Python's config parser does (`password: x`, a value on the next indented line, a commented-out password), strips a BOM and quotes around npm keys, and treats `user:password@` inside a URL as a credential.
- New opt-in setting `"vault_readable_by_agents": true` in `engines.json`, for installs where the AI agents can read the vault folder. `watch` then moves each new secret file to `<vault>/.quarantine/<date>/` instead of vaulting it, and `doctor` reports every quarantined file as an ERROR until you move it to a real vault, rotate it and add a `.cleared` marker.
 Quarantine refuses to write through a linked folder in the vault, never replaces an earlier quarantined file, and does not make a new copy when the same content is already quarantined. With that setting on, a vaulted folder that a tool replaced is still re-vaulted but logs a WARN, and `doctor` shows one WARN row per vaulted folder.

## v1.8.26 - 2026-12-13
- The plans register (`wiki/plans.md`) follows the plan files. The generated-pages run (`daily_pages`) rewrites it only when its text would change: a plan's NOW Left or status, or a new or closed plan. When nothing changed it writes nothing (no mtime change, no commit); the `updated:` date line alone is not a change. Plans are parsed only when the fingerprint changed (the UTC day, and each plan file's path, mtime and size with its folder; state in `.brain/plans-register.json`, gitignored). Nothing is written when there are no plans and no register yet. Before, only `brain.py plans` by hand refreshed it, so `brain.py lint` reported the register stale after any plan edit. Watch does not wake on edits under `plans/`; its rescan (every 10 minutes) runs the pipeline, so a plan edit reaches the register within one rescan.
- The register step cannot stop a cycle: any error is printed in one line and the rest of the daily run goes on. A plan that is not UTF-8 is read with replacement characters instead of failing.
- Watch commits `wiki/plans.md` exactly as the generator wrote it; a session save made after that write stays the session's. A hand save to `wiki/plans.md` is overwritten when the page is regenerated, the same as the other generated pages. An unreadable or unwritable `.brain/plans-register.json` costs the cache and one stderr line; the watch cycle goes on.

## v1.8.25 - 2026-12-11
- Robots never sweep a session's edit made during their run (Codex audit of 1.8.24). Each robot commits exactly the text it wrote, so a later session edit stays uncommitted for that session. Watch does not commit a page a session saved while it was filing; the page's bookkeeping waits too, and watch reads the page once more just before writing. `wiki/index.md` is committed as the HEAD text with only its generated list rebuilt, so a hand note outside the list stays the session's. The shared-index update holds `index.lock` from its read to its write. A failed inbox tidy run claims a page only when the page's citation of the batch is new.
- Closing more timing gaps (Codex round 25). Tidy commits exactly the page text its checks read, never a second read. Watch leaves a page for the session when the page already differed from the last commit when filing first read it. Inbox tidy may add a second fact to a page that already cites the same memory; if that run fails, the page is put back only while it still holds what the tool left, otherwise the session's text stays and the log names the page. Watch's filing records wait while a page they name from an earlier run is still uncommitted. The index rebuild starts again when a hand note is saved while the list is built.
- Codex round 26: a failed tidy run puts a page back only while it still holds what the tool left; a later save stays and the log names the page. Tidy does not commit a page that already differed from the last commit when its job started. The shared-index update stops and retries later when a git read fails, and works in a new repo that has no index file yet. Watch commits a generated page with the text it saw when it noticed the change.
- Codex round 27: tidy does not commit a page a session saved between two of its jobs on that page. A robot commit stops when git cannot build its private index, or cannot read a `wiki/index.md` that is in the last commit. Watch's filing records wait when git cannot say which pages are held. Watch reads a generated page once and commits exactly what it read.
- Codex round 28: a robot commit reads the last commit once, before it checks what changed, and builds only on that one; if someone commits meanwhile, the robot commits nothing and tries again next run. A generated page watch saw deleted is committed as a deletion, never as a file someone put back since. The index commit stops when git cannot say whether `wiki/index.md` is in the last commit.
- Codex round 29: watch and tidy note the last commit before they read anything, and a robot never commits a file that someone committed after that moment. Watch counts a generated page as deleted only when it is really gone; when it cannot read the page, it leaves the page for the next run.
- Codex round 30: a robot skips every file touched by any commit made since it started, even one that was committed and then undone, and commits nothing if the last commit was rewritten. A generated page counts as deleted only when the system says it does not exist; a page watch cannot read at the start of a run is left out of that run instead of stopping it.
- Codex round 31: the robot also counts commits that a merge could hide from a simple history read, and a link to a missing file at the start of a watch run is left out of that run instead of being taken as an absent page.
- Known limits (no lock that sessions also take exists, so these stay): a session save made to a page while the tidy model is working on that same page counts as part of the model's edit: a good run commits it, a failed run puts it back (the text it replaced is kept in `.brain/backups/tidy-putback/` and named in the log); closing this needs the model to run in a separate copy of the base; a save that lands in the split second between a robot's last read and its write can be overwritten by that write; a generated page edited by hand during a watch run, before watch notices the change, can be committed with it; the index list takes page titles from the files on disk, so an unsaved title change can show in a committed index line. A page held for a session also holds the filing records that name it and the other pages filed in the same runs: they stay on disk, uncommitted, until a person or session commits them (nothing is lost).
- Tests: the leak guard skips a session's message log (a hook rewrites it during a run; an old message quoted a test folder name).

## v1.8.24 - 2026-12-11
- tidy never erases another session's work. When a tidy run fails its checks, it puts back ONLY the pages it wrote (its page; for the inbox page, the pages whose `sources:` newly cite its raw files) and brings back its page if the harness deleted it. Before, it rewrote every wiki page to its snapshot and deleted every page created during the run, so another session's edit vanished silently. What it replaces is kept in `.brain/backups/tidy-putback/<time>/`, named in one `progress/agents.log` line.
- tidy and watch commit only their own files (`commit_only`): exact files, never a file already changed before their run or staged by a session, built in a private git index (the shared index is never reset), HEAD moved only if nobody moved it; file names taken literally. tidy's pages commit all or none; a filed page and its bookkeeping too. Before, one tidy commit swept in 127 files of other sessions' work.
- watch filing applies its lines on the page text read again right before writing, so a session's save in between is kept.
- Tests: every temp dir of a test run lives in one folder (`~/.cache/work-tmp/skeleton-tests` when present), removed at exit, on SIGTERM/SIGHUP/SIGINT, and by the next run when its process is gone.
- The vault page `wiki/secrets.md` is rewritten only after keeping a copy of any hand edit in `.brain/backups/tidy-putback/` (named in `progress/agents.log`); test runs use a per-user temp folder when `~/.cache/work-tmp` is missing.
- watch makes no commit when the only change in `.brain/collector.json` is its runs list (the per-run log); the real collector state (hashes) is still committed with the next real change. Before: about 200 empty "watch: auto-connect" / "watch: generated pages" commits in 12 hours.
- `projects prune --merged` (and doctor's merged-worktree hint) also keeps a worktree named in a claims file listed in `.brain/layout.json` `claims_files` (a JSON list of `{"worktree": PATH}`, e.g. a work board's notes). A missing, empty or unreadable claims file or layout keeps every worktree.

## v1.8.23 - 2026-12-11
- A vault entry marked `"fake": true` is skipped only when the file there really is a vault-gate fake, judged by its content: a regular file up to 64 KiB (never a link, pipe or device) that is either a codex `auth.json` as the gate writes it (only its known keys, `tokens.access_token` and `tokens.id_token` end with `.fake`, `refresh_token` has the shape of the gate's own `vgrt.<id>.<issued>.<mac>` (only the gate can check its signature) or ends with `.fake`, no API key, no repeated key) or a text file whose every value contains `FAKE`. If a login wrote a REAL secret over the fake (anywhere in the base, `apps/` too), `doctor` reports an ERROR ("REAL value at fake=true path ...: move it out and rotate") and `revault` leaves it alone (never copies it over the vault). Before, the flag alone hid it.

## v1.8.22 - 2026-12-11
- Claude Code's auto-memory notes (`engines/claude*/projects/*/memory/*.md`) are now kept in the base's git (git only, never Syncthing; the pre-commit guard reads them first). The rest of `projects/` (session logs) stays out, and a secret-looking file name (`*credentials*`, `*.token`, ...) still wins. `check` and `doctor` accept these notes.
- `projects scan` no longer registers a linked worktree placed in `projects/` (for example a team's `<repo>-rv-7`) as a project of its own: its main repo lists it under `worktrees`.
- `projects.json` can list folders kept on purpose without git under `"local_only": {"name": "why"}`. `projects scan` shows them, and names any other `projects/` folder that has no git and is not listed.
- A vault entry marked `"fake": true` in `.brain/backups/vault.json` (a vault-gate switch put a fake plain file there on purpose; the real secret lives in the gate) is skipped by `engine revault`, `watch` and `doctor`: the fake is never copied over the real vault file.
- watch no longer commits "watch: auto-connect" when nothing real was connected: the standing size WARNING and the Hermes skills note, printed on every run, are no news (the base was growing by a run-log commit every few minutes).
- The daily backup prune now also cleans old `.brain/backups/connect-*` folders (older than your backups_days setting; the newest 3 always stay).
- wiki/secrets.md has a fourth column "expires" (the date you record with `brain.py vault expires PATH YYYY-MM-DD`, `--clear` removes it; "not recorded" otherwise). Only the date is stored, never the secret.

## v1.8.21 - 2026-12-11

- The Python 3.12/3.13 fix of 1.8.19 is now local to `brain.py`. Before, importing `brain.py` changed
  `pathlib.Path.exists()`, `is_dir()`, `is_file()` and the other `is_*` checks for the WHOLE program (every test and
  tool that imported it). Now `brain.py` uses its own Path class: its paths answer False under a folder it may not
  read (as Python 3.14 does), and everyone else's `pathlib.Path` stays as Python made it.
- New tests: importing `brain.py` leaves `pathlib.Path` unchanged; brain's own paths answer False under a mode-000
  folder. CI runs them on Python 3.12 and 3.14.

## v1.8.20 - 2026-12-11

- `lint` skips a superseded or archived page in its two page checks. A page whose frontmatter `status` is
  `superseded` or `archived` gives no "duplicate facts on A and B" warning and no "over 30 KB: split it" warning.
  A frozen old copy (for example a personal course copy superseded by the live course page) is history, not a live
  fact, so it no longer gives false warnings. Every other check stays as it was; a live page warns as before.
- The size check also skips a page whose frontmatter has a non-empty `size_ok:` reason (for example
  `size_ok: PDF source, built as one document`). An empty `size_ok:` still warns.
- `consolidate` and the weekly tidy list still see superseded/archived pages (only lint skips them).

## v1.8.19 - 2026-12-11

- Python 3.12 fix: `brain.py` has a small `Path.exists` / `is_dir` shim at the top, so the tools run on Python 3.12
  (with a test). Also, a CI `tests` workflow now runs the whole suite on every pull request and on main.

## v1.8.18 - 2026-12-10

- `watch` vaults a NEW secret file in a tool's folder, with no human step. Before, it only put back a vault link the
  tool had replaced (`revault`); a new file such as Hermes' `.env.bak-<time>`, written on each update, stayed in the
  base until someone ran `doctor` and `engine vault`. Each pass now vaults every real secret file in a non-mirror
  `engines/<tool>/` folder that `doctor` would call an ERROR: doctor and watch share one finder (`vault_found`), so
  they never disagree. One file at a time: copied into the vault, then a link put in its place in one rename (the
  path is never missing); the exact git and Syncthing deny lines are written like `engine vault`; one log line per
  file (`vaulted: ... (new file, by watch)`, paths only). Mirror folders (engines.json `mirror` or a `MIRROR` file),
  links, files the vault registry already knows (`revault`'s job) and files written in the last 5 seconds are left.
  A secret in `data/` stays `vault add`'s. `doctor` now also leaves out a folder with a `MIRROR` file.

## v1.8.17 - 2026-12-10

- `check-public` can allow an old commit's history hit without a history rewrite. It now scans the history one commit
  at a time and names the commit of each hit. A repo-local `.check-public-allow` holds lines `<40-hex commit> <sha256
  of the exact hit line>` (hashes, so the file itself stays clean; `#` starts a note). check-public prints that line
  for each history hit. An allowance covers only that hit in that one commit: the same text in a new commit, any
  other hit, and anything in the files still fail. A line in another shape fails too; an unused line is reported.

## v1.8.16 - 2026-12-09

- `connect` gives Claude Code the base's skills. Claude Code reads skills only from `~/.claude/skills`
  (`$CLAUDE_CONFIG_DIR/skills`), and connect put none there (1.8.13 to 1.8.15), so a new Claude Code setup saw none
  of the base's skills. Each `BASE/skills/<name>` is now linked there like in the other tools' skills folders;
  `base-home` is generated there too. Disconnect removes only connect's links. A skill folder you made there yourself
  is kept.
- `products` (wiki/products.md) shows a product's release, not its block format. A kit or component `version` that is
  a plain number (Frugal-Bridge's rules-block format "6") is shown as `format 6` when no record names a release; a
  component's `release` (The Mothership 1.2.36 records it) wins. A commit that is not a hash (a local copy) is shown in
  full instead of cut to 7 letters.

## v1.8.15 - 2026-12-09

- `lint` runs the base's own checks. `.brain/layout.json` may hold `lint_checks`: a list of commands (no shell, run in
  the base folder, 120 s at most). A command that exits non-zero adds one lint error per output line, prefixed
  `lint_checks: `; with no output, `lint_checks: <cmd>: exit N`. A command that cannot start adds one error naming it.
  Example: a base with a copy registry runs `python3 ops/sync_copies.py --check --quiet` and `lint` fails when a copy drifts.
- `connect` links the base's skills instead of copying them. Each `BASE/skills/<name>` becomes a link (`<tool skills
  folder>/<name>` -> the base's folder) in each tool's skills folder, so the copies no longer differ from their source and
  big files are reachable. A copy connect made before is archived and replaced by the link; a folder with your own files
  is kept and said so. Disconnect removes only connect's links. A skill removed from the base loses its link on the next
  connect. `base-home` is still generated by connect (unless the base has `skills/base-home`, then it is linked too).
  Hermes `external_dirs` is unchanged.
- Tests leave no trace: the whole suite runs with HOME in a temp folder and every tool home and XDG variable unset,
  also for tests that run brain.py inside the test process (a 1.8.13 test wrote `base-x` into the real
  `~/.agents/skills`). At the end of the run the suite fails when any file in the real tool homes changed during the
  run names a test folder (`skb-...`) or a fixture folder appeared there.

## v1.8.14 - 2026-12-09

- `recall-hook` also works for Codex and Hermes: `recall-hook --tool codex` (its `apply_patch` edits: every file the
  patch names) and `recall-hook --tool hermes` (its `write_file` and `patch` calls). Claude Code is unchanged.
- At most 3 files are shown per edit, 5 lines in all. Same facts-only notice; once per session and file; never blocks.
- `connect` adds the Codex hook to `~/.codex/hooks.json` (once; Codex asks you to trust it once). `disconnect` removes
  only that entry.
- `recall-hook --tool hermes` has NO EFFECT today: Hermes' `pre_tool_call` ignores the `context` key the hook prints.
  Hermes is NOT installed by `connect` (its shell hooks need consent first).

## v1.8.13 - 2026-12-09

- `recall` reads Claude Code subagent sessions too (their transcripts under a session's `subagents/` folder). They are
  labelled `claude-code-sub`, show their parent session, and their first message is shown as the brief. `--no-sub`
  hides them.
- `recall` reads Hermes sessions from its `state.db` (read-only): the asked text, the files written by its
  `write_file` and `patch` calls that succeeded (the paths the result reports; a patch body's file headers too),
  the PRs and the last message. A renamed Hermes session shows its new title. A Hermes
  profile home (HERMES_HOME pointing at a profile) still finds the main db and every profile's db, each once. Hermes ids look like `hermes:<profile>:<session>`.
- New hook `brain.py recall-hook`: before Claude Code edits a file, it adds one line with the date, tool, short id and
  file count of other sessions that changed that file, plus a `details:` line for `recall --id`. It never shows past
  session text (titles, summaries), reads the recall cache only, shows each session and file once, never blocks and
  never fails. `connect` installs it on the PreToolUse event (Edit, Write, MultiEdit,
  NotebookEdit); disconnect removes it.
- The daily sessions page refresh also refreshes the recall cache.
- The MCP behaviour text names `recall` in its Tools line and has one rule line for past sessions.
- The recall cache format is now version 3, so an old cache is rebuilt once.
- `connect` gives the same skill folders from any environment: a tool found only in its own pre-set folder in the base
  (e.g. Gemini through GEMINI_CLI_HOME) stays pre-set (before, Codex skills moved between ~/.agents/skills and
  $CODEX_HOME/skills on every run).
- `connect` and the watcher fill in engines variables from engines.json that their own environment lacks (except a
  pre-set tool now at its usual home place), so a watcher started before an env change decides like a new shell.
- `doctor` and the watcher warn (report only, never delete) when Codex's own skills folder ($CODEX_HOME/skills or
  engines/codex/skills) holds anything besides `.system` while `~/.agents/skills` holds skills, or when one skill name
  is in both places (Codex reads both and would list it twice). The watch output key is `codex-skills`.

## v1.8.12 - 2026-12-09

- New `recall` command: what past sessions (Claude Code, Codex) asked, changed and ended with, read from their own
  transcripts. Plain index lines first, newest first; `recall --id ID` for one session; `recall --file PATH` for the
  sessions that changed one file; `--days`, `--cwd` and `--limit` narrow the list.
- The same lookup is an MCP tool `recall` (read-only), so an agent can ask without reading whole transcripts.
- A small cache in `.brain/recall.json` keeps each transcript's summary. Only a file whose size or time changed is
  read again. A broken cache is rebuilt; a read-only base still prints the results.
- Agent hand-back messages ("Another Claude session sent a message") are no longer counted as your messages.
- 0 tokens: no AI, no network. Transcripts are never copied into a wiki page, and secrets are removed from every line.

- Secrets: a whole private key (`-----BEGIN ... PRIVATE KEY-----` to its END line, or to the end of the text when cut)
  is removed from every printed or saved text, not only its first line.
- `.brain/recall.json` (the recall cache) is git-ignored; new bases get it, and existing bases get it on the next init.
- `recall --file` finds every file a session changed, not only the first 200; `recall --id` still lists the first 200.
- `recall` counts an edit only when its result came back without an error.
- `recall` shows a session's closing recap only when no message from you came after it.
- A broken cache entry is rebuilt, not trusted. The cache format is now version 2, so an old cache is rebuilt once.

## v1.8.11 - 2026-12-07

- Hermes profiles get the base MCP server too: each `~/.hermes/profiles/<name>/config.yaml` gets its own entry with
  `--tool hermes-<name>`, and a profile made later gets it on the next connect or watch run. `doctor` warns, one line
  per profile, when a profile has no entry.
- `mcp --tool hermes-<name>` is accepted (`whoami` shows it); a bad id such as `hermes-` is refused.
- A profile copied from the main config (its entry says `--tool hermes`) gets its own id on the next connect; a profile
  whose config.yaml is a link to another file is skipped; doctor also warns when a profile's entry has the wrong id.

## v1.8.10 - 2026-12-07

- Re-connect replaces the MCP entry that an older release wrote in a YAML config (Hermes, Goose) with the new one
  (with `--tool`), instead of adding a second line with the same name (YAML then kept the old one). A base that 1.8.9
  already doubled is cleaned: the old line goes. An entry with the same name but other settings is left alone and
  `connect` asks to fix it by hand.
- `wiki/index.md` shows a page's summary instead of its title (the index stayed about half as big as title + summary).
- Lint no longer says "split it" for pages the program rebuilds (index, sessions, glossary...): nobody splits them by hand.
- The pages a new base starts with (`wiki/me/`) carry a summary, so a fresh base has no summary warning.

## v1.8.9 - 2026-12-07

Ideas from the biggest shared-memory projects on GitHub (mem0, Letta, Graphiti, OpenViking, claude-obsidian, sage-wiki,
ECC, caura and others). Old facts are marked, never deleted; agents choose pages from one-line summaries; any tool
learns the rules from the MCP server. Nothing is moved or deleted by these checks.
- Any wiki page may carry `status:` (active by default, `superseded`, `archived`, and the project/decision values),
  `superseded_by: [[page]]` and `valid_until: YYYY-MM-DD`. Lint: a superseded page with no successor, a successor that
  is not a page (error), a chain of superseded pages (names the current one), a passed `valid_until`, `hot.md` linking
  an old page. A bad status outside projects/decisions only warns.
- `summary:` one line per page: lint warns once for pages without it (and over 200 characters); `wiki/index.md` and the
  MCP `list_pages` and `search` show it. Templates carry it.
- `consolidate`: proposals only (pages sharing sentences, pages not updated for `stale_days` (layout.json, 180), links
  to a superseded page, passed `valid_until`). The weekly review has the same list under "Tidy candidates".
- MCP server: a 30+ line behaviour text in its instructions; `--tool <id>` set by `connect` for each tool and stamped
  on every saved note (`tool:` in the note header); new `whoami` tool. `brain.py instructions` prints the same text.
- `plan-gate` hook also stops a new wiki page with no frontmatter (title, updated, scope) or in a new top-level wiki
  folder (clients, people, projects, decisions, sops, weekly are made by their first page). Fail-open.
- Weekly review: "Rule files changed this week" lists commits touching AGENTS.md, agents/, skills/.
- New skill `base-connect`: how a new AI tool connects itself to the base.
- A tool that reuses another tool's MCP config (Grok or Devin importing Claude's) reports that tool's id in `whoami`.

## v1.8.8 - 2026-12-06

Fixes after an outside review of 1.8.7. The new checks still only warn; nothing is moved or deleted.
- `plans_keep` now only silences the structure warnings. A file kept there still shows in `wiki/plans.md` and `plans`,
  so a handoff with pending work is never hidden.
- A plan whose `status:` is not one of `todo`, `doing`, `waiting`, `done`, `dropped` gets a warning in `doctor`.
- A file in `plans/` that is not Markdown gets an info line (except `README` and what `plans_keep` lists).
- A `wiki/` folder counts as named only when the map page lists it as a folder (`wiki/name/`, `` `name/` `` or a list
  or table line starting with `name/`), not when the word appears anywhere.
- With `tasks_home: external`, an open card dated on the `tasks_home_since` day also counts as an error, unless a line
  of its body starts with `Moved to `.
- `connect` now lists the paths of the skill files it could not copy (binary or over 2 MB), up to 10.

## v1.8.7 - 2026-12-06

One fact, one page, and guards that keep the folders tidy. All new checks only warn; nothing is moved or deleted.
- The rules `connect` writes into each tool's rules file now say two more things: one fact = one page (search the base
  first; if a page holds the fact, update it and link to it), and facts go to the base first (a tool memory keeps only
  a short copy that names the home page).
- The AGENTS.md "Board" section says it applies unless `.brain/layout.json` sets `tasks_home: external`. The rules
  block is now version 3 (`update` replaces the old block).
- `lint` and `doctor` warn when a top file in `plans/` is not a plan (no `status:` and no `## NOW`), and when the
  `how-this-base-works.md` page has lost its `base-guide` markers. `doctor` also hints at a `plans/` folder that matches
  no plan, and at a new `wiki/` folder the map page does not name.
- New optional lists in `.brain/layout.json`: `plans_keep` (files or folders in `plans/` kept on purpose, for example a
  weekly prompt) and `wiki_dirs` (wiki folders kept on purpose).
- `raw/`, `wiki/` and `agents/` may now hold a `README.md`: the checks skip it.
- `templates/README.md` and `tools/README.md` ship with the product, so `update` does not treat them as foreign.
- The folder list on the map page no longer calls `sources/` "raw material saved for later" (originals live in `raw/`).

## v1.8.6 - 2026-12-06

Fixes after an outside review of 1.8.5.
- `review` no longer writes to `wiki/log.md` (only `progress/agents.log` is the change log; `wiki/log.md` stays as the
  history of old bases).
- `connect` copies a skill folder without `.venv`, `venv`, `node_modules`, `__pycache__`, `.git`, `.pytest_cache` or
  any folder starting with a dot. Files it cannot copy (binary, not UTF-8, or over 2 MB) are counted and said once:
  "N file(s) not copied (binary or over 2 MB)".
- New optional setting in `.brain/layout.json`: `"tasks_home": "external"` (this base keeps its tasks outside `board/`)
  with `"tasks_home_since": "YYYY-MM-DD"`. Then `lint` reports an error for a board card updated after that date with
  status todo, doing or waiting, and the Frugal-Bridge USER.md import prints its review items in the connect output
  instead of creating a board card. Without the setting nothing changes.
- `review`: an old `wiki/me` page counts as seen (the weekly rotation moves on) only when its review finished ok. A
  failed run tries the same page again next week.

## v1.8.5 - 2026-12-06

One home for each kind of information, one page for each fact.
- The base's `AGENTS.md` block (now v2, so installs update it) has a short rule: a project's status lives in
  `wiki/projects`, facts about you in `wiki/me`, decisions in `wiki/decisions`, plans in `plans/`, the change log in
  `progress/agents.log`, tasks in `board/` (optional). A fact lives on one page; other pages link it with `[[page]]`;
  when a fact changes, search for its old value and fix or link every copy.
- `progress/agents.log` is the one change log. "New page" now says to log there. `wiki/log.md` is still created, but
  only as the history of older bases. The MCP `recent` tool shows the last lines of `progress/agents.log` (of
  `wiki/log.md` when there is no agents.log).
- `lint` warns (not an error) when the same sentence of 12+ words is on two or more wiki pages. Quote lines, code blocks,
  frontmatter, generated pages, `wiki/log.md`, `wiki/sessions.md` and `wiki/index.md` are skipped. It prints at most 20 pairs and the count.
- `review` also checks up to 2 of the oldest `wiki/me` pages (not updated for over 21 days), a different pair each week
  (state in `.brain/review.json`); `--max` still limits the total.
- `connect` for tools without symlinks copies the whole skill folder (scripts, assets), not only `SKILL.md`; files over
  2 MB and `.git` are left out.

## v1.8.4 - 2026-12-03

- `search --transcripts QUERY [--days N]` searches the AI tools' own transcripts (Claude Code, Codex) read-only: nothing
  is copied or indexed, secrets are redacted, hits print with date, tool, role and file.
- Memory notes: new `templates/memory-note.md` (checked, confidence: confirmed | not confirmed); the base's AGENTS.md
  rule says every saved fact states how it was checked.
- `review` (weekly, Sunday 04:20 timer): recent `wiki/me` and `wiki/projects` pages are compared with what you said in
  your transcripts; corrections are kept with their date, and a change is kept only when code checks pass.

## v1.8.3 - 2026-12-03

- Plans: a project's own `PLAN.md` / `PROGRESS.md` with no status line (often another kit's format) gets its status
  from the file date (changed in the last 7 days = doing, else waiting); the register marks it "(from the file
  date)" and doctor no longer warns about it. A `# NOW` heading (level 1, as Frugal-Bridge writes it) counts as the
  NOW block.
- Doctor's unknown-top-folder check knows every folder the kit itself names (runs, private, scratch, apps,
  sources, ...) and the owner's own list in `.brain/layout.json` (`extra_top`, each with a reason).

## v1.8.2 - 2026-12-03

- The size check of Hermes rules files reads `context_file_max_chars` from the `config.yaml` next to each SOUL.md
  (main home and each profile): Hermes uses that limit when it is set, so no false "cut at 20,000" warning.

## v1.8.1 - 2026-12-03

- `init` upgrades a `tools/brain.py` that is an older release of the program copied in by hand (its hash was never
  recorded, so it looked like your edit and was kept). The old copy goes to `.brain/backups/brain.py.<release>.<time>`.
  A brain.py of the same or a newer release with your edits is still kept.

## v1.8.0 - 2026-12-02
Every piece of work has one plan, and its state is visible and kept current.
- New `templates/plan.md`: frontmatter (status todo|doing|waiting|done|dropped, owner, project, started, updated,
  done_when), a `## NOW` block (Done / In progress / Next / Left / Needs the owner), `## Steps`, `## Log`.
- `brain.py plans` writes `wiki/plans.md` (generated): open plans from `plans/*.md` and `projects/<p>/PLAN.md`
  (else PROGRESS.md) with status, owner, Left count and Needs, then counts of done. `--print` prints it.
- `brain.py plans --close PATH` refuses while the NOW "Left" line lists items; else marks the plan done and moves
  `plans/X.md` to `plans/done/`.
- Doctor: plans with no status, `doing` plans not updated for 7 days, `done` plans with Left items, done plans still
  at the top of `plans/`, a `hot.md` over 15 lines, active code projects with no plan, unknown top folders.
- `brain.py plan-gate`: a Claude Code PreToolUse hook command that denies Write/Edit in `projects/<p>/` while `<p>`
  has no PLAN.md or PROGRESS.md. Silent in every other case, including bad input.
- MCP server: new read-only tools `now` (hot.md), `me` (wiki/me pages) and `plans` (the register, built live).

## v1.7.9 - 2026-11-17
Three small fixes from live use.
- Doctor's vault scan skips installed team release copies (`team/release`), so they are not reported as vault candidates.
- Sessions: a Codex session whose prompt is the harness boilerplate gets the task text as its title.
- Sessions: a reviewer prompt gets the title "role · task #N title".

## v1.7.8 - 2026-11-15
Two live bugs after 1.7.7: a pin lost its guard after an update, and a tool's runtime file was reported as a secret.
- The ~/.claude link for Claude Code is kept on purpose. The Claude desktop app's SSH remote uploads its server binary
  to ~/.claude and ignores CLAUDE_CONFIG_DIR, so the old path must stay a link. The tools table gives claude-code a
  `keep_link` reason: doctor reports the link as OK ("kept on purpose"), not as a link where a setting exists, and
  `engine pin claude-code` refuses with that reason unless `--force` (the desktop SSH remote then fails).
- Pins keep their guard. Adopt (`engine adopt`, `--path`, the default-place adopt that connect and watch run for a
  new tool) and the link mover refuse a pinned old path, and so does a folder that is a guard: nothing changes and the
  message says to undo the pin first. Watch no longer takes a guard for a new AI folder. A test runs init, connect,
  connect --watch and a watcher pass on a pinned home and checks the guards stay; without the tool's variable,
  connect stops with a traceback at its first write into the guarded ~/.claude (the guard stays).
- A tool's runtime folder (`remote/run/`, Claude Code's Remote Control `daemon.token`) is not a vault candidate:
  doctor no longer reports it. Git and Syncthing already left it out (`engine_rule` denies it); a test checks that.

## v1.7.7 - 2026-11-15
From the general review of a live base. Doctor gained checks (each a WARN with its fix), generated pages gained two.
- Lint (error) and doctor (WARN): a `.md` file at the base root named like a wiki page shadows it (Obsidian makes
  such an empty note when a link is clicked before its page exists). Empty: delete it; else merge it.
- `brain.py products` writes `wiki/products.md`: each product, the release installed here, its source commit and
  where it lives (from `.kits.json`, the installer's record and the repos in `projects/`). `brain.py server` writes
  `wiki/server.md`, "what runs here": user services and timers (state, enabled, what each does), listening ports,
  tmux sessions. Names and states only, never arguments or values; only on a machine with user units. Watch keeps
  both current; a page made by the daily run is added to the index at once.
- Doctor, for each folder in `projects/`: not on its default branch, behind origin (as of the last fetch, no
  network), commits that exist only on this disk, no remote, no git, an empty folder, a loose file.
- Doctor: `projects.json` entries whose folder is gone, and worktrees whose branch is merged into origin's default
  branch. New `projects prune --merged` removes those worktrees and their branches, never one that
  `progress/claims.md` lists, that has uncommitted changes or that a program works in; `projects prune --gone` drops
  the gone entries. Both take `--dry-run`.
- Adopt and pin re-point the links inside the tool folder that still name its old home (`engine relink [NAME]` does
  it for a base adopted earlier). Doctor lists dead links inside `engines/` (4 levels down, lock links left out).
- `wiki/sessions.md`: a Codex session takes its date from the start time in its file name (not the file time, which
  a copy changes) and its title from the first thing the user wrote (the rules block and the environment block a tool
  puts in front are skipped). Hermes sessions are listed from its `state.db` (read-only).
- `wiki/memories.md`: a Claude Code memory kept in two project folders is one line that names both.
- A memory deleted in its tool takes its filed lines away (`## Collected` and `## Conflicts` only, never prose): its
  origin is gone from a store that was read in this run and no memory with the same text exists elsewhere. The raw
  copy stays. An empty or unreadable store removes nothing.
- `status:` on project and decision pages: `waiting` and `paused` join `active`, `superseded`, `done` (lint accepts
  them). The dashboard lists "Waiting on the owner" (cards with status `waiting`, and
  the owner's own cards that are not done) and the projects by status as plain text, and links products and server.
- An upgrade clears the `stuck` marks of tidy: a page that failed its checks is tried again.
- Doctor: files tracked in git although `.gitignore` ignores them, with the `git rm --cached` line.
- Doctor: `.env` files of a project that its own git does not track, and config backups whose text holds a key, in
  `projects/` and `backups/`. `vault add` takes them like any other file (it refuses a file the project's git
  tracks). A file moved into the vault gets an owner-only mode there (undo gives the old mode back); doctor warns
  about vault files others could read.
- The owner guide names only what a new base has; a generated block lists the generated pages and extra folders
  that exist, as links. The `hot.md` template holds two markers: once they exist, the dashboard, the sessions list
  and the newest weekly review are linked there. A `hot.md` without the markers is never touched. An untouched guide
  or `hot.md` is still upgraded by init and removed by uninstall.
- The installed README links only files an installed base has. Doctor: a `.brain/outside.json` line that allows a
  path that is gone; an INFO for an empty `apps/`, `private/`, `wiki/daily/`, `data/`, `runs/`, `scratch/`.
- AGENTS.md block: a "Parallel sessions" section (claims file, own worktree, rebase, keep both sides).

## v1.7.6 - 2026-11-15
- `engine pin-units` removes EVERY link in ~/.config/systemd/user whose target is in ops/systemd, whoever made it
  (an older installer's links too: hermes, syncthing, backup, push, ci-dispatch units). Enable links (*.wants,
  *.requires) of those units are re-pointed at the unit file first. Links elsewhere (masks to /dev/null, package
  units) are never touched. The removed names are recorded; `pin-units --undo` puts those links back.
- `engine pin-units --workdir`: a service in ops/systemd without WorkingDirectory= gets `WorkingDirectory=<base>`
  under [Service]; its file is copied to .brain/backups first. An existing WorkingDirectory= is never changed.
- Doctor's "no WorkingDirectory" WARN skips masked units (links to /dev/null) and units outside
  ~/.config/systemd/user and ops/systemd. For a unit in ops/systemd the hint is `pin-units --workdir`; a team-* unit's
  hint also says its installer drops the line again.

## v1.7.5 - 2026-11-14
- Start in the base: connect writes a marked block into ~/.profile and ~/.bashrc. In an interactive shell that
  starts in $HOME it `cd`s into the base; other shells (scripts, `ssh host cmd`, a shell started elsewhere) are not
  touched. Off with `connect --no-start-in-base` (on again: `connect --start-in-base`); disconnect removes the block.
- Units: `engine pin-units` also takes the units connect wrote (watch, collect, tidy): their links in
  ~/.config/systemd/user go, a real file moves into ops/systemd, and connect/watch write them there with no link
  once pinned. Doctor WARNs about a link or a real file of those units left in ~/.config/systemd/user.
- Units start in the base: connect's service units set `WorkingDirectory=` to the base. Doctor WARNs about every
  service in ops/systemd and ~/.config/systemd/user whose WorkingDirectory= is outside the base or missing (a user
  unit without one starts in the home folder); the fix is printed with it. Timers are not checked.
- Frugal-Bridge export on disconnect keeps the owner's lines: the lines the connect record holds (and their text)
  are written back into USER.md under their own heading, or into the blank form line of their label; an export is
  never only the blank form while the base knows lines.
- connect and disconnect refuse a tool home variable (CLAUDE_CONFIG_DIR, CODEX_HOME, HERMES_HOME, GEMINI_CLI_HOME,
  COPILOT_HOME, OPENCLAW_STATE_DIR, FRUGAL_HOME) that points outside the HOME they run for and outside the base,
  unless a dir recorded for that tool (--tool-dir, connect record, shared registry) covers it, or --tool-dir names
  that tool, or --allow-outside-home is given. FRUGAL_HOME is refused only when its global.json names another base.

## v1.7.4 - 2026-11-14
- tidy: watch-owned registry files (engines.json, projects.json, .kits.json, .mothership.json) rewritten during a page
  run are no conflict any more (was "changed engines.json": 2 of 3 runs failed).
- projects: a folder counts as a repo only when its own top level is the folder (an empty `.git` folder inside
  `projects/` fell through to the base's repo and was registered as `Codex`). `projects scan` and `projects move`
  refuse such folders; doctor flags projects.json entries that are not their own repo.
- Sync scope `notes` (default for new bases, `engine sync-scope notes|all`): Syncthing shares wiki/, hot.md, plans/,
  board/, progress/, agents/, templates/, maps/, sources/, raw/, research/ (crawl text left out). Code, data, scratch,
  runs, ops, engines/ and .brain/ stay here. `sync-all off` now means notes. Explicit engine shares still go.
- Backups: `backups/` and ~/skeleton-base-backups entries older than 30 days (`.brain/retention.json` "backups_days")
  are removed once a day by watch, logged to `.brain/prune.log`; the newest entry of each folder is kept; doctor
  shows the next prune.
- Owner guide `wiki/how-this-base-works.md` (added by init when missing, linked first from hot.md and the index).
- `sessions` (and watch, daily): `wiki/sessions.md`, one line per Claude Code / Codex session, newest first; titles
  from the first lines only, scrubbed.
- collect: `wiki/memories.md` (generated: what each tool remembers, names and one-line descriptions). Codex memories:
  the collector reads `memories_*.sqlite` correctly; the live store was empty (no rows yet), so nothing was missed.
- `ingest --baseline RAWDIR`: marks old raw files as known (lint stops warning).
- `weekly` (watch, Sunday from 07:00, once per ISO week): `wiki/weekly/YYYY-Www.md` with done, changed, waiting for
  the owner, next. `.brain/notify.json` {"command": [...]} gets title and text as JSON on stdin (no product-specific
  notifier).
- `dashboard`: `wiki/dashboard.md` with three Obsidian `.base` views (projects by status, decisions newest first,
  pages not updated in 30 days) and the goals copied from wiki/me/goals.md (never invented). Pages take `status:`
  (active | superseded | done; lint checks it), decisions take `supersedes:`.
- Glossary: the base's own terms are generated between markers in wiki/glossary.md; owner lines are kept.
- init no longer creates empty content folders (wiki/clients, wiki/people, raw/docs, ...); folder slots are not
  reported missing.
- lint: WARN on a wiki page over 30 KB and on a root README over 20 KB.
- The product README is now a short overview; the full reference moved to `docs/REFERENCE.md`.

## v1.7.3 - 2026-11-14
- `engine pin` (and `--undo`): a pinned path that is a FILE (`~/.claude.json`, a `.desktop` file) gets a folder guard
  (mode 000, one marker file inside) instead of the 0-byte file: rename(2) cannot put a file over a folder, and rmdir
  fails on the marker. Folder paths (`~/.claude`, `~/.config/Claude`) keep the 0-byte file. Re-running `engine pin`
  upgrades an old 0-byte guard of a file path; undo removes either kind.
- doctor: either guard kind is the guard of a pinned path; a real file at a pinned file path is still an ERROR.
- Syncthing start-up drop-in: doctor finds it in `<base>/ops/systemd/syncthing.service.d/` and in every
  SYSTEMD_UNIT_PATH folder; `engine sync-all on` writes it into `ops/systemd` once the units are pinned there.

## v1.7.2 - 2026-11-14
- Pointer block (every tool's global rules, `connect`): a "New projects and files" section. New projects, code and
  documents go in `<base>/projects/<short-name>/`, not in ~ or another folder; temporary files go in the tool's
  scratch folder. Existing blocks are refreshed by the next `connect` (no version bump: the block is found by its
  start marker whatever its version).

## v1.7.1 - 2026-11-14
- `engine pin`: a link whose first hop is `engines/<tool>/...` counts as the tool's link even when that file is itself
  a vault link (`~/.claude.json` -> `engines/claude/.claude.json` -> vault); it was refused as "a real file".
- doctor: the guard file at a pinned folder of an adopt row (e.g. `~/.config/Codex` after `engine pin codex-desktop`)
  is not reported OUTSIDE with the adopt hint any more.

## v1.7.0 - 2026-11-14
No links at old paths: every program is told the new place, and the old path holds the guard file (0 bytes, mode
000), so a launcher we do not know of fails loudly instead of making a new empty folder. Doctor: a missing guard, a
link or a real folder at a pinned path is an ERROR with the fix (a program that still tries the old path cannot be
seen from here).
- **Claude Code** (`engine pin claude-code`, from 1.6.9): CLAUDE_CONFIG_DIR in the marked blocks of
  `~/.config/environment.d/60-base-engines.conf` (user units and GUI sessions), `~/.profile` and `~/.bashrc`;
  `~/.claude` and `~/.claude.json` become guard files. Undo: `engine pin --undo claude-code`.
- **Electron apps** (`engine pin claude-desktop`, `engine pin codex-desktop`): `--user-data-dir=<base>/engines/<id>`
  wherever we can find what starts them: a user `.desktop` override in `~/.local/share/applications` of each system
  `.desktop` file whose Exec starts the app (`$XDG_DATA_DIRS`; a copy with only the Exec lines changed, actions and
  URL-scheme handlers included), a wrapper `~/.local/bin/<program>` (earlier on PATH) that runs the real program with
  the flag, and the app's `~/.config/autostart` entries. Then `~/.config/<App>` becomes the guard. watch refreshes an
  override when a package update changes the system file (or the app rewrites its own user copy, as the Claude app
  does with `X-Claude-Generated`). Undo puts every file back and the link. The app must honour `--user-data-dir`
  (Chromium's switch; check once by starting it: the guard makes a failure loud). hermes-desktop is started by
  `hermes desktop`, which passes no flag we know of: its link stays (no setting known).
- **Units** (`engine pin-units [--undo]`): units live in `ops/systemd`; the user manager is told the place by
  `Environment="SYSTEMD_UNIT_PATH=<base>/ops/systemd:"` in `/etc/systemd/system/user@.service.d/skeleton-base-units.conf`
  (the trailing ':' keeps the default search path: systemd.unit(5), "Unit File Load Path"). It cannot write /etc:
  it prints the one-time sudo commands and the restart step (log out of every session, or restart the
  user manager unit `user@<uid>`), and removes the links in `~/.config/systemd/user` only once `systemctl --user show -p
  UnitPath` lists ops/systemd. Enable links (`*.wants`, `*.requires`) that pointed at a removed link are pointed at
  the unit file in ops/systemd (`systemctl enable` links a unit found on the search path to that file:
  systemctl(1), "enable"). An installer that writes a unit there again: doctor ERROR, watch moves it into
  ops/systemd (no link).
- **Born in the base**: connect pre-sets each tool's own variable (one that moves that tool alone: CLAUDE_CONFIG_DIR,
  CODEX_HOME, HERMES_HOME, OPENCLAW_STATE_DIR, COPILOT_HOME, GEMINI_CLI_HOME; never XDG_*) to `<base>/engines/<tool>`
  in the same env blocks when the tool is not installed and nothing is at its default place, so its first run makes
  its folder in the base; no empty folder is made; doctor says nothing about a pre-set variable; `engine adopt` or
  watch records it as adopted once it exists. Qwen, Kilo, Goose and opencode have no variable of their own (XDG only).
- **New AI folders are adopted by watch**: an AI-looking folder (rules or memory) that appears in `~`, `~/.config`,
  `~/.local/share` or `~/.local/state` after the first run moves into `engines/<name>` when no program uses it (else
  on a later run); no setting is known for it, so its link stays and is reported; it is listed in
  `.brain/learned-tools.json`. disconnect gives these folders back. Folders without AI signals are never moved
  (doctor lists them as unclassified).
- **The only links allowed** (no setting known to tell the program the new place): `~/.config/Hermes`
  (hermes-desktop), `~/.google_workspace_mcp`, `~/.cua-driver`, `~/.config/browser-harness`, `~/.config/hcli`
  (XDG_CONFIG_HOME only), `~/.ida-mcp`, `~/.local/share/fastmcp` (FASTMCP_HOME exists but no MCP server entry here
  launches fastmcp to set it in), the ntfy folders until their unit and server.yml are changed by hand, folders watch
  adopted by itself. `~/.agents/skills` while a tool reads only it.

## v1.6.9 - 2026-11-13
- **Secrets in Chromium/Electron sub-profiles**: a profile row (claude-desktop, codex-desktop, hermes-desktop:
  `profiles` in the row) and any folder adopted by a link get the Chromium login names at ANY depth, so `Default/`,
  `Profile N/` and `Partitions/*/` are covered, not only the top: Cookies, Cookies-journal, Login Data*, Web Data*,
  Account Web Data*, Trust Tokens* (files) and Local Storage/, Session Storage/, IndexedDB/, WebStorage/ (each one
  link). `engine vault` moves them and doctor's secret scan reports each one not yet vaulted as an ERROR (1.6.8 saw
  only the top: `engine adopt codex-desktop` found nothing to vault).
- Their caches are heavy in every profile too: Cache, Code Cache, GPUCache, Dawn*Cache, Service Worker (CacheStorage),
  blob_storage, Shared Dictionary, shader caches: `/engines/<id>/**/<name>` lines in the generated .gitignore and
  .stignore blocks, never walked by the vault. claude-desktop keeps its profile at the top (re-checked: no
  sub-profile), so it changes only by these any-depth lines.
- **Skills in each tool's own folder**: connect writes the base's skills into each installed tool's own skills
  folder (Codex: `$CODEX_HOME/skills`, verified in the Codex binary; Hermes: `$HERMES_HOME/skills/skeleton-base/`, its
  category layout) and into `~/.agents/skills` only while an installed tool reads skills from nowhere else. A tool
  that reads both (Codex reads `~/.agents/skills` and `$CODEX_HOME/skills`) then gets them only in `~/.agents/skills`:
  never twice. When no installed tool needs `~/.agents/skills`, connect's copies there go (archived first) and the
  link and `engines/agents-skills` go once nothing else is in it; files of other kits (Frugal-Bridge's frugal-*) or
  yours stay and are reported. Copies inside a tool's folder in the base are listed in the kit's `created` record.
  The Claude app syncs its skills to `~/.claude/skills/synced` (its own text says so), i.e. Claude Code's folder;
  the `synced/` in `~/.agents/skills` is an old copy that connect does not touch.
- **A link only where nothing else works**: doctor WARNs "a link where a setting exists" for a link into the base
  at the default place of a tool that has its own setting (Claude Code `~/.claude`, `~/.claude.json`, ...), with the
  fix `brain.py engine pin TOOL`; links for tools without a setting (the Claude app, ...) and unit links stay OK.
  `engine pin TOOL [--undo]` writes the variable where every launcher sees it (the marked blocks in
  `~/.config/environment.d/60-base-engines.conf` for user units and GUI sessions, `~/.profile`, `~/.bashrc`), then
  replaces each link by the guard file (0 bytes, mode 000, one rename); undo puts the links back. It refuses a real
  folder or file there (split brain).
- ntfy (`ntfy-config`, `ntfy-data`): no code here: rewriting `--config` in the unit and `cache-file`, `auth-file`,
  `attachment-cache-dir` in server.yml is specific to ntfy, so it is done by hand; the links stay until then.
- MCP folders, settings that move them (none is set by connect; their links stay):
  fastmcp: `FASTMCP_HOME` moves `~/.local/share/fastmcp` (fastmcp `settings.py`: env prefix `FASTMCP_`, `home =
  user_data_dir("fastmcp")`), to be set in the env of the MCP server that uses fastmcp (none found in the tools'
  MCP configs here). hcli: only `XDG_CONFIG_HOME` (moves every program; hcli `lib/config/__init__.py`:
  `user_config_dir("hcli", "hex-rays")`). browser-harness: `BH_RUNTIME_DIR`/`BH_TMP_DIR` move only its runtime/ and
  tmp/ (hermes-agent `tools/browser_harness_dirs.py`), not the folder. cua-driver, ida-mcp (`IDAUSR` moves only
  ~/.idapro, not verified), google-workspace-mcp: none found in code on this machine (not installed as packages;
  upstream docs not checked).
- doctor: a `.brain/outside.json` entry for a path (e.g. `{"path": "~/.cache/codex-runtimes", "reason": "cache"}`)
  also silences the "cache named after a product, over 50 MB" check for that path.

## v1.6.8 - 2026-11-13
- **`~/.agents/skills` moves whole into the base**, whatever it holds (connect's copies, other kits' skills such as
  Frugal-Bridge's, your own skills, the Claude app's `synced/`): connect moves it with the same mover and checks as
  `engine adopt` (`link_move`: refused when `engines/agents-skills` exists, when it is already a link, across
  filesystems or while a program uses it; a refusal is reported once and the folder stays as it is) and leaves a
  symlink. engines.json `agents-skills`: `mode: adopted`, `link: true`. The 1.6.6 rule "only when it holds nothing
  but connect's copies" and its per-file check are gone (one way).
- **disconnect / uninstall** move it back: `~/.agents/skills` is a real folder again with the same content (connect's
  own copies removed; a folder that was there before comes back even if empty). Every file it holds while in the
  base is listed with its hash in the kit's `created` record, so an installer's data guard knows it went home.
- `engines/agents-skills/synced/` (regenerated by the Claude app) is a heavy folder: never in git, Syncthing or the
  vault. Doctor's fix for a real folder that replaced the link: move what is new into `engines/agents-skills`, remove
  the folder, then `brain.py connect`.

- **Doctor full scan**: every entry of `~` (dotfiles too), `~/.config`, `~/.local/share`, `~/.local/state`,
  `~/.local/bin` (link targets), `~/.config/systemd/user` (real unit files and drop-ins, and Exec/EnvironmentFile/
  WorkingDirectory paths outside the base), `~/.cache` (a product-named cache over 50 MB, names from the built-in list plus outside.json "products";
  its size cached a day in `.brain/doctor-sizes.json`) and `~/Documents ~/Desktop ~/Downloads` (one level) is in the base, a link into it,
  or carries one STAYS reason id (os-system, program-install, cache, secret-store, vault, backups-outlive-base,
  installer-record, fixed-locator, guard-file, other-user, tool-state-at-xdg-path) from the built-in table or
  `.brain/outside.json` "allow" (now also `{"path": "~/x", "reason": "<id>"}`; a wrong id is a WARN). Anything else
  is OUTSIDE "unclassified" with the fix. `~/rea-engines` is program-install. Containers (`~/.cache`, `~/.config`,
  `~/.local`, Documents, Desktop, Downloads) are no longer allowed as one blob, by default or in outside.json.
- The scan judges a link by its own path, its first hop and its end: in the base or in the vault is in the base (a
  vault link such as `~/.claude.json` -> `engines/claude/.claude.json` -> vault, or a unit's EnvironmentFile that is a
  vault link). New reason id `app-config` (a non-AI program's own settings: uv, go, NuGet, turborepo, configstore,
  nextjs-nodejs, pnpm, containers, blender, hopper, Deskflow, obsidian, `.android`); os-system covers GNOME/desktop
  state (org.gnome.*, gsconnect, .gsd-*, tiling-assistant, ubuntu-insights, update-notifier, gnome-session*,
  user-session-migration, xorg, icc, backgrounds, orca, nano, `.local/share/pki`); installers in `~/Downloads`
  (*.deb, *.deb.N, *.AppImage, *.dmg, *.flatpak, *.tar.gz, *.tgz, *.zip, *.rpm) are program-install.
- The Syncthing start-up drop-in check accepts the drop-in written by any brain.py path of this base, as a real
  folder or as a link into `ops/systemd` after `engine adopt-units`.
- **Generic adopt**: `engine adopt NAME --path DIR [--vault GLOB]... [--heavy GLOB]...` moves any folder by a link
  (same mover, vault and heavy lines; the globs are kept in engines.json). Named rows (`engine adopt ID`, hinted by
  doctor): codex-desktop (`~/.config/Codex`) and hermes-desktop (`~/.config/Hermes`) with the Claude app's Electron
  secrets and heavy folders, google-workspace-mcp, fastmcp (oauth-proxy/ vaulted), cua-driver, browser-harness,
  hcli, ida-mcp, ntfy-config (owner-topic, reply-topic, team-token, *.bak* vaulted), ntfy-data (user.db vaulted;
  cache.db and attachments/ heavy).
- **`engine adopt-units [--undo]`**: real unit files and drop-in folders in `~/.config/systemd/user` (not links,
  not `*.wants`, not the units connect writes for this base) move into `ops/systemd/` with a link back, then
  `systemctl --user daemon-reload`; engines.json "units" records them. An installer that replaces a link with a
  real file is flagged by doctor and adopted again by watch (the older copy kept in `.brain/backups/units-*`).

## v1.6.7 - 2026-11-13
- **Mirrors from older releases go too**: a mirror registered without a `tool` field is matched to its tool by its
  source folder, so a mirror of a tool that is not installed (e.g. `~/.gemini`, `~/.config/opencode`) is removed
  with its engines.json entry. The cleanup (`mirror_prune`) runs on `connect` as well as on `watch`.
- **Connect and doctor agree on leftover blocks**: in the rules files of a tool that is not installed, our block is
  removed by its markers whether connect recorded it or not (an older release or another kit wrote it); archived
  in `.brain/backups` first, the rest of the file kept, the file deleted only if nothing else is left.
- **Empty folders of absent tools go**: a tool's own folder is removed when it is empty and the tool is not
  installed: at once when connect just emptied it, else once it has been empty for 10 minutes (a tool that is
  being installed may have just made it). An installed tool's folder is never removed.
- **Doctor**: a tool that is not installed is not listed as OUTSIDE (its leftovers are the "has our block" WARN).
  The hint for Gemini CLI says why it is not adopted: `GEMINI_CLI_HOME` moves the whole home `.gemini` lives in
  (XDG tools: the variable moves every program); "no setting moves it" only where there is none.
- **Skills written by an older connect are ours**: a copy in `~/.agents/skills` is connect's when it matches its
  record, equals today's text, or carries the text only connect generates for this base (the "Installed by
  Skeleton Base `connect` for the base at ..." note; base-home's own frontmatter naming this base). Such a copy is
  updated (archived first) and counts for turning the folder into the link; any other file is still kept.
  Tests: `LiveGapsTests`.

## v1.6.6 - 2026-11-13
- **Installed means proof, not folders**. connect made folders itself, so a folder alone kept a tool "installed" for
  ever (the loop was self-perpetuating). Now a tool is installed when its program is on PATH (with its folder) or one of
  its own files exists that connect did not create. Marks changed (audit of every row): `.claude` -> `.claude.json`;
  `.codex` -> `.codex/auth.json`, `.codex/config.toml`; `.qwen` -> `.qwen/oauth_creds.json`, `.qwen/settings.json`;
  `.config/opencode` -> `.config/opencode/opencode.json`, `.jsonc`; `.hermes` -> `.hermes/config.yaml`, `SOUL.md`;
  `.openclaw` -> `.openclaw/workspace/AGENTS.md`; `.codeium/windsurf` -> `.codeium/windsurf/mcp_config.json`;
  `.kiro` -> `.kiro/settings/mcp.json`, `permissions.yaml`; `.cline` (and `Documents/Cline`) -> `.cline/data/settings/
  cline_mcp_settings.json`, `global-settings.json`; `.continue` -> `.continue/permissions.yaml`, `config.yaml`; `.junie`
  -> `.junie/allowlist.json`, `mcp/mcp.json`; `.cursor` -> `.cursor/cli-config.json`, `sandbox.json`, `mcp.json`.
  Unchanged: file marks, and `.kilocode` (connect never writes there). Bin + folder rule for programs is unchanged.
- **Not installed = nothing written, and our block goes**. A tool that is not installed but still has our block in its
  rules file loses only that block (archived in `.brain/backups` first; the file is deleted only if it is then empty;
  its folders only if empty). Hooks in `~/.claude/settings.json` are written only when Claude Code is installed.
- **Mirrors**: a mirror whose source is inside the base, a mirror of `~/.agents/skills`, and a mirror of a tool that is
  not installed are removed (folder with its MIRROR marker, and its engines.json entry; sources are never touched).
  `engine mirror` refuses a tool that is not installed.
- **Doctor**: a mirror is OUTSIDE (counted in "outside the base"), with `engine adopt <tool>` when the tool has a
  setting, else "no setting moves it". Our block left in a not-installed tool's rules file: WARN with `brain.py connect`.
- **Auto-connect adopts**: a tool that becomes installed and has a setting is moved into `engines/<tool>` by the watch
  cycle (existing installs are not moved: the first run only records what is installed; `watch.json` `seen_tools`).
  If adopt cannot run safely, it is reported and left where it is.
- Tests: `BaseFirstTests`, and the older fixtures that used a bare folder as proof now write the tool's own file.
- **Adopt by symlink** (`engine adopt <tool>` for a tool with no setting that moves its folder): the folder moves
  into `engines/<name>` (one rename), a symlink is left at the old place, then checked (it resolves, files are
  readable); any failure undoes it all. It refuses while the tool runs (the lock/pid files its TOOLS row names,
  e.g. Electron's `SingletonLock` `<host>-<pid>` with that pid alive; `--force` does not skip this), when the target
  exists, when the source is already a link into the base, and across filesystems (it says how much space a copy
  would need and copies nothing). `engine adopt --undo <tool>` is the exact reverse (secrets back from the vault
  first). engines.json records it (`mode: adopted`, `link: true`); `.brain/moves.json` logs it (`kind: engine`;
  `projects move --undo` skips those).
- The adopted folder **replaces its mirror**: the mirror folder and its engines.json entry go.
- **Secrets to the vault**: the same `engine vault` mechanism, with per-tool secret names in the TOOLS row
  (`vault`: a name, or `x/` for a folder that moves as one link). **Heavy folders** (TOOLS row `heavy`) get hard deny
  lines in the generated `.gitignore` and `.stignore` blocks (also under sync all, so the sync scan never walks them)
  and are never walked by the vault.
- **Claude desktop app** (`claude-desktop`, `~/.config/Claude`, status app, no program): installed when its own
  `config.json` or `Local State` is there. Vaulted: Cookies(-journal), buddy-tokens.json, ant-did,
  ant-device-registry.json, Trust Tokens*, claude_desktop_config.json (MCP env keys), config.json (holds
  `oauth:tokenCache`), Local Storage/, Session Storage/, IndexedDB/, WebStorage/. Kept out of git and Syncthing:
  vm_bundles/, claude-code-vm/, claude-code/, Cache/, Code Cache/, GPUCache/, Dawn*Cache/, Crashpad/, logs/, sentry/,
  blob_storage/, fcache, Shared Dictionary/. Doctor's hint for it is now `engine adopt claude-desktop`.
- **`~/.agents/skills` is a link** to `engines/agents-skills` (`mode: adopted`, written by connect; no more
  mirror circle): connect makes the link and writes its copies there; an old folder becomes the link only when it
  holds nothing but connect's own copies (else it is reported once and left as it is); disconnect removes the link
  and the folder. The copies and an engines.json that holds only their entry are listed with their hash in the kit's
  `created` record (like the kit's own files), so an installer that guards your data knows they are connect's.
- **Doctor**: a tool adopted by a link whose link is broken, missing, points elsewhere or was replaced by a real
  folder is an ERROR with the fix command. Tests: `AdoptByLinkTests` (a fake `~/.config/Claude`), `SkillsLinkTests`.

## v1.6.5 - 2026-11-13
- **sync all: Syncthing scans only after our scan**. A new file holding a secret could reach the other computer before
  the next content scan, because Syncthing watched the folder itself (the base has more directories than inotify
  allows, so brain.py cannot watch it either). Now `engine sync-all on` (and `doctor`) sets the base's Syncthing
  folder to `fsWatcherEnabled=false`, `rescanIntervalS=0` through the REST API (old values recorded in
  `.brain/syncthing.json`, restored by `sync-all off` and `uninstall`), and every sync-scan (the watcher's and
  `engine sync-scan`) ends with `POST /rest/db/scan?folder=ID`. Order: our scan -> `.stignore` -> Syncthing scans.
  The API key is read from Syncthing's config.xml at run time and is never printed, logged or stored.
- A user systemd drop-in `~/.config/systemd/user/syncthing.service.d/skeleton-base-scan.conf` runs
  `engine sync-scan` as `ExecStartPre` (TimeoutStartSec=600), so Syncthing's own start-up scan comes after ours.
  `ExecStartPre=-` so Syncthing always starts; a failed or unfinished scan (`--lock-first`) writes a fail-closed lockdown
  block (`*`) at the top of `.stignore`, doctor reports an ERROR, the next good scan removes it. Removed by `sync-all off` and `uninstall`. Not a systemd user service: skipped, doctor says so.
- Syncthing not found or not reachable: unchanged behaviour, doctor warns that new files can sync before the scan.
- Doctor checks the folder settings, the drop-in and that the last scan request is not older than the last sync-scan.
- Cost: the other computer sees changes up to one watch cycle (10 min) later. Tests `SyncthingOnDemandTests`.

## v1.6.4 - 2026-11-13
- **sync all: one rule for "not scanned yet"**. `engine sync-scan` and `doctor` now both use `sync_pending` (new or
  changed shareable files since the last scan, same mtime and size). Found on a real base: doctor warned "749 behind"
  seconds after a scan of 32 files. Causes: (1) the scan saved its state, then rewrote `.stignore`/`.gitignore`
  (denied lines), so those files were behind right after every scan that changed them; a scan now rescans the files
  it rewrote (at most 3 rounds); (2) doctor warned on any changed file, but `watch` scans only every 10 min, so any
  changing log (worktrees, session files) warned all the time. Doctor now warns about pending files only when the last
  scan is older than two watch cycles (`SYNC_SCAN_STALE`), or never ran, or is older than 24 h.
- Files over 2 MB are not pending: binary ones are denied by rule, text ones are shared without a scan on purpose.
- Tests `test_sync_scan_leaves_nothing_pending_after_it_rewrites_ignore_files`, `test_files_over_2mb_are_not_pending`;
  `test_doctor_warns_when_the_scan_is_behind` now checks the stale window.

## v1.6.3 - 2026-11-13
- Role rule ("Your role and name", in every tool's pointer block and the base's AGENTS.md): a tool's product name
  and its built-in "You are <tool>" line are not a role or a name; only an identity the user set counts (a custom
  system prompt or SOUL.md that names a role, a project ROLE.md). For "who are you?" the tool reads `agents/*.md`
  and answers with the ONE role that lists it. Found by the real matrix: Codex answered "I'm Codex" while
  `agents/engineer.md` listed `codex`. Regression test `test_tool_product_identity_is_not_a_role`.
- **`engine revault [NAME|--all] [--dry-run]`**: tools write their secret files with O_NOFOLLOW or
  write-temp-then-rename, so a token refresh replaced the vault link (`engines/claude/.credentials.json`,
  `.claude.json`) with a real file in the base: the vault copy went stale and doctor reported an ERROR. revault
  copies the new bytes of every recorded vault path that is a real file again into the vault (temp file in the vault
  folder, fsync, rename, mode 600) and puts the link back in ONE rename (a link made at a temp name, then renamed
  over the path), so the path is never missing; a vaulted folder that came back as a real folder is merged into the
  vault and swapped for its link in one atomic exchange. A file that changes during the copy (size, mtime, inode or
  sha256 differ) is left as it is and tried again on the next run. Contents are never printed.
- `watch` runs revault on every pass (one lstat per recorded path when nothing changed) and logs one line
  (`"revault"` in the run record) when it re-vaults.
- `doctor`: the ERROR for a tool that replaced its link stays while the file is real, and now points to
  `brain.py engine revault NAME`. It also knows the guards `engine adopt` leaves at a tool's old place: with the
  tool's variable missing in this shell (e.g. `env -i`), an empty guard FILE at `~/.codex` or `~/.hermes` is a WARN
  that names the variable and how to load it (no OUTSIDE row, no `engine adopt` hint), and `~/.claude` as a link
  into `engines/claude` is OK; the dirs set in the environment files are no longer reported as "not wired".
  Test `test_doctor_knows_adopt_guard_files`.
- `engine vault` (and `engine revault`) take the tool id as well as the folder name (`claude-code` = `engines/claude`).

## v1.6.2 - 2026-11-13
- **`engine vault NAME [--undo] [--dry-run]`**: the secret files of `engines/NAME` (the same secret names the
  `.gitignore`/`.stignore` blocks deny; not sessions, caches or logs) move to ONE vault folder outside the base,
  `<vault>/NAME/<same path>`, and an absolute symlink stays at the old path, so the tool finds its login where it
  always did. A sub-folder that holds only secret files (Claude's rotating `backups/` of `.claude.json`,
  `mcp-tokens/`) moves as ONE folder link (source code named after secrets, code checkouts, vendored or installed
  packages and the safe folders such as `skills/` are never moved), so the new files the tool writes there land in the vault too. Modes are kept; the vault and each tool folder in it are mode 700. Vault root: `engines.json`
  `"vault"` (`brain.py vault root PATH`, only while the vault is empty), default `~/.<base folder name>-secret`.
  Close the tool first. `--undo` brings the files back. The exact link paths are added to the `.gitignore` and
  `.stignore` blocks (also in sync all mode); the registry lives in `.brain/backups/` (local only).
- **`vault add PATH [--undo] [--dry-run]`** does the same for any other secret file in the base (e.g.
  `data/<app>/x.token`); tracked files, `raw/`, `.git` and `.brain` are refused. `vault list` shows them.
- `doctor`: ERROR for a real (not linked) secret file under `engines/` or `data/` (with the command that fixes it,
  and a note when a tool replaced its link with a new file); INFO with the vaulted count; it writes the generated
  page `wiki/secrets.md` (tool, path in the base, path in the vault; never contents). It also names the folders
  outside the base on purpose, with the reason: the backups folder and kit installer records
  (`~/.local/share/<kit>` with `installed.json`).

## v1.6.1 - 2026-11-12
- `engine sync-all on|off`: Syncthing shares the whole base (code, engines, logs, ops) except secrets, tool config files (settings.json, config.toml/yaml) and heavy files (node_modules, .git, venvs, DBs, archives); data/, apps/, backups/ stay on this machine; git rules unchanged.
- **`engine share NAME SUBDIR [--remove]`**: share one more safe sub-folder of a tool folder (e.g. a team's built
  agents in `engines/claude-worker/team`). Recorded as `"share": [...]` of that engine in `engines.json`; the
  `.gitignore` and `.stignore` blocks get `!/engines/NAME/SUBDIR` lines after the secret denies and before the
  deny-all `/engines` line, so keys, sessions and caches inside it stay local. Names that look secret (auth, token,
  credentials, secret, sessions, `.git`, ...) are refused. `init` updates keep the lines; `guard` and `doctor` know them.

## v1.6.0 - 2026-11-12
Everything can live in the base, for any tool:
- **Each tool's folder follows its own setting.** `connect`, `collect`, `watch` and the hooks resolve every tool's
  folder through its own variable (`CLAUDE_CONFIG_DIR` with `.claude.json` inside, `CODEX_HOME`, `HERMES_HOME`,
  `OPENCLAW_STATE_DIR`/`OPENCLAW_HOME`, `COPILOT_HOME`, `GEMINI_CLI_HOME`, XDG for opencode/Kilo/Goose); a relocated
  tool no longer gets an empty `~/.claude` made by `connect`. Collected origins keep the default names.
- **Several folders of one tool**: `connect --tool-dir TOOL=DIR` / `--claude-config-dir DIR` (repeatable) and the
  shared registry `~/.config/ai-tool-dirs.d/*.json` (+ `~/.config/claude-code-dirs.d/`), read by connect, collect,
  watch and Frugal-Bridge; disconnect gives every folder back byte-identical.
- **Layout**: `engines/`, `projects/` (+ `engines.json`, `projects.json`). One per-tool table makes the `.gitignore`
  and `.stignore` blocks (`layout --print`): the safe files of each tool folder (rules, agents, skills, memories,
  hooks, scripts) reach git and Syncthing, secrets never (they come first, path-aware: a skill named `x-token-spend`
  is kept); the `.stignore` block is added to a changed `.stignore` too and stays kit-owned.
- **Pre-commit guard** (`guard`, hook written by `init`), also run by the watcher before its own commits.
- **`engine adopt|release|mirror|unmirror|sync|list`**, **`projects move [--undo]|scan|clone`**, **`doctor`**.
- **Never walked**: archive (uninstall backup), tidy snapshot, MCP `read_page`, `check-public` in a git repo.
- `check` adds the git safety checks; `watch --discover` lists configured tool folders not wired yet.
- README: the MCP server is the generic door for any agent (and why ACP is not).
- 27 new tests (189 in total).

## v1.5.4 - 2026-11-11
Three fixes from a live run of `tidy` and `file` on a real base:
- **`tidy` no longer puts a good page back because the watcher wrote at the same time.** Each page run now holds the
  collector lock (`.brain/collector.lock`, the one `collect` uses), and the watcher's file step holds the wiki lock
  and waits for a tidy run to finish, then goes on (its queue is kept: events are not dropped). The outside-wiki
  check ignores the watcher's generated writes (`maps/`) and NEW collected memories under `raw/inbox/collected/`.
  It still flags a change to an EXISTING raw file, to any other file outside `wiki/`, and a NEW file that is not a
  collected memory. Tests: a fake harness that edits its page while a simulated watcher writes maps and a new memory
  (accepted, and the lock is seen as held during the run); a fake harness that edits an existing raw file (put back).
- **`tidy` exits 0 when a page was put back.** The unit no longer shows `failed` for a put-back that was handled
  (raw kept, retried next run); the log line says `put back`. Non-zero stays for real errors: no harness found for
  `--harness`, a crash, bad arguments.
- **`file` records index lines and duplicates as done.** A noop item gets the same bookkeeping as a filed one, page =
  the page it duplicates or `wiki/index.md`, and `watch` commits that bookkeeping too (a fresh clone no longer sees
  the item as NEW). Test: after `file`, `status` reports 0 pending and `lint` 0 warnings for an index-only item.
  Note: in the fixture this already reported 0 pending; the live case could not be reproduced in the test base, so
  the test pins the behaviour and the commit gap is the part that was really missing.

## v1.5.3 - 2026-11-11
`brain.py file` now flags a small number change as a conflict too: a patch or minor version bump (1.5.1 -> 1.5.2),
a port or a count that changed in the same place of the sentence. Before, only a number with no shared digits
(1.5.1 -> 2.0.0) was flagged. An extra number that is only in the new memory is still no conflict.

## v1.5.2 - 2026-11-11
`brain.py file` no longer flags a false negation conflict:
- A negation (or changed number) is compared only between the page sentence and the part of the new memory that lines
  up with it: the clause of the memory (split on . ; : ! ? dash and newlines) with the most overlap, and inside it the
  words from the first to the last aligned word. A "not" in another clause of a long memory is no conflict.
- A page sentence that is a truncated prefix of the memory's clause: a negation only in the memory's tail is no conflict.
- Real flips still flagged (`X is enabled` vs `X is not enabled`; a changed number that appears on both sides).
- Known gap, unchanged from 1.5.1: a changed version where the old and new numbers share digits (`1.5.1` -> `1.5.2`) is
  not flagged; `1.5.1` -> `2.0.0` is. Tests: 3 new in FileTests.

## v1.5.1 - 2026-11-11
Every tool now knows which role it plays, and a name is never borrowed from the user's own notes:
- Who am I (one rule, in the pointer block `connect` writes for all 26 tools, `connect --print`, and the base's
  AGENTS.md block): the tool's own identity (system prompt, SOUL.md / identity file, a project ROLE.md) wins;
  otherwise the ONE file in `agents/` whose `engines:` lists the tool's id gives its role and `name:`; zero or
  several matches = no personal name, a neutral helper that asks once which role it plays; never a name from
  `wiki/me/` or the user file. Fixes a coding CLI started outside the base calling itself by the twin's name.
- Role files: `engines: [tool-id, ...]` (several tools can play one role); the old single `engine:` line is still
  read (`engine: any` claims nothing). Templates ship `engines: []` and an empty `name:`.
- `lint`: an engine value that is not a tool id is a problem; one engine claimed by two roles is a warning.
- Upgrade: re-run `init` (AGENTS.md block) and `connect` (tool blocks); existing role files are left as they are.
- Watcher unit: `MemoryMax` 40M -> 160M. `watch --once` with filing peaks at about 67 MB on a real base, so the
  1.5.0 watcher was OOM-killed in a restart loop. A test runs `watch --once` on 50 collected items and checks the
  peak RSS leaves 2x headroom under the cap. The collect and tidy units have no memory cap.

## v1.5.0 - 2026-11-11
Memories from any tool reach the wiki at once, with no model, and a rare model pass keeps the pages clean:
- `brain.py file [--dry-run]` (also run by `collect` and by the watcher, right after collecting): each new collected
  item, or each memory of a list file (Hermes `§` sections, GEMINI.md bullets), is filed by code as one cited line
  under `## Collected` at the end of ONE existing page (source, date, origin id, link to the raw copy). Routing:
  same origin as an earlier item -> same page (old line struck through and kept); a link to a page; page names,
  titles and `aliases:` in the item's tags/name/description/title/first sentence, weighted by rarity, with a 2x
  margin; bm25 (names weighted) only breaks a tie between named pages. Not sure, or instruction-like text ->
  `wiki/unsorted.md`. Never creates pages, never rewrites prose. Same text -> skipped; text a page already holds
  -> skipped; a changed number or a negation against a page sentence -> filed and listed under `## Conflicts`.
  Secrets redacted, `[[`/`<!--`/`TODO` neutralised; the raw item is recorded as done (`status` stops listing
  it); `index` + `map` after; the wiki lock and atomic writes. Ledger: `.brain/filed.json`.
- `brain.py tidy [--harness NAME] [--model M] [--tier cheap|mid] [--dry-run] [--force] [--check] [--save]
  [--harnesses]`: the rare LLM pass. A free trigger check first (10 lines waiting, 5 on a page, a line older than
  7 days, a conflict older than 2 days, an unsorted line older than 3 days; never with nothing pending; once per
  24 h unless `--force`). It runs ONE agent CLI the user has (`--harness`, a saved choice, else the first installed
  of claude, codex, gemini, qwen, hermes; UNVERIFIED rows only when chosen), headless in the base, writes scoped to
  the base, stdin closed, timeout, nesting markers scrubbed, one page per call (unsorted lines in batches of 8).
  After each call code checks: only `wiki/` changed (only that page for a page job), frontmatter kept, no new lint
  problem, no secret, every removed line already said or now on a page. A failed check puts the page back and
  retries once on the mid model; a page failing on both is skipped until its lines change (NEEDS YOU in
  `--check`). Mid model by default; conflicts and `wiki/unsorted.md` always mid. Logged in `.brain/tidy.log`
  (tokens and cost when the tool reports them) and `progress/agents.log`; merged pages are committed in a git base.
  The table of headless commands (`HEADLESS`) sits next to `TOOLS`; README table generated (`tidy --harnesses`).
- `connect --timer` (and `--watch`) also writes `skeleton-base-tidy.service` + `.timer` (check every 6 h);
  `disconnect` removes them. The watcher starts the tidy service when a tidy is due (at most once an hour).
- `lint` warns when a page has more than 15 filed lines waiting, or `wiki/unsorted.md` has a conflict older than
  7 days. `search` (and the MCP `search` tool) rank a hit in a page's name, title or aliases above body hits.
- Lab on a real base (61 hand-labelled memories, incl. Darija aliases, hub pages, duplicates, edits, a
  contradiction, an injection line and a fake key): 40 right page, 0 wrong page, 13 to unsorted, 8 correctly
  skipped. Blind judge (Opus, X/Y in random order) on the same 49 items: `file` + `tidy` (mid) 36-39 / 50 against
  25-31 for one LLM ingest of everything; cheap model 33-35, so mid is the default. Real `tidy` runs: Claude Code
  and Hermes pass; Codex and Gemini CLI not run (usage limit, daily quota).
- Tests: 22 new (150): routing cases, dedupe/update/conflict, redaction, injection stays inert, list splitting,
  collect files at once, dry run, lint warnings, search ranking, tidy triggers, harness pick/override/saved/
  UNVERIFIED, merge + log + commit + rate limit, put back + mid retry, every failure kind byte-identical, stuck
  pages skipped, unsorted batches, mid for conflicts, env scrub, no yolo flags, watch starts the tidy service and
  connect/disconnect leave the home as it was.

## v1.4.1 - 2026-11-11
Fixes found by real runs of real tools (Claude Code, Hermes, Qwen Code, each in a fresh temporary home):
- The pointer block's save step: run the `brain.py index` command on its own (the exact form tools allow) and add
  the log line with the file tools. Claude Code chained both in one shell command, which its allow rule did not
  match, so the step was refused.
- "Remember ..." is named as durable knowledge that goes into the base first (facts about the user: the fitting
  page of `wiki/me/`), then a short copy in the tool's memory. Qwen Code on a Gemini model had saved only to its own
  memory; after the change it saved to both.
- `collect` skips empty memory files (a fresh, empty `MEMORY.md` index was collected as an item with no content).
- Tests: the Hermes-only Frugal-Bridge test makes an installed Hermes (its `config.yaml`) instead of relying on a
  real `hermes` on PATH; 3 new tests (128).

## v1.4.0 - 2026-11-11
- Every known harness, one row each (26: Claude Code, Codex and the ChatGPT desktop app, Gemini CLI, Qwen Code,
  opencode v1/v2, Kilo Code, Grok Build, Copilot CLI, OpenClaw, Hermes, Crush, Goose, Amp, Aider, Factory Droid,
  Warp, Cursor, Devin Local/Desktop, Windsurf Cascade (legacy), Kiro, Cline, Roo Code (discontinued: detected
  only), Continue, Zed, Junie, the Claude app). For each: where it finds the base, how it reads and writes it from
  any folder, which of its memories are collected, how it takes the MCP server, and what needs you. The README
  matrix is generated from that table (`connect --matrix`; a test keeps them equal), `connect --print` lists it
  with your base path.
- The pointer block goes into ONE file each tool loads: its own rules folder where it has one
  (`~/.grok/rules/`, `~/.copilot/instructions/`, `~/.continue/rules/`, `~/Documents/Cline/Rules/`, Kiro steering),
  a shared file once for all its readers (`~/.agents/AGENTS.md`: Warp CLI, Droid, Cline; `~/.config/AGENTS.md`:
  Crush, Amp), and no second copy for Kilo and Devin, which already load `~/.claude/CLAUDE.md`. A block that moved
  to a shared file is taken out of the member's own file. Codex: `AGENTS.override.md` when it has text. Qwen:
  `QWEN.md`, not `rules/*.md` (HTML comments are stripped there). Aider: `read:` in `~/.aider.conf.yml` names
  `~/.config/skeleton-base/AGENTS.md`. Blocks of tools no longer found are kept current, never re-added.
- Size check: a WARNING when a rules file is over what the tool loads (Codex 32 KiB with the project's files,
  warned over half; Hermes and OpenClaw 20,000 characters; Droid 80,000).
- Install detection: the tool's own config file (not one we created), or its program on `PATH` plus its folder.
  A shared folder alone is not a tool: `~/.gemini` made by Antigravity no longer counts as Gemini CLI.
- Read + write from any folder through each tool's own user-level setting: Kilo `permission.external_directory`,
  Grok `read_write` of your custom sandbox profile, Droid `sandbox.filesystem.allowWrite`, Cursor `sandbox.json`
  and `cli-config.json`, Devin `permissions.allow`, Kiro `permissions.yaml`, Continue `permissions.yaml`, Junie
  `allowlist.json`; opencode v1 (`permission`, its default asks) and v2 (`permissions` list) told apart from the
  file or `opencode --version`. Format-aware writers: JSONC (comments, trailing commas, layout kept), TOML (checked
  text inserts), YAML (one safe line under a top-level key, else a note). Every entry recorded; `disconnect` gives
  the exact old bytes back, or takes out only our entries when the file changed (also after another program
  reformatted it). Records from 1.3.5 are still undone the old way.
- Memories collected from Qwen's auto-memory (`~/.qwen/projects/*/memory`, `~/.qwen/memories`), Kilo
  (`~/.local/share/kilo/memory`), Goose's Memory extension, Grok (`~/.grok/memory`), Codex `memories_v2`, OpenClaw
  `DREAMS.md`; the watcher watches them too, and wakes up when a tool's config file appears.
- `brain.py mcp`: the base as an MCP server (stdio, JSON-RPC 2.0, standard library): `recent`, `search`,
  `list_pages`, `read_page` (inside the base only: no absolute paths, `..`, hidden files or links out; 256 KB at
  most), `save_note` (a NEW note in `raw/inbox/mcp/` with a DATA header, never overwrites; size and count
  limits); `--read-only`. `connect --mcp` registers it in each tool's MCP config (Claude Code `~/.claude.json`,
  Codex/ChatGPT app `config.toml`, Gemini, Qwen, Cursor, Kiro, Junie, Cline, Copilot, Droid, Amp, Zed, Kilo,
  opencode, Hermes, Goose, the Claude app); tools that import Claude's servers (Devin, Grok, Warp) are not given a
  second copy. Remote use (Claude Duet, web apps) is documented, not automated (it needs a tunnel you trust).
- The base's skills are installed once in `~/.agents/skills/` (plus a `base-home` skill naming the base: Cursor
  finds the base this way), recorded, removed by `disconnect`; a skill of yours with the same name is never
  overwritten.
- Hooks run by other tools (Grok, Cursor, Devin, Continue cn, Copilot read `~/.claude/settings.json`): tested safe
  to run twice, at once, from another folder, with other payloads (exit 0, no output, each item once).
- Tests: 18 new (125): writers, every tool at once (connect --mcp, idempotent, byte-identical disconnect),
  changed-after-connect, shared files, detection, size caps, opencode versions, hooks run twice, a real JSON-RPC
  session over stdio, path traversal and limits, read-only mode, README matrix. Tests now run with a PATH that
  holds only fake programs, so the tools installed on the test machine no longer change the results.

## v1.3.5 - 2026-11-11
- Any tool can read and write the base from any folder. `connect` (and the watcher's auto-connect) adds the base
  to each tool's own user-level allow list: Claude Code `permissions.additionalDirectories` (plus a
  `permissions.allow` rule for `python3 BASE/tools/brain.py *`, so `index` runs from any folder), Codex
  `[sandbox_workspace_write] writable_roots` (a text insert in `~/.codex/config.toml`, checked by parsing: every
  other byte kept; a permission profile or a file it cannot merge safely gets a note instead), Gemini CLI and Qwen
  Code `context.includeDirectories`, opencode an `external_directory` allow rule where its `opencode.json` has
  rules. Merged by key, idempotent, recorded in `kits.base-folder.connect` (`hooks` for Claude Code, `access` for
  the others); an entry that was already there is never duplicated nor removed. `disconnect` removes only our
  entry (and keys we created that are empty again) and gives the exact old bytes back when the file did not change.
  Before, Claude Code started in another folder was denied reading the base.
- The pointer block has an Access section: the base is outside your project; if your tool blocks it, ask the user
  to allow it (the exact setting of each tool). The index command in it is one plain command
  (`python3 BASE/tools/brain.py index`) so the allow rule matches it. `connect --print` also lists the tools that
  have no such wall or setting.
- README: a tool x (finds, reads, writes, collected) matrix with evidence, and why the base works with any
  provider (no step needs a model).
- Tests: 9 new (107): each tool's setting (merge, idempotent, give back, changed-after-connect, bad files left
  alone), coexistence with Frugal-Bridge hooks in one `settings.json`, the block for unknown tools, the matrix.

## v1.3.4 - 2026-11-11
- Uninstall keeps your data (owner rule: removing Skeleton Base never loses anything of the user's).
  - `uninstall` first writes a full backup of the base (`.git` and dotfiles included) to
    `~/skeleton-base-backups/NAME-YYYYmmdd-HHMMSS.tar.gz` (mode 600, folder 700, outside the base, read back and
    checked), prints its path and a one-line restore command (`tar -xpzf`, file modes kept); a failed backup stops the uninstall with nothing
    changed. `--backup-dir DIR` (refused inside the base), `--no-backup` only when given.
  - After uninstall it prints what was kept and where (per folder, git commit count) and how to re-open or
    reinstall (`init` adopts the files).
  - Generated maps: `.brain/map.json` records what `map` wrote. A map you changed is no longer deleted by
    uninstall nor overwritten by `map`/`init` (before: any file with the map marker was deleted/overwritten);
    `map --force` keeps a copy in `.brain/backups/map-TIME/` first, also over a file map did not make.
    `map` exits 0 when the only thing it left alone is your edited map (an installer re-running it does not fail).
  - Text you wrote inside our block of `AGENTS.md`/`CLAUDE.md`/`GEMINI.md`/`.gitignore` is copied to
    `.base-folder/backup/` before the block (or a block-only file) is removed.
  - `.claude/settings.json` / `.gemini/settings.json`: when removing our keys leaves your original settings, your
    original bytes are put back (layout too), from init's backup.
  - `.brain/collector.lock` is removed with the other run-time files; `.brain/search.db` is still removed (an
    index rebuilt from your files); everything else in `.brain/` stays.
  - Importing Frugal-Bridge files never overwrites an existing `wiki/me/frugal-user.md`,
    `wiki/decisions/frugal-decisions.md` or `progress/frugal-progress.md` without a copy in `.base-folder/backup/`.
  - `.gitignore` block also ignores `.brain/map.json`.
- Tests: every test command runs with an isolated temporary HOME (before, a few ran with the real one). 7 new
  tests (98 in total): a rich base (pages, raw incl. collected and sqlite-sourced items, cards, edited template
  and agent, `hot.md`, `progress/agents.log`, user text in `AGENTS.md` outside the block, 3 git commits, `.brain`
  state and backups, unknown files, a symlink, an edited map) is uninstalled with every user file byte-identical
  and the git log intact, the archive (mode 600) restores the exact tree; reinstall adopts without loss or
  duplication; edits inside the kit block copied; backup dir inside the base or unwritable refuses and changes
  nothing; map edits survive `map` and `init`; your own `.claude/settings.json` layout comes back byte-identical; `disconnect` changes nothing in the base but `.kits.json`.

## v1.3.3 - 2026-11-11
- Pointer file: `connect` (and auto-connect) writes `~/.config/skeleton-base/base` (one line, the base folder),
  recorded in `.kits.json` like the systemd units; `disconnect` removes it, or gives back the bytes another base
  wrote there, with its folders: the home is byte-identical. Frugal-Bridge (from 4920444) reads it, so it finds the
  base even when no tool rules file carries the pointer block (only Hermes without `SOUL.md`): no second user file.
- `disconnect` / `uninstall` with Frugal-Bridge at user level: pointer blocks, systemd units and the pointer file
  are removed first, then Frugal-Bridge is told to forget the base (`--no-base` when its setup takes it, else the
  `base` entry in its `global.json`, which it now looks at first, is dropped; a `FRUGAL_BASE` naming this base is
  kept out of its environment) and its `install --global` is re-run. It really goes back to its own `USER.md`: no
  more "still points at this base".
- `connect` passes `--base <this base>` to Frugal-Bridge's `install --global` when its setup takes that flag.
- Re-running Frugal-Bridge always names its tools (`--hosts`): the ones in its `global.json` plus those waiting for
  a rules file (`needs_user`, e.g. Hermes without `SOUL.md`). With none recorded it is not re-run: its
  auto-detection would otherwise add a tool the user never picked (found because its program is on `PATH`).
- Frugal-Bridge capabilities are read from its setup script (`frugal_caps`: quoted `Path:`, pointer file, systemd
  units, `--base`, `--no-base`, recorded base), not from its version or its messages. The space-path note only
  shows for a Frugal-Bridge that can find such a base in none of these ways.
- Tests: the 4 Frugal-Bridge tests that broke with its new base discovery now check the new behaviour (no second
  user file, block order, export back, Frugal-Bridge on its own file after disconnect, re-runs byte-identical); they
  read which user file Frugal-Bridge's block names from the paths in it, not its wording. 5 new tests (91 in
  total): disconnect with watch units + pointer file, a home with only Hermes (no `SOUL.md`) found through the
  pointer file (with another tool's program on `PATH` that must not be added), `frugal_caps`, `--base`/`--no-base`
  passed to a Frugal setup that takes them, and a pointer file of another base given back. Test runs drop
  `FRUGAL_HOME`, `FRUGAL_BASE`, `HERMES_AGENT` from the environment.

## v1.3.2 - 2026-11-11
- Base paths with spaces: the pointer block's `Path:` line keeps its format for a plain path; a path with a space,
  quote, backslash, backtick or `$` is wrapped in the first of `"` `'` `` ` `` it does not contain, no escaping
  (`Path: "/home/me/My Base"`). The `cd` command in the block is shell-quoted (hooks already were), and the systemd
  units escape `ExecStart=` for systemd (`%%`, `$$`, `\\`, `\"`, double quotes around a word with a space). A path
  with a line break is refused for the units. Older Frugal-Bridge builds (without quoted `Path:` support) cannot read
  such a line: `connect` says so and Frugal keeps its own user file (README).
- Zero-touch with Frugal-Bridge: when the watcher (or `connect`) connects a NEW tool and Frugal-Bridge uses this
  base, it runs Frugal's `install --global --hosts TOOL` for that tool alone, if Frugal supports it and does not
  have it yet. The new tool gets both blocks, base first.
- `.kits.json` records the product release (`kits.base-folder.release`, `RELEASE` in `tools/brain.py`), so an
  installer can tell a newer base from an older one and never downgrade it.
- 5 new tests (86 in total): a base path with spaces, `$`, `%` and quotes (block, hooks run by a shell, systemd
  `ExecStart=` parsed back, `systemd-analyze verify`, disconnect byte-identical), the quoting rules, a new tool after
  both kits with the real Frugal-Bridge setup, a new tool when Frugal does not use the base, and a path with spaces
  plus Frugal-Bridge (old and new Frugal parser).

## v1.3.1 - 2026-11-11
- Frugal first, base later, at user level: when Frugal-Bridge is installed with `install --global`, `connect` and
  the watcher's auto-connect merge the filled lines of `~/.frugal-bridge/USER.md` (or `$FRUGAL_HOME/USER.md`) into
  the base user slot (`wiki/me/who-i-am.md`, `wiki/me/how-to-talk-to-me.md`). Empty fields are filled, other lines
  added under `## From Frugal-Bridge USER.md`; nothing is overwritten. Duplicates and conflicts go on a board card
  (`board/DATE-review-frugal-user-import.md`). Backup in `.brain/backups/frugal-import-TIME/`, record in
  `.kits.json` (`kits.base-folder.frugal_user`, kept by `init`): a re-run imports nothing new.
- Then `connect` runs Frugal-Bridge's own `kit/setup.py install --global` (from `~/frugal-bridge` or
  `FRUGAL_BRIDGE_KIT`; skipped with a note when not found) for the tools it already has, so it switches to the
  base. Its old `USER.md` stays where it is.
- Block order in user-level files: the base block is inserted in front of an existing Frugal-Bridge block, whose
  bytes are never changed; an older base block found after it is moved in front.
- `disconnect` and `uninstall`: while Frugal-Bridge uses the base, the user slot is exported back to its
  `USER.md` (old one backed up to `FRUGAL_HOME/backup/skeleton-base-TIME/`) and its `install --global` re-run, so
  it uses its own file again.
- `collect` / `watch` leave Frugal-Bridge's rules block out of collected rules-file memories (`~/.gemini/GEMINI.md`,
  `~/.qwen/QWEN.md`, added files), like the base's own block: it is a kit's rules, not something the user taught.
- 6 new tests with the real Frugal-Bridge setup in a temp HOME and FRUGAL_HOME (81 in total).

## v1.3.0 - 2026-11-11
- `brain.py watch`: instant collect. Foreground daemon, standard library only: inotify through `ctypes`, polling
  every 5 s where inotify is not available (`--poll`). Debounce 2 s quiet / 10 s max (`--quiet-s`, `--max-s`).
  Each run, in a child process: auto-connect, collect, then `index` + `map` + a git commit of only the files it
  writes, only when something is new (never pushes). Missing folders are picked up when they appear, deleted ones
  when re-created; a full rescan every 10 minutes. SQLite stores count only real writes to `-wal` (any reader,
  our own read-only collect too, opens `-wal` / `-shm`). One watcher per base (`.brain/watch.lock`). The daemon
  re-executes itself from bytecode in `.brain/pycache/`: ~19 MB idle.
- `watch --add PATH [--source NAME] [--match GLOB,...] [--depth N]`, `--remove PATH`, `--list`, `--discover`
  (suggestions only), `--once`. Added locations live in `.brain/watch.json` and are reloaded live. Any SQLite
  store is read read-only: text columns of each row become one item, volatile columns (access counters, scores,
  last use, embeddings) are left out. `collect --only` accepts the added sources.
- New built-in locations: Hermes profiles (`~/.hermes/profiles/*/memories/*.md` and `*/memory_store.db`), Qwen Code
  (`~/.qwen/QWEN.md`, new `qwen` source).
- `connect` covers more tools: Qwen Code, opencode, Windsurf, Kiro (created if missing), OpenClaw and Hermes
  (`SOUL.md`, only when it exists), Cursor listed as needs-user. `connect --print` prints the block.
- Zero-touch: on a connected base the watcher connects a known tool as soon as its folder appears, and an unknown
  folder that looks like an AI tool (rules file, memory folder or memory database) through its existing rules
  file, and watches its memory. No rules file: listed as `needs-user` in `.brain/watch.json` and `watch --list`.
  Other folders are never touched. All of it is recorded in `.kits.json` and undone by `disconnect`.
  `"never"` in `.brain/watch.json` (folders or globs under `~`) keeps tools or files out of connect and auto-connect.
- `connect --watch` writes `~/.config/systemd/user/skeleton-base-watch.service` (`Restart=on-failure`,
  `MemoryMax=40M`, `Nice=10`) plus the daily timer as a safety net, and prints the enable command; `--kick` adds a
  Claude Code `PostToolUse` (`Write|Edit`) hook that writes `.brain/kick`. `disconnect` removes both.
- `.gitignore` block also ignores `.brain/watch.lock`, `.brain/kick`, `.brain/*.tmp`, `.brain/pycache/`;
  uninstall removes them.

## v1.2.0 - 2026-11-11
- `brain.py map [--force]`: draws the base as a mind map, deterministic (same pages = same bytes).
  - `maps/brain.canvas` (JSON Canvas 1.0, opens in Obsidian): `me` in the centre (`wiki/me/` + `hot.md`), one
    coloured group per wiki folder plus `board` and `agents` around it, a file box per page / card / role, an edge
    per `[[link]]` (deduped, both directions = one edge with two arrows, no self-links; cards also link to their
    `project` and `owner`), no overlapping boxes. The auto list in `wiki/index.md` is not drawn as links.
  - `maps/brain.html`: one self-contained offline file (vanilla JS + canvas, no network): radial layout,
    colours per folder, search, zoom/pan, legend (click to hide a folder), click a dot for title, folder,
    updated date, first lines and links. Page text is embedded as escaped JSON and shown as text only.
  - Never overwrites a `maps/brain.*` file it did not make (unless `--force`).
- init runs `map` once at the end; uninstall removes the generated maps.
- lint: `maps/brain.canvas` is generated, so a stale one is a warning ("run map"), never an error. `index`
  unchanged.

## v1.1.0 - 2026-11-11
- AGENTS.md: new "Saving knowledge" section. Durable knowledge goes into the base (clients, decisions, people,
  project status, then `index` and the agents log); a copy in the tool's own memory is fine, never only there.
- `brain.py collect`: copies new items from Claude Code, Codex (Markdown and SQLite), Gemini CLI, Hermes
  (Markdown and fact store) and OpenClaw memories into `raw/inbox/collected/SOURCE/`, read-only, deduped by hash
  in `.brain/collector.json`. `--baseline`, `--only`, `--since`, `--quiet`. Missing stores and unknown database
  layouts are skipped with a note.
- `brain.py connect [--timer]` / `disconnect`: per-user pointer block (v2) in `~/.claude/CLAUDE.md`,
  `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md` (only for installed tools; an older block is replaced in place),
  Claude Code `SessionEnd` / `PreCompact` hooks that run `collect`, optional daily systemd user timer. Recorded in
  `.kits.json`; `disconnect` and `uninstall` restore the previous files exactly.
- init: merges `Bash(python3 tools/brain.py *)` into the base's `.claude/settings.json` `permissions.allow`
  (removed by uninstall). `.gitignore` block also ignores `.brain/backups/` and `.brain/collector.lock`.
- init keeps the `connect` record when it is re-run.

## v1.0.1 - 2026-11-11
- lint: quote lines may contain inline code and quotes (only fenced examples are skipped).
- init: a file already identical to the kit stays upgradable.
- init re-run no longer recreates files you deleted after an earlier install (except hot.md, wiki/index.md,
  wiki/log.md, tools/brain.py).
- lint ignores fenced code blocks and inline code (examples in docs are not errors); TODO is caught only as a
  marker (`TODO:`, a line or list item starting with TODO), not as a word in a sentence.

## v1 - 2026-11-11
- First version. Full skeleton installed by `tools/brain.py init` (no module menu): AGENTS.md block,
  CLAUDE.md / GEMINI.md pointers, Gemini settings, hot.md, wiki/ with me/ pages, raw/, board/ with an Obsidian
  Bases view, agents/ role templates (assistant, twin), progress log, maps/ (JSON Canvas), templates/,
  skills/ (base-ingest, base-lint), .kits.json, .gitignore block, .stignore example.
- brain.py: init, uninstall, status, done, lint, index, brief, search (SQLite FTS5), check, check-public.
- Coexists with Frugal-Bridge in any install order: marked blocks, `.kits.json` slots, import of its files when
  it was installed first, export back on uninstall.
- Not in v1: multi-project packs, outbox, shared lessons library.
