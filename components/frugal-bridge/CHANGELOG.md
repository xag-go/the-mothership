# Changelog

## 2.70 - 2026-12-16
- A tool config reached through a link (for example a CLAUDE.md linked to another file) is seen as one file, so Frugal's block is no longer dropped. Codex tiers are skipped, not failed, when the Codex config names no model (for example a custom model provider).
- Install checks first that it can write every file it will change (plugin files too) and stops before changing anything if not; a failed install still records what it wrote, so uninstall can undo it. Uninstall gives back the original files without Frugal's own lines, keeps skills you edited, and refuses a FRUGAL_HOME outside your home folder unless --allow-frugal-home-outside-home is given.
- The install check now matches what it will really write: files it leaves unchanged (even read-only), links in plugin folders (kept, never written through) and rules files of tools that are gone. A default ~/.frugal-bridge that is a link outside your home folder is refused like a FRUGAL_HOME outside it.
- Removing an old skill copy that is no longer needed is best effort: one that cannot be removed stays, is logged, and never stops the install.
- install and uninstall refuse a FRUGAL_HOME that is your home folder (or a parent of it) or an existing folder with files but no Frugal-Bridge marker or ledger (install adds a permanent .frugal-bridge-home marker); uninstall keeps a RULES.md, hook or once/ file you changed.

## 2.69 - 2026-12-16
- A skills folder reached through a link (for example `~/.agents/skills` linked to a knowledge base's own folder) gets new skills again on install (2.68 wrote none there); a file that already exists behind a link is still never changed. A skill Frugal itself wrote there is still updated on later installs; uninstall there removes only files Frugal wrote.

## 2.68 - 2026-12-15
- A skill copy reached through a link (the SKILL.md file or a linked skills folder) is never written through, and a project install now keeps a skill copy you changed, like a global install.

## 2.67 - 2026-12-15
- copy_skills keeps a skill copy you changed after Frugal wrote it: the kit's new text is not written over it (the log says so; delete the file to take the kit's).
