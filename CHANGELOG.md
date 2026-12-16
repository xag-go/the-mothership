# Changelog

## v1.5.1 (2026-12-16)
- Uninstall gives the home folder back again with Frugal-Bridge 2.70: once the backup copies are moved away, Frugal-Bridge's `~/.frugal-bridge/.frugal-bridge-home` marker is removed with its folder, only when this install made that folder, the marker is a plain file with Frugal-Bridge's own text and nothing else is left there (`--keep-backups` keeps it). Vendors Skeleton Base main (05eba66): its tests keep FRUGAL_HOME inside the test HOME.
- Vendors Frugal-Bridge 2.70 (f68255c): a tool config reached through a link is seen as one file, so its block is no longer dropped; Codex tiers are skipped, not failed, when the Codex config names no model; install checks every file it will write before changing anything (atomic writes); uninstall works only in the config folders it recorded, gives back the original files, keeps files you edited and removes only what it created; a FRUGAL_HOME that is your home folder, a parent of it or an unmarked non-empty folder is refused.

## v1.5.0 (2026-12-16)
- Vendors Skeleton Base 1.9.2 (fa7267b): a Hermes `auth.json` that holds only credential-pool metadata (no token) is no longer treated as a secret file (doctor lists it as kept in place); `init` and updates replace the kit files in one step, so a reader or a crash never sees a half-written file; with `"vault_readable_by_agents": true` a vaulted folder that a tool replaced is quarantined like a file. Vendors Frugal-Bridge 2.69 (0c42853): an existing skill copy reached through a link (a linked SKILL.md, or a linked skills folder inside the tool's own folder) is never written through, while a linked skills folder still gets new skills and Frugal's own unchanged copies there stay updated; install keeps a skill copy you changed; uninstall keeps a linked SKILL.md and, behind a link, removes only files Frugal wrote.

## v1.4.0 (2026-12-15)
- Vendors Skeleton Base 1.9.0 (a49f7ed): a `.npmrc` or `.pypirc` file counts as a secret file only when its content holds a credential, so a plugin file that only names a registry is no longer reported or vaulted. New opt-in `"vault_readable_by_agents": true` in `engines.json`: watch quarantines a real secret file instead of vaulting it, and doctor reports it until it is cleared. Frugal-Bridge unchanged.

## v1.3.2 (2026-12-14)
- Vendors Skeleton Base 1.8.26 (5dfffb2): the plans register (`wiki/plans.md`) follows the plan files. The generated-pages run rewrites it only when its text would change (a plan's NOW Left or status, or a new or closed plan), never for a date line alone, and an error in that step never stops the daily run. Frugal-Bridge unchanged.

## v1.3.1 (2026-12-14)
- The off-site copy now takes one night from a backup folder that keeps dated nights (for example backups/hermes-db/2026-12-13), not the whole folder. Before, a folder of 3 nights went over the cap and no night was copied at all.

## v1.3.0 (2026-12-12)
- The off-site copy has a new flag, `install.py offsite --no-vault`: the vault is left out of the archive and is never read. The daily unit the installer writes now always passes it. Why: the user that runs the daily copy is not meant to read the vault, and the passphrase file is readable by that user, so a vault inside the archive would be a secret leak. A copy you start by hand without the flag still includes the vault, and restore works for archives with and without it.
- A file that cannot be read while packing the off-site copy (permission denied, for example) no longer fails the whole run after the copy was made. It is skipped and listed with its path and reason in a `WARN` line (so it shows in the journal), the count is saved in `offsite.json`, and the run exits 0 when the archive was written and read back complete.
- A `--no-vault` copy uses its own passphrase file (a new path, made when it is missing), never the older key path, and says clearly when a key file cannot be read. When that new key is made after the first copy, `check` reminds you to save it until `install.py offsite --key-saved`. Its archives are named `offsite-BASE-DATE.novault.tar.gz.EXT` (the kind after the date, where no base name can reach); they never rotate out the last hand-made copy that holds the vault. `check` and `status` say when the last copy skipped files. A copy where nothing at all could be read fails and keeps the older copies.

## v1.2.44 (2026-12-11)
- Vendors Skeleton Base 1.8.25 (44ba37e): robots never sweep a session's edit made during their run. tidy and watch commit only the text they wrote and checked, build only on the commit they started from, skip every file someone committed since, and keep hand notes in `wiki/index.md`. Known limits are listed in the Skeleton Base changelog. Frugal-Bridge unchanged.

## v1.2.43 (2026-12-11)
- Vendors Skeleton Base 1.8.24 (ae8c13b): base sessions never erase each other's work. When a tidy run fails its checks, it puts back only its own pages, and it keeps a copy of anything it replaces. tidy and watch commit only their own exact files, built in a private git index, so a session's staged or unfinished files are never swept. The generated `wiki/secrets.md` keeps a copy of hand edits. watch makes no commit for a collector run log alone. `projects prune --merged` keeps worktrees claimed on the work board. Frugal-Bridge unchanged.

## v1.2.42 (2026-12-11)
- Vendors Skeleton Base 1.8.23 (d541506), with 1.8.22: Claude Code's auto-memory notes (`engines/claude*/projects/*/memory/*.md`) are kept in the base's git (git only; secret-looking names still refused); `projects scan` skips linked worktrees and reads a `local_only` map; `watch` no longer commits when nothing real was connected; old connect backups are pruned; `wiki/secrets.md` has an "expires" column. 1.8.23: a vault entry marked `"fake": true` is skipped only when the file really is a vault-gate fake (content check); a real value there is an ERROR in doctor and is never re-vaulted. Frugal-Bridge unchanged.

## v1.2.41 (2026-12-11)
- Vendors Skeleton Base 1.8.21 (6ff342c): the Python 3.12/3.13 fix of 1.8.19 is now local to `brain.py` (its own
  Path class), so importing `brain.py` no longer changes `pathlib.Path` for the whole program. Frugal-Bridge
  unchanged (745e0c5).

## v1.2.40 (2026-12-11)
- Vendors Skeleton Base 1.8.20 (021e76c): `brain.py lint` skips pages with `status: superseded` or `archived` in the
  duplicate-facts check, and skips the size check for them and for pages that give a `size_ok:` reason. Frugal-Bridge
  unchanged (745e0c5).

## v1.2.39 (2026-12-11)
- Vendors Skeleton Base 1.8.19 (75e7693): the Python 3.12 fix (a small `Path.exists` / `is_dir` shim at the top of
  `brain.py`, with a test) and the CI tests workflow. Frugal-Bridge is re-vendored from its current main (745e0c5); its
  files did not change, only its manifest.

## v1.2.38 (2026-12-10)
- Vendors Skeleton Base 1.8.18 (d81ecfe): `watch` vaults a new secret file in a tool's folder (such as Hermes'
  `.env.bak-<time>`, written on each update) on its next pass, with no human step. It uses the same rule as `doctor`,
  moves one file at a time with a link left in its place (the path is never missing), writes the exact git and
  Syncthing deny lines, and logs one line per file. Mirror folders, links and files still being written are left.

## v1.2.37 (2026-12-10)
- Install and update build the base's products page (`wiki/products.md`) after they write the install record
  (`.mothership.json`). Before, the page was built during the steps (by the watch) from the previous record, so it
  showed the old release until the next daily run; a fresh install had no products page at all.
- The uninstall treats `wiki/products.md` and `wiki/server.md` (Skeleton Base 1.7.7+ generated pages) as product files,
  like the other generated pages (before, its safety net put them back from the archive).
- Vendors Frugal-Bridge 2.66 (e25afb0): its install records its own `release` in the base's `.kits.json` entry, so
  the products page reads Frugal-Bridge's release from Frugal-Bridge itself (The Mothership's record is the fallback);
  its real-Hermes plugin test follows Hermes's move of the delegation code to `agent/subagents/`.
- Vendors Skeleton Base 1.8.17 (e95146d): `check-public` can allow one old commit's history hit through a repo-local
  `.check-public-allow` (`<commit> <sha256 of the hit line>`; the same hit in another commit and any file still fail).
  This repo's `.check-public-allow` allows the co-author trailer email in d845cf2 (1.2.34), which is already public;
  no history rewrite (owner decision 2026-12-10).

## v1.2.36 (2026-12-09)
- Vendors Skeleton Base 1.8.16: `connect` links the base's skills into Claude Code's own skills folder
  (`~/.claude/skills`), so a new Claude Code setup sees them (before, Claude Code got none); the products page shows
  each product's release, not Frugal-Bridge's block format number.
- The install record (`.mothership.json` components) now holds each component's `release`, read from its own files
  (Frugal-Bridge 2.65 from kit/setup.py), so the base's products page shows Frugal-Bridge 2.65 instead of "6".

## v1.2.35 (2026-12-09)
- Vendors Skeleton Base 1.8.15 (535d416): `lint` also runs the base's own checks listed in `.brain/layout.json`
  `lint_checks` (for example a copy registry check), and `connect` links the base's skills into each tool instead of
  copying them, so tool copies can no longer drift from their source. The Skeleton tests now leave nothing behind in
  the real tool folders, and fail when they would.

## v1.2.34 (2026-12-09)
- Vendors Skeleton Base 1.8.14 (c7807b1): before Codex edits a file with apply_patch, a hook tells it which other
  sessions changed that file (facts only; Codex asks you once to trust the new hook). `recall-hook --tool hermes`
  exists but has no effect today and is not installed.
- Fix: `offsite --restore` with a wrong passphrase could hang forever (it waited on openssl's error text while
  openssl waited for us to read its output). It now stops at once and says the archive could not be opened.

## v1.2.33 (2026-12-09)
- Vendors Skeleton Base 1.8.13 (178b80b): recall also reads Claude Code subagent and Hermes sessions; a
  `recall-hook` tells Claude, before an edit, which other sessions changed that file (facts only); the MCP text names
  `recall`; `connect` keeps the same skill folders from any environment; doctor and the watcher warn when Codex
  sees a skill twice.
- Vendors Frugal-Bridge 2.65: Codex gets each Frugal skill once (no copy in its own skills folder when
  ~/.agents/skills is a skill root), so a fresh install has no duplicate-skill warning.

## v1.2.32 (2026-12-09)
- Vendors Skeleton Base 1.8.12 (07cd1f3): new `recall` command and MCP tool: what past Claude Code and Codex
  sessions asked, changed and ended with, from their own transcripts, 0 tokens; `--id`, `--file` (who changed a file).
  Whole private keys are now removed by redaction; the recall cache is git-ignored.

## v1.2.31 (2026-12-07)
- Vendors Skeleton Base 1.8.11 (18a7f3b): every Hermes profile gets the base's MCP server with its own id
  (`--tool hermes-<name>`), also profiles made later; doctor warns when a profile has no entry or a wrong id.

## v1.2.30 (2026-12-07)
- Vendors Skeleton Base 1.8.10: re-connect replaces the older MCP entry in YAML configs (Hermes, Goose) instead of
  adding a second one, and cleans the duplicate that 1.8.9 left (only the direct entries under `mcp_servers` are
  touched); an end-to-end test covers it. The index shows each page's summary instead of its title; no "split it"
  warning on generated pages; a fresh base's `wiki/me/` pages carry a summary.

## v1.2.29 (2026-12-07)
- Vendors Skeleton Base 1.8.9 (c290f99): any wiki page can say it is old (`status: superseded` + `superseded_by:`,
  `archived`, `valid_until:`) and lint checks it; a one-line `summary:` per page, shown in the index and the MCP;
  `consolidate` (and the weekly review) proposes merges, archives and link fixes and changes nothing; the MCP server
  explains the base's rules to any tool, knows which tool it serves (`--tool`, `whoami`) and stamps it on notes; a new
  wiki page with no frontmatter or in a new folder is stopped at write time; the weekly review lists changes to the
  rule files; new `base-connect` skill. Three Codex review rounds fixed.

## v1.2.28 (2026-12-06)
- Vendors Skeleton Base 1.8.8 (f9c9524; 1.8.7 + 1.8.8): the rules written into each tool say "one fact = one page" and "the base
  first, tool memory only a short copy"; the Board section is optional (`tasks_home: external`); new checks for
  plans/ (a plan needs a status and a NOW block; `plans_keep` for files kept on purpose), wiki/ folders not on the
  map page, and the map page markers; README.md allowed in raw/, wiki/ and agents/. 1.8.8: `plans_keep` only silences
  warnings (kept files stay in the plan list), plan status must be a template value, connect lists skipped skill files.

## v1.2.27 (2026-12-06)
- Vendors Skeleton Base 1.8.6 (45a34d0): the weekly review no longer writes the old wiki/log.md; `connect` skips
  .venv, node_modules and binary files and says how many it left out; a base can say its tasks live elsewhere
  (`tasks_home: external` in .brain/layout.json) and then lint stops new board cards; the review marks an old page
  as seen only after a good run.

## v1.2.26 (2026-12-06)
- Vendors Skeleton Base 1.8.5 (e71fd6d): one home per kind of information and one page per fact (rule in the
  AGENTS.md block, v2); `progress/agents.log` is the one change log (`wiki/log.md` = history); `lint` warns about the
  same sentence on two pages; the weekly review also checks the oldest `wiki/me` pages; `connect` copies whole skill
  folders (no .git, no file over 2 MB).

## v1.2.25 (2026-12-04)

- `update` also enables the timers of a base that keeps its units in `ops/systemd` (pinned): before, only the
  watcher was enabled there and the new review timer stayed off.

## v1.2.24 (2026-12-03)

- Skeleton Base 1.8.4 `4a89dee`: `search --transcripts` searches the AI tools' transcripts (read-only); a
  memory-note template and a rule that every saved fact says how it was checked; `review`, a weekly pass that
  compares recently changed `wiki/me` and `wiki/projects` pages with what the owner said and fixes or marks them.
- The installer also enables the Sunday `skeleton-base-review.timer` when the base's connect wrote it.

## v1.2.23 (2026-12-03)

- Skeleton Base 1.8.3: project plans without a status line get one from the file date (marked as such); doctor
  knows the folders the kit names itself and the owner's own `.brain/layout.json` list.

## v1.2.22 (2026-12-03)

- Skeleton Base 1.8.2 `b9aceed`: the Hermes rules size check reads `context_file_max_chars` from the config.yaml
  next to each SOUL.md (main and profiles), so no false "cut at 20,000" warning.

## v1.2.21 (2026-12-03)

- Skeleton Base 1.8.1 `4e0c23f`: `update` now upgrades a `tools/brain.py` that is an older release copied in by
  hand (before, its unrecorded hash made it look like the owner's edit, so 1.2.20 left brain.py at 1.7.9 while
  `.kits.json` said 1.8.0). The old copy is kept in `.brain/backups/`.

## v1.2.20 (2026-12-02)

- Skeleton Base 1.8.0 `5ee515a`: one plan per piece of work, made visible and checked. `templates/plan.md` (NOW
  block), `brain.py plans` writes `wiki/plans.md` (every plan of the base and of each project, open or done),
  `plans --close` refuses while Left still lists items, doctor warns on stale or unclear plans, a long hot.md, a
  recent project without a plan and unknown top folders, `brain.py plan-gate` (Claude Code PreToolUse hook) stops
  edits in a project with no plan, MCP tools `now`, `me`, `plans`. The guide says where each new thing goes.
  `wiki/plans.md` is owned by the product.

## v1.2.19 (2026-11-15)

- Skeleton Base 1.7.8 `4275d0e`: a pinned tool's old path keeps its guard (adopt, link moves and watch refuse it);
  Claude Code keeps its `~/.claude` link on purpose (the desktop app's SSH remote installs its server there and
  ignores CLAUDE_CONFIG_DIR), so doctor shows it as OK and `engine pin claude-code` refuses without --force; Remote
  Control runtime files are not vault candidates.

## v1.2.18 (2026-11-15)

- Vendors Skeleton Base 1.7.7 `7632773` (the 2026-11-15 general review: products and server pages, doctor checks on
  repos, dead links, merged worktrees, tracked-but-ignored files, project secrets; sessions and memories fixed; the
  parallel-sessions rule kept by updates) and Frugal-Bridge 2.46 `0d76b87` (rules load once in the base: a pointer
  block instead of a second full copy; one hook entry).
- `install.py offsite`: one encrypted archive of the vault, the base's registry files and the newest entry of each
  backup folder (capped, 500 MB by default; never the base itself) in a folder of its own outside the base (default
  `~/offsite-copy`, mode 700). Encrypted with `age` when it is installed, else `openssl` AES-256 (PBKDF2), using a
  passphrase file made on the first run (default `~/.config/the-mothership/offsite.key`, mode 600; refused inside
  the base, the vault or the off-site folder; its content is never printed). The archive is streamed into the
  cipher (no clear copy on disk) and read back with the passphrase file before it is kept. The newest 3 are kept.
  The first run prints the exact Syncthing steps for the other machine (send-only, or "Untrusted (Encrypted)") and
  writes `wiki/sops/restore.md` into the base (once; then it is yours). `offsite --restore ARCHIVE --to DIR` unpacks
  one archive into an empty folder; `docs/RESTORE.md` has the steps.
- A daily timer for it (`the-mothership-offsite.timer`) is written by install and not enabled; `offsite --timer`
  enables it after a first copy. `install.py check` warns (`WARN`, exit 0) when the newest copy is older than 2 days.
- `install.py boot-check` and `the-mothership-boot-check.service` (oneshot after boot, enabled with `--yes`): waits
  for a default route, runs `brain.py doctor` and `systemctl --user --failed`, adds the off-site warning, and sends
  the result to the base's notify command (`.brain/notify.json`) when one is set.
- Uninstall disables and removes these units and its off-site settings; the archives and the passphrase file stay.

## v1.2.17 (2026-11-15)

- Skeleton Base 1.7.6 `dbb3b2e`: `engine pin-units` removes every link into the base's unit folder, whoever made it,
  and `--workdir` gives units without one `WorkingDirectory=<base>`; doctor skips masked units.

## v1.2.16 (2026-11-14)

- Skeleton Base 1.7.5 `fc5b619`: everything starts in the base. Pinned units have no links left (connect writes its own
  units into the base's unit folder); doctor warns on a service that starts outside the base; an interactive shell
  opened in the home folder goes into the base (`connect --no-start-in-base` turns it off). connect and disconnect
  refuse a tool home variable that points outside the HOME they run for; disconnect writes the owner's lines back to
  Frugal-Bridge's user file, never a blank form.

## v1.2.15 (2026-11-14)

- Skeleton Base 1.7.4 `7323b49`: the base review. Sync scope "notes" (the Mac gets notes, not code) as the default;
  backups older than 30 days pruned; an owner guide (`wiki/how-this-base-works.md`), a session index, a memories page,
  a weekly review (Sunday, with an optional notify command), a dashboard with goals and Obsidian views, a generated
  glossary; no empty content folders; size warnings; `ingest --baseline`; tidy and the projects registry fixed.

## v1.2.14 (2026-11-14)

- Skeleton Base 1.7.3 `ba96868`: doctor finds the Syncthing drop-in in the base's unit folder; a pinned file path is
  guarded by a locked folder, which a program's atomic rename cannot replace. Tests scrub SYSTEMD_UNIT_PATH.

## v1.2.13 (2026-11-14)

- Skeleton Base 1.7.2 `abed2d4`: the rules block every tool loads says where new projects and files go
  (`<base>/projects/<name>/`, never ~ or a folder outside the base).

## v1.2.12 (2026-11-14)

- Skeleton Base 1.7.1 `4c3c649`: `engine pin claude-code` accepts `~/.claude.json` when its link goes through the base
  into the vault; doctor no longer reports a pinned desktop app folder (a guard file) as outside.

## v1.2.11 (2026-11-14)

- Skeleton Base 1.7.0 `9b61390` (with 1.6.9): no links at old paths where a setting exists. Secrets of every
  Chromium/Electron profile are vaulted; skills go into each tool's own folder; `engine pin` tells a tool its place in
  the base (Claude Code: CLAUDE_CONFIG_DIR everywhere; desktop apps: `--user-data-dir` in launchers) and guards the old
  path; `engine pin-units` gives systemd the base's unit folder (one sudo step); known tools' variables are set before
  they are installed, and watch adopts a new AI tool folder by itself.
- Frugal-Bridge 2.45 `aec9c59`: skills go into each tool's own folder (Codex: `$CODEX_HOME/skills`).
- Tests: connect's record `.brain/backups/engines-env.json` (shell files to put back on disconnect) is connect's own.

## v1.2.10 (2026-11-13)

- Skeleton Base 1.6.8 `4ec517a`: `~/.agents/skills` moves whole into the base behind a link; doctor scans the whole
  home (`~`, `~/.config`, `~/.local/{share,state,bin}`, user units, big product caches, Documents/Desktop/Downloads) and
  flags anything that is neither in the base nor carries a reason to stay outside; `engine adopt` for desktop apps and
  MCP folders and `engine adopt NAME --path DIR`; `engine adopt-units` moves real unit files into the base.

## v1.2.9 (2026-11-13)

- `update` restarts a running watcher (`systemctl --user try-restart` of the services after `enable --now`): before,
  the old code kept running in memory until the next reboot.
- Skeleton Base 1.6.7 `3ae8a3c`: mirrors registered by older releases for tools that are not installed are removed on
  connect and watch; connect removes its block from an absent tool's file by its markers (recorded or not, archived
  first); an empty folder of an absent tool goes; doctor no longer lists absent tools as outside the base; older
  generated skills copies count as connect's own.
- Frugal-Bridge 2.44 `7b868a6`: removing its block from an absent tool's file keeps a base block nested in it; the
  record of an absent tool is dropped, so it is no longer listed as wired.

## v1.2.8 (2026-11-13)

- `update` (and install) checks no longer crash after a tool is removed: Frugal-Bridge 2.43 drops the rules file from
  the record of a tool that is not installed, and the check now skips such records. `install.py` VERSION says 1.2.8
  (1.2.7 still said 1.2.6).

## v1.2.7 (2026-11-13)

- Every AI tool lives in the base from day one. Skeleton Base 1.6.6 `77eb181` is vendored: a tool counts as installed
  only from its program or a file it makes itself (never a folder connect writes into); connect writes nothing for a
  tool that is not installed and removes its own leftover block; no mirror of a source inside the base or of a tool
  that is not installed; doctor counts mirrors as outside the base; watch adopts a newly installed tool; `engine adopt`
  moves a tool without a setting into the base behind a symlink (Claude desktop app, `~/.agents/skills`), secrets to
  the vault, heavy folders kept out of git and Syncthing. Tests follow: a tool is proven by its own file, and connect's copies in `engines/agents-skills` are removed by disconnect.
- Frugal-Bridge 2.43 `bb786f5`: install never writes or keeps its rules for a tool that is not installed.

## v1.2.6 (2026-11-13)

- Tests leave nothing behind in TMPDIR: the-mothership's own temp dirs get a cleanup right after they are made, and
  Frugal-Bridge `24bee1c` is vendored (its proxy test and pytest basetemp are removed after a run). Skeleton Base
  unchanged (1.6.5).

## v1.2.5 (2026-11-13)

- `update` refreshes the user-level Frugal-Bridge install: it re-runs `install --global --hosts auto` every time instead
  of skipping it as "already installed; re-run by connect" (connect only adds tools that are new since its last run; it
  never refreshed the hook script or the hooks of tools already connected). The kit is the user's own (global.json
  `kit`, e.g. a developer checkout) only when its Frugal `RELEASE` is newer than the vendored one; a stale checkout with
  the same or no RELEASE gets the vendored kit. The output names the kit and release used. An own kit that is not used
  keeps its `kit` path in global.json.
- Frugal-Bridge vendored at release 2.42 (`7e212b2`, was `1180c57`): the CORE rule that a tool's built-in product
  identity is not a role or a name, and `RELEASE = "2.42"` (the number compared; `VERSION` stays the rules-block marker).
- A user's own kit path in global.json is no longer replaced by the payload path on a later update.
- Skeleton Base 1.6.5 (`ef3de8d`, was 1.6.4 `d424d7f`): with sync all on, Syncthing scans the base only on request,
  after Skeleton Base's content scan (folder watcher off, periodic rescan 0, set and restored through Syncthing's REST
  API; a drop-in scans before Syncthing starts); a failed scan puts a fail-closed lockdown block (`*`) at the top of the
  base's `.stignore` until a scan succeeds.

## v1.2.4 (2026-11-13)

- Frugal-Bridge `1180c57` vendored (was `b5d9998`): Codex usage is logged on `Stop` from the rollout's
  `token_usage_record` (Codex CLI 0.159 has no `PostModelRequest`), one count per model response with a per-session
  offset; the Codex `Stop` hook is installed beside `PostModelRequest`.
- Skeleton Base 1.6.4 (`d424d7f`) vendored (was 1.6.3 `4e8a73a`): sync all uses one "not scanned yet" rule for
  sync-scan and doctor, a scan rescans the ignore files it rewrote, doctor warns about pending files only past two
  watch cycles; the tests give every child process a scrubbed environment (no real tool config dirs).

## v1.2.3 (2026-11-13)

- Frugal-Bridge `b5d9998` vendored (was `3fee219`): the hook, Hermes plugin and proxy find a moved global home on their
  own (FRUGAL_HOME, else their own folder when `global.json` sits beside them, else `~/.frugal-bridge`), so hosts started
  without FRUGAL_HOME no longer re-create the old home; the real-Hermes test skips when the Hermes home is not a folder.
- Skeleton Base unchanged (1.6.3, `4e8a73a`).

## v1.2.2 (2026-11-13)

- Skeleton Base 1.6.3 (`4e8a73a`) vendored (was 1.6.2 `0c26c3d`): role rule (a tool's built-in product name is not a role;
  "who are you?" is answered from `agents/*.md`), `engine revault` (puts vault links back after a tool rewrote its secret
  file; `watch` runs it each pass), `doctor` knows guard files/links left by `engine adopt` and points to revault,
  `engine vault` takes the tool id, tests no longer read the real tool-home variables.
- Frugal-Bridge unchanged (`3fee219`).

## v1.2.1 (2026-11-13)

- Skeleton Base 1.6.2 (`0c26c3d`) vendored (was 1.6.0 `9d5991e`; 1.6.1 included): `engine vault` / `vault add` (secrets of an
  engine in one vault outside the base, symlinks left, rotating backups as one folder link, `undo`), `engine share` and
  `engine sync-all` with a gitleaks content gate, `doctor` vault checks, `wiki/secrets.md`, folders outside on purpose with reasons.
- Frugal-Bridge unchanged (`3fee219`).

## v1.2.0 (2026-11-12)

- Skeleton Base 1.6.0 (`9d5991e`) vendored (was 1.5.4 `84f6e79`): every tool's folder follows its own setting
  (`CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `HERMES_HOME`, ...), several folders of one tool (`connect --tool-dir`, shared
  registry `~/.config/ai-tool-dirs.d/`), `engines/` and `projects/` in the base with per-tool share rules for git and
  Syncthing, `engine adopt|release|mirror`, `projects move|clone`, `doctor`, pre-commit guard.
- Frugal-Bridge `3fee219` vendored (was `ed757f2`): hook state under `CLAUDE_CONFIG_DIR`, `install --global
  --tool-dir` / `--claude-config-dir`, the shared registry, a moved `FRUGAL_HOME` rewrites its hook paths.
- `install.py --tool-dir TOOL=DIR` / `--claude-config-dir DIR` (repeatable, kept for re-runs and updates): passed to
  both products. The uninstall snapshot also covers `OPENCLAW_STATE_DIR`, `COPILOT_HOME` and the extra dirs.
- Tests: a Claude Code config dir inside the base (never `~/.claude`, secrets ignored by git, byte-identical
  uninstall), a second Claude dir by option kept for re-runs, a bad `--tool-dir`; real matrix row
  `claude-relocated-config` (a-g PASS on `claude-haiku-5-5`).

## v1.1.5 (2026-11-11)

- Skeleton Base 1.5.4 (`84f6e79`) vendored (was 1.5.3 `21f5b59`): `tidy` waits for the watcher's writes (a page run
  holds the collector lock) and ignores the watcher's own generated writes, so a good page is no longer put back;
  `tidy` exits 0 when a page was put back (the systemd unit no longer shows `failed`); `file` records index lines and
  duplicates as done, and `watch` commits that bookkeeping. 4 regression tests in Skeleton Base.

## v1.1.4 (2026-11-11)

- Skeleton Base 1.5.3 (`21f5b59`) vendored: `brain.py file` also flags a small number change in the same place
  (1.5.1 -> 1.5.2, a port or a count) as a conflict.

## v1.1.3 (2026-11-11)

- Skeleton Base 1.5.2 (`2abbf49`) vendored (was 1.5.1 `a31a61a`): `brain.py file` no longer flags a false
  "negation" conflict. A "not" in another clause of a long memory is no longer compared against an unrelated
  page sentence; real flips and changed numbers stay flagged. 3 regression tests in Skeleton Base.

## v1.1.2 (2026-11-11)

- Skeleton Base 1.5.1 (`a31a61a`) vendored from GitHub (was 1.4.1 `e282bde`), with 1.5.0: `brain.py file` (collected
  memories filed on one page each by code, 0 tokens) and `brain.py tidy` (rare model pass with whichever agent CLI
  is installed). 1.5.1: every tool's pointer block says how it finds its role and name (own identity first, else
  the ONE `agents/` file whose `engines:` lists it, else no name and ask once; never a name from `wiki/me/`);
  `engines:` lists in role files; watcher `MemoryMax` 160M (40M OOM-killed the 1.5.0 watcher).
- Frugal-Bridge `ed757f2` vendored (was `a1e1ef9`): the main agent's name no longer comes from the user file; the
  start notice adds the base role file only on one safe match.
- install enables the tidy timer that Skeleton Base `connect` writes (`skeleton-base-tidy.timer`, with the watcher
  or `--timer`), only when the unit file exists; uninstall disables it with the others and `disconnect` removes the
  files. An upgrade from 1.1.1 adds it to the units it enabled.

## v1.1.1 (2026-11-11)

- Real tool x provider matrix: `tests/real/test_real_matrix.py` (opt-in `MOTHERSHIP_REAL=1`, never in CI). Each row
  runs a real tool in a fresh temporary HOME (its own minimal config and login or key), `install.py --yes`, real
  prompts from an unrelated folder, `collect`, `uninstall`, and checks from files: finds the base, writes it, its
  memory collected, Frugal rules + tier config vs `tiers.json`, HOME byte-identical except the tool's own files, and
  a real cheap-tier helper call where the tool has one. Results: [docs/REAL-MATRIX.md](docs/REAL-MATRIX.md).
- Skeleton Base 1.4.1 (`e282bde`) and Frugal-Bridge `a1e1ef9` vendored from GitHub, with the fixes those runs
  found: Claude Code helper tiers use the table's exact model (the `haiku` alias ran an older Haiku); the base's save
  step is one allowed command; "remember" goes to the base first; empty memory files are not collected.

## v1.1.0 (2026-11-11)

- Skeleton Base 1.4.0 (`e15a9a9`) vendored from GitHub (was 1.3.5 `e66997f`): one tool table (26 rows) for
  `connect`: one pointer block per tool in the file it loads, the base on each tool's own allow list, skills once
  in `~/.agents/skills`, more memory stores collected, `brain.py mcp` (stdio MCP server) and `connect --mcp`.
- Frugal-Bridge `25de157` vendored from GitHub (was `45a0440`): hosts table (24 tools), rules once per tool after the
  base block, hooks / JS plugins per tool, helper tiers with model **and** effort in each tool's own setting, usage
  log + `setup.py report`; and a fix: an uninstall after a re-run no longer brings back entries another kit removed
  in between (a disconnected base's hooks in `~/.claude/settings.json`).
- `install.py`: Frugal-Bridge's user-level install runs with `--hosts auto` (its table, installed tools only);
  `--mcp` is passed to the base's `connect` and kept for re-runs and `update`; new `report [DAYS]` command (Frugal's
  usage report); the summary and `status` list which tools each product set up; the plan says "every tool found".
  An already connected base is found through every rules file of Skeleton Base's tool table.
- README: "Which tools, which provider" points to both products' tool matrices.
- Tests: the test home has its tools' programs on PATH (claude, codex, gemini; Skeleton Base 1.4.0 and Frugal only
  count a tool by its program or own config file, `~/.gemini` alone is not Gemini CLI) and Hermes homes have a
  `config.yaml`; new: every found tool (also Qwen Code, opencode) connected with `--mcp` and Frugal's hosts, re-run
  identical, uninstall byte-identical; dry-run plan; `report` (56 tests).

## v1.0.9 (2026-11-11)

- Frugal-Bridge `45a0440` vendored from GitHub (was `7e4cf9e`): new `frugal-tiers` plugin gives each helper a
  cheap / mid / top model from Frugal's routing table, mapped to the parent's provider (tools with a delegation
  backend, e.g. Hermes). It is copied with the other plugin; turning it on stays the user's step (setup prints the
  two commands and the undo). Uninstall removes only its files and puts `delegation.backend` back when it still
  names `frugal-tiers`. The rules now tell agents to pass the tier's model on a subagent call.

## v1.0.8 (2026-11-11)

- Frugal-Bridge `7e4cf9e` vendored from GitHub (was `16a2b9c`): its adapters (Hermes plugin, hooks, proxy) now name
  the start files in every install order. The knowledge base is found the same way Frugal's setup finds it, fresh
  each session (a base connected or removed later is used without re-installing), and a folder slot such as
  `wiki/me/` is listed as its `.md` files. Before, the Hermes plugin gave no start hint after a user-level install.
- Test: after one install the copied Hermes plugin names the base's `hot.md` and every `wiki/me/*.md`, also for a
  base path with spaces.

## v1.0.7 (2026-11-11)

- Frugal-Bridge `16a2b9c` vendored from GitHub (was `3c86a64`): its tests run with an isolated HOME/FRUGAL_HOME (conftest), so a real install on the machine can't change a result. No code change.

## v1.0.6 (2026-11-11)

- Skeleton Base 1.3.5 (`e66997f`) vendored from GitHub (was `64acace`): `connect` lets every tool read and write
  the base from any folder through its own allow list (Claude Code, Codex, Gemini CLI, Qwen Code, opencode),
  recorded and removed by the base.
- The Mothership no longer adds the base to Claude Code's `additionalDirectories` itself (it was Claude-only and
  could leave two owners for one entry). An entry an older Mothership added is handed over to the base on the
  next install run; uninstall of old records still removes it. `check` now checks every tool's allow list the base
  recorded.
- Test: one entry, owned by the base, old record handed over, `check` sees a lost entry, uninstall gives the home
  back byte-identical (52 tests).

## v1.0.5 (2026-11-11)

- Frugal-Bridge `3c86a64` vendored from GitHub (was `4920444`): its uninstall never loses user data (only unchanged own files removed, edited blocks saved to `kept/`) and leaves no empty leftovers.
- Test: the vendored Frugal-Bridge suite check accepts any test count with 0 failed.

## v1.0.4 (2026-11-11)

Uninstall keeps your data (owner rule: removing The Mothership or Skeleton Base never loses the user's data).

- Skeleton Base 1.3.4 (`64acace`) vendored from GitHub (was `81ca8ed`): its own uninstall backs up first and keeps
  edited maps, edits inside its blocks and your settings layout.
- `uninstall` stops the watcher, then writes a full backup of the base (`.git`, dotfiles) to
  `~/skeleton-base-backups/NAME-YYYYmmdd-HHMMSS.tar.gz` (mode 600, folder 700), checks it, prints its path and a
  restore command; a failed backup stops the uninstall with nothing changed. `--backup-dir DIR`, `--no-backup`.
- `--purge` needs the base's folder name typed (or `--yes-purge-NAME`; `--confirm-purge` takes the name or the
  path), refuses `--no-backup`, and backs up first. Before: it took the full path and deleted with no backup.
- Fixed data-loss paths found in the audit:
  - the empty-folder sweep after uninstall/rollback also removed empty folders inside `.git` (e.g. `refs/tags`)
    and folders that were in the base before the install: now never inside `.git`, never a folder that was there
    before (`base_dirs_before`);
  - backup copies made by the products (`.brain/backups/`, `.frugal-bridge/backup/`, `.base-folder/backup/`,
    `~/.frugal-bridge/backup/`) were deleted: now moved into `NAME-product-backups-TIME.tar.gz` (mode 600);
  - `update` (Frugal-Bridge's project install) overwrote Frugal-Bridge skill files you edited in
    `.claude/skills/`, and its uninstall removed them: both now keep your version;
  - a Skeleton Base map you edited made `update` fail (map exit code): the map step is a note now;
  - a failed install into an existing non-empty folder: that folder is backed up first; rollback leaves it
    byte-identical (product backups are moved out);
  - `originals/` (your settings from before the install) is kept when one of them could not be put back.
- Safety net: after the products' uninstall, any file that was in the base, is gone and is not a product file byte
  for byte is put back from the backup archive.
- After uninstall: what was kept and where (per folder, git history) and how to re-open or reinstall.
- Tests: 51 (50 by default + the opt-in real Claude Code test). 7 new: a rich base (pages, raw incl. collected
  and sqlite-sourced items, cards, edited template/agent/map/Frugal skill, `hot.md`, `progress/agents.log`, user
  text in `AGENTS.md`, 3 git commits, `.brain` state, unknown files, a symlink) through `update` and `uninstall`:
  every user file byte-identical, git intact, archive mode 600 restores the exact tree, home back, reinstall adopts
  without loss or duplication; purge without the name refuses, with it backs up first; `--no-backup`; backup
  failure stops; failed-install rollback keeps an existing folder byte-identical (5 steps); a faulty product
  uninstall is caught by the safety net; disconnect changes nothing in the base but `.kits.json`. Home trees in
  tests skip `~/skeleton-base-backups` (checked by these tests).

## v1.0.3 (2026-11-11)

- Skeleton Base 1.3.3 (`81ca8ed`) and Frugal-Bridge 6 (`4920444`) vendored from GitHub (were `d036212` and
  `a84e5ec`); nothing excluded.
- Frugal-Bridge finds the base without a tool rules file (`--base`, the base's pointer file
  `~/.config/skeleton-base/base`, its systemd units): a home whose only tool is Hermes without `SOUL.md` now has one
  user file, the base. Skeleton Base writes and removes the pointer file with `connect` / `disconnect`.
- Skeleton Base `disconnect` (when Frugal-Bridge still uses the base) removes everything Frugal-Bridge could find
  it from, then makes it forget the base and re-runs it, so it really goes back to its own user file.
- Tests: 44 (43 by default + the opt-in real Claude Code test); the Hermes-without-`SOUL.md` test now also checks
  the pointer file and that Frugal-Bridge uses the base (no `~/.frugal-bridge/USER.md`).

## v1.0.2 (2026-11-11)

- Frugal-Bridge 6 (`a84e5ec`) vendored from GitHub (was `c2841b1`); Skeleton Base 1.3.2 (`d036212`) unchanged.
- Frugal-Bridge ships complete: its `README.md`, `LICENSE` (MIT notice) and `docs/DESIGN.md` are no longer left
  out (`excluded` is empty for both components). `LICENSE` and `README.md` name both components' own MIT licenses.
- Base paths with spaces now work with Frugal-Bridge too: the vendored one reads the quoted `Path:` line. The
  installer still refuses such a path, before writing anything, when the Frugal-Bridge kit it would use has no
  `parse_base_path` (older kit).
- A Hermes folder without `SOUL.md` stays without it after install and uninstall (Frugal-Bridge no longer creates
  it; it says what to do instead).
- Tests: 44 (was 41; 43 run by default, the real Claude Code test is opt-in): install + uninstall with a base
  path containing spaces and Frugal-Bridge (byte-identical, re-run byte-identical), refusal with an older
  Frugal-Bridge, Hermes without `SOUL.md`.

## v1.0.1 (2026-11-11)

- Skeleton Base 1.3.2 (`d036212`) vendored from GitHub; Frugal-Bridge 6 (`c2841b1`) unchanged.
- A tool installed later gets both blocks (base first) from the watcher alone: Skeleton Base 1.3.2 runs
  Frugal-Bridge's `install --global --hosts TOOL` for it.
- Adopting an existing base never downgrades it: a base whose Skeleton Base release is newer than the vendored one
  is kept as it is (said in the plan and the summary, recorded as `base_kept` in `.mothership.json`); `--force`
  installs the vendored version over it. Also for `update`.
- Lint findings in your own pages are warnings: `install` exits 0 and lists them (`WARN lint: ...`); `check` lists
  them too and exits 1 only for install problems (missing blocks, block order, watcher stopped, lock mismatch,
  Frugal-Bridge checks).
- Base paths with spaces: allowed with `--no-frugal` (Skeleton Base quotes them everywhere); with Frugal-Bridge
  still refused before anything is written, because the vendored Frugal-Bridge reads the path only up to the first
  space. An already connected base is found from a quoted `Path:` line too.
- Tests: 41 (was 37), plus the opt-in real Claude Code test.

## v1.0.0 (2026-11-11)

First release.

- `install.py`: one install for Skeleton Base 1.3.1 (`d952670`) and Frugal-Bridge 6 (`c2841b1`), vendored at
  pinned commits and checked against `components.lock` (sha256 manifest per component) before anything is written.
- Order from the products' coexistence contract: base, Frugal-Bridge in the base, connect (user-level pointer
  blocks, hooks, systemd user units), Frugal-Bridge `install --global` using the base as its only user file.
- Claude Code can read the base from any folder (`permissions.additionalDirectories`, recorded and removed again).
- Frugal-Bridge's `global.json` gets a `kit` path to a stable copy, so the base's watcher can re-run its setup
  without any environment variable.
- `check`, `status`, `update`, `uninstall` (`--keep-backups`, `--purge` with confirmation).
- Existing Skeleton Base or Frugal-Bridge installs are adopted (Frugal-Bridge `USER.md` merged into `wiki/me/`).
- Idempotent (re-run is byte-identical), rollback on failure during a first install, resume after an interrupted
  install, uninstall restores your files byte for byte (JSON settings keep their original layout).
- `tools/update-components.py` re-vendors from GitHub or a local path and rewrites the lock.
- Tests: `python3 -m unittest` (isolated HOME), including both products' own suites from the vendored copies.
