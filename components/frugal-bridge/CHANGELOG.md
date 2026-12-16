# Changelog

## 2.69 - 2026-12-16
- A skills folder reached through a link (for example `~/.agents/skills` linked to a knowledge base's own folder) gets new skills again on install (2.68 wrote none there); a file that already exists behind a link is still never changed. A skill Frugal itself wrote there is still updated on later installs; uninstall there removes only files Frugal wrote.

## 2.68 - 2026-12-15
- A skill copy reached through a link (the SKILL.md file or a linked skills folder) is never written through, and a project install now keeps a skill copy you changed, like a global install.

## 2.67 - 2026-12-15
- copy_skills keeps a skill copy you changed after Frugal wrote it: the kit's new text is not written over it (the log says so; delete the file to take the kit's).
