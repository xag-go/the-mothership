#!/usr/bin/env python3
"""Frugal-Bridge setup: install / uninstall / check the kit in a project folder, following the coexistence contract
(docs/COEXISTENCE.md): marked blocks only, `.kits.json` registry, slots owned by a base folder when
present, key-level JSON merge for host settings, idempotent, reversible, backups of every touched file.

  python3 setup.py install   --global [--hosts auto|<tool>,<tool>...] [--base DIR]   (tools: kit/hosts.py)   (every project)
        [--claude-config-dir DIR] [--tool-dir TOOL=DIR]   (repeatable: a second config dir of a tool; also read from
        ~/.config/ai-tool-dirs.d/*.json and ~/.config/claude-code-dirs.d/*.json, and remembered in global.json)
  python3 setup.py uninstall --global
  python3 setup.py check     --global
  python3 setup.py report    [days]      (token usage of every tool Frugal logs: hooks, plugins, proxy)
  python3 setup.py install   <dir> [--hosts auto|claude-code,gemini,hermes,none] [--hermes-home PATH]   (one folder)
  python3 setup.py uninstall <dir>
  python3 setup.py check     <dir>

--global (recommended): the rules go into each agent tool's own user-level instruction file, so they apply in every
folder and every new session with nothing more to do; hooks/skills/plugin are installed at user level too. The user
file lives in ~/.frugal-bridge/USER.md (FRUGAL_HOME to move it). Per-project files (PROGRESS, PROJECT, DECISIONS) are
created in a project only when there is something to put in them.
A knowledge base that has a folder install too gets the rules once: while --global serves it, its AGENTS.md block is a
short pointer (whole text in <base>/.frugal-bridge/RULES.md) and its .claude/settings.json has no Frugal hook entry.

The rules (AGENTS.md block, pointer files, skills, templates) work with any agent. The adapter is picked
automatically (`--hosts auto`, the default): for every agent tool found it uses the strongest way that tool allows —
session/prompt hooks, a plugin, or (tools with a configurable API base URL) the local proxy, which setup only
suggests. Plugin-based tools get the plugin copied; enabling it (it restarts that tool's gateway) is left to the user.
"""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sys

KIT = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(KIT)
sys.path.insert(0, KIT)
import hosts as HOSTS  # noqa: E402  (kit/hosts.py: the table of agent tools)
VERSION = "6"          # rules-block marker (changes only when the block format changes)
RELEASE = "2.69"       # the Frugal-Bridge release: what install --global and the base compare
START, END = "<!-- frugal-bridge:start v{v} -->", "<!-- frugal-bridge:end -->"
START_RE = re.compile(r"<!-- frugal-bridge:start v[^>]*-->")
BASE_END = "<!-- base-folder:end -->"
POINTER = "@AGENTS.md"
READS_SHARED_TOO = ("codex",)   # tools that read ~/.agents/skills besides their own skills folder
CODEX_LIMIT = 32 * 1024     # Codex default project_doc_max_bytes
SOFT_LIMIT = 24 * 1024
LINE_ADVICE = 200           # Anthropic: keep a CLAUDE.md under ~200 lines (longer = more tokens, rules followed less)


def line_note(txt, name):
    """A note (never a failure) when an always-loaded rules file is past the advised length; '' otherwise."""
    n = len((txt or "").splitlines())
    if n <= LINE_ADVICE:
        return ""
    return (f"  note: {name} has {n} lines, over the ~{LINE_ADVICE} advised; it loads in every session. "
            f"Shorten only with a test (AGENTS.md section 8): quality first")
HOOK_MARK = ".frugal-bridge/frugal_hook.py"   # old-style marker (path), still recognised for upgrades
HOOK_TAG = "# frugal-bridge-hook"                # stable marker: independent of folder names (FRUGAL_HOME, project)
HOOK_FILE = "frugal_hook.py"
DEFAULT_SLOTS = {"user": "USER.md", "now": "PROGRESS.md", "decisions": "DECISIONS.md", "map": "MAP.md", "sources": "sources/"}
SLOT_TEMPLATES = {"user": "USER.md", "now": "PROGRESS.md", "decisions": "DECISIONS.md"}
# One copy of the rules per session. A knowledge base with its own install that is also the base of the user-level
# install would load them twice (each tool's user-level rules file + the base's AGENTS.md). While the user-level
# install serves the base, the base's block is this pointer and the whole text sits in RULES_FILE inside the base
# (a relative path: every tool that can read the folder can read it, also one the user-level install did not wire).
RULES_FILE = ".frugal-bridge/RULES.md"
RULES_POINTER = """# Frugal-Bridge CORE rules: loaded once
The Frugal-Bridge CORE rules (token use + quality) are not repeated in this file: your tool's own user-level rules
file holds them, so they are already in your context. Only if the heading "AGENTS.md — Frugal-Bridge CORE rules" is
nowhere in your context: read `.frugal-bridge/RULES.md` in this folder now (the same text) and follow it."""


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def read(p):
    return open(p, encoding="utf-8").read() if os.path.exists(p) else None


def through_link(p, root):
    """True when writing p would go through a link at or below root: p itself, or a folder between root and p, is a
    symlink. Links above root (e.g. /home -> /var/home, ~/.claude -> a config folder elsewhere) do not count.
    A skill linked to one shared copy (e.g. a knowledge base's own skills/) must never be written through.
    Callers check it only for a file that EXISTS (2.69): a new skill file may be created in a linked folder (e.g. an
    adopted ~/.agents/skills -> <base>/engines/agents-skills), an existing one reached through a link is never changed."""
    root = os.path.abspath(root)
    return os.path.realpath(p) != os.path.join(os.path.realpath(root), os.path.relpath(os.path.abspath(p), root))


def write(p, text):
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


HOOK_TOOLS = {"claude-code": ("claude", ".claude", ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")),
              "gemini": ("gemini", ".gemini", ("GEMINI_CLI",))}
PLUGIN_TOOLS = {"hermes": ("hermes", None, ("HERMES_HOME", "HERMES_AGENT"))}
PLUGINS = ("frugal-bridge", "frugal-tiers")   # Hermes-style plugins copied for a plugin tool (enabling = user step)
TIERS_BACKEND = "frugal-tiers"                 # the delegation backend the frugal-tiers plugin registers


def _yaml_key(text, section, key):
    """Raw value of a top-level `section:` -> `key:` in a simple YAML file (stdlib only; None when absent).
    A block list under the key is returned as a list."""
    lines = (text or "").splitlines()
    try:
        i = next(n for n, ln in enumerate(lines) if re.match(rf"^{re.escape(section)}:\s*(#.*)?$", ln))
    except StopIteration:
        return None
    ind = None
    for n in range(i + 1, len(lines)):
        ln = lines[n]
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        cur = len(ln) - len(ln.lstrip())
        if cur == 0:
            return None
        ind = cur if ind is None else ind
        if cur != ind:
            continue
        m = re.match(rf"^\s*{re.escape(key)}:\s*(.*?)\s*(#.*)?$", ln)
        if not m:
            continue
        v = m.group(1)
        if v:
            return v.strip("'\"")
        items = []
        for ln2 in lines[n + 1:]:
            if not ln2.strip() or ln2.lstrip().startswith("#"):
                continue
            if (len(ln2) - len(ln2.lstrip())) <= ind and not ln2.lstrip().startswith("- "):
                break
            if ln2.lstrip().startswith("- "):
                items.append(ln2.lstrip()[2:].split("#")[0].strip().strip("'\""))
        return items
    return None


def hermes_backend(home):
    """delegation.backend in a Hermes-style home's config.yaml ('default' when unset)."""
    v = _yaml_key(read(os.path.join(home, "config.yaml")), "delegation", "backend")
    return v if isinstance(v, str) and v else "default"


def hermes_plugin_enabled(home, name):
    v = _yaml_key(read(os.path.join(home, "config.yaml")), "plugins", "enabled")
    if isinstance(v, str):
        v = [x.strip().strip("'\"") for x in v.strip("[]").split(",")]
    return name in (v or [])


PROXY_TOOLS = ("codex", "cursor-agent", "opencode", "aider", "goose", "continue", "crush", "amp")


def detect(project):
    """Agent tools present on this machine / in this project. Returns (hosts for setup, tools that could use the proxy)."""
    found = []
    for name, (binary, folder, envs) in {**HOOK_TOOLS, **PLUGIN_TOOLS}.items():
        if (any(os.environ.get(e) for e in envs) or shutil.which(binary)
                or (folder and os.path.isdir(os.path.join(project, folder)))):
            found.append(name)
    proxy = [b for b in PROXY_TOOLS if shutil.which(b)]
    return found, proxy


def hermes_cap(rules_file, cap):
    """Hermes reads `context_file_max_chars` from its config.yaml next to SOUL.md; when the owner set it, that is
    the real limit (newer Hermes also raises the 20000 floor from the model's window when it is not set)."""
    txt = read(os.path.join(os.path.dirname(rules_file), "config.yaml")) or ""
    m = re.search(r"^context_file_max_chars:\s*(\d+)\s*(?:#.*)?$", txt, re.M)
    return (cap[0], int(m.group(1)), "context_file_max_chars in config.yaml") if m else cap


class Setup:
    def __init__(self, d):
        self.d = os.path.abspath(d)
        self.backup_dir = None
        self.log = []
        self._modes = {}

    # ---------------------------------------------------------------- helpers
    def p(self, rel):
        return os.path.join(self.d, rel)

    def backup(self, rel):
        src = self.p(rel)
        if not os.path.exists(src):
            return
        if not self.backup_dir:
            self.backup_dir = self.p(f".frugal-bridge/backup/{dt.datetime.now():%Y%m%d-%H%M%S-%f}")
        dst = os.path.join(self.backup_dir, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)

    def kits(self):
        t = read(self.p(".kits.json"))
        try:
            return json.loads(t) if t else {}
        except json.JSONDecodeError:
            raise SystemExit(".kits.json is not valid JSON; fix it by hand first (nothing changed).")

    def save_kits(self, k):
        new = json.dumps(k, indent=2, ensure_ascii=False) + "\n"
        if read(self.p(".kits.json")) != new:
            self.backup(".kits.json"); write(self.p(".kits.json"), new)

    def change(self, rel, new):
        """Write rel only if content differs (keeps re-runs byte-identical)."""
        if read(self.p(rel)) == new:
            return False
        self.backup(rel); write(self.p(rel), new); self.log.append(f"wrote {rel}")
        return True

    @staticmethod
    def find_block(text):
        if not text:
            return None
        m = START_RE.search(text)
        if not m:
            return None
        e = text.find(END, m.end())
        return (m.start(), e + len(END)) if e >= 0 else None

    def strip_block(self, text, mode=None):
        """Remove our block and exactly the separators put_block added (mode recorded at install)."""
        r = self.find_block(text)
        if not r:
            return text, False
        a, b = r
        mode = mode or "append"
        if mode == "new":
            if text[b:b + 1] == "\n":
                b += 1
        elif mode == "after-base":
            if text[a - 2:a] == "\n\n":
                a -= 2
        else:  # append / append-noeol
            if text[b:b + 1] == "\n":
                b += 1
            if text[a - 1:a] == "\n":
                a -= 1
            if mode == "append-noeol" and text[a - 1:a] == "\n":
                a -= 1
        return text[:a] + text[b:], True

    def core(self, body):
        return f"{START.format(v=VERSION)}\n{body.rstrip()}\n{END}"

    # ---------------------------------------------------------------- never lose the user's data
    def note_written(self, path):
        """Remember what we wrote (sha), so uninstall deletes only our unchanged files."""
        w = getattr(self, "written", None)
        if w is None:
            w = self.written = {}
        if os.path.isfile(path):
            w[os.path.abspath(path)] = sha(open(path, "rb").read())

    def user_changed_copy(self, f):
        """True when f holds other bytes than the ones Frugal recorded writing there (the user edited it later).
        Records: the global registry (self.r), a project's last install (self.prev_written) and this run.
        No record for f (never written by Frugal, or an old install without one): False, so it is written as before."""
        if not os.path.isfile(f):
            return False
        rec = {**((getattr(self, "r", None) or {}).get("written") or {}), **(getattr(self, "prev_written", None) or {}),
               **(getattr(self, "written", None) or {})}
        known = rec.get(os.path.abspath(f))
        return known is not None and sha(open(f, "rb").read()) != known

    def ours_unchanged(self, f):
        """True when f is a plain file (not itself a link) whose bytes are exactly what Frugal recorded writing there:
        Frugal's own unchanged copy, which it may update even when a folder above it is a link (2.69 review SHOULD-1)."""
        if os.path.islink(f) or not os.path.isfile(f):
            return False
        rec = {**((getattr(self, "r", None) or {}).get("written") or {}), **(getattr(self, "prev_written", None) or {}),
               **(getattr(self, "written", None) or {})}
        known = rec.get(os.path.abspath(f))
        return known is not None and sha(open(f, "rb").read()) == known

    def copy_plugins(self, home, remember=False):
        """Copy every Frugal plugin into <home>/plugins/. Returns the frugal-bridge plugin path (registry key)."""
        for name in PLUGINS:
            dst = os.path.join(home, "plugins", name)
            if remember:
                self.remember_dirs(os.path.join(dst, "x"))
            self.copy_tree(os.path.join(ROOT, "adapter", "plugin", name), dst)
        return os.path.join(home, "plugins", PLUGINS[0])

    def remove_plugins(self, first_plugin, written, home=None):
        """Remove our plugin copies (first_plugin = the recorded frugal-bridge path; the others sit beside it)."""
        kept, pdir = [], os.path.dirname(first_plugin)
        for name in PLUGINS:
            kept += self.remove_copy(os.path.join(pdir, name), os.path.join(ROOT, "adapter", "plugin", name), written,
                                     home)
        return kept

    def restore_backend(self, home, prev):
        """After the plugin is gone, a delegation.backend still naming it would fail every delegate_task closed:
        put back the value from before (via the tool's own config command), else print the command."""
        if hermes_backend(home) != TIERS_BACKEND:
            return
        prev = prev if prev and prev != TIERS_BACKEND else "default"
        cmd = ["hermes", "config", "set", "delegation.backend", prev]
        ok, exe = False, shutil.which("hermes")
        if exe:
            import subprocess
            try:
                ok = subprocess.run([exe] + cmd[1:], env={**os.environ, "HERMES_HOME": home}, capture_output=True,
                                    timeout=120).returncode == 0 and hermes_backend(home) == prev
            except (OSError, subprocess.SubprocessError):
                ok = False
        self.log.append(f"delegation.backend restored to {prev} ({home})" if ok else
                        f"delegation.backend still names {TIERS_BACKEND}: run  HERMES_HOME={home} {' '.join(cmd)}")
        self.log.append(f"if you enabled it, also run: hermes plugins disable {TIERS_BACKEND}")

    def copy_tree(self, src, dst):
        shutil.copytree(src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        for root, _, files in os.walk(dst):
            for f in files:
                if os.path.exists(os.path.join(src, os.path.relpath(os.path.join(root, f), dst))):
                    self.note_written(os.path.join(root, f))

    def remove_copy(self, dst, src, written, home=None):
        """Delete our files under dst (unchanged since we wrote them, or identical to the kit's copy) and folders left
        empty; keep anything the user changed or added. Returns the kept paths."""
        kept = []
        if os.path.islink(dst) or not os.path.isdir(dst):
            return kept      # a link to a shared copy is the owner's: never delete through it
        for root, dirs, files in os.walk(dst, topdown=False):
            for f in files:
                p = os.path.join(root, f)
                if os.path.islink(p):
                    kept.append(p)       # a file linked to a shared copy is the owner's: never remove the link
                    continue
                s_ = os.path.join(src, os.path.relpath(p, dst))
                h = sha(open(p, "rb").read())
                # reached through a link at or below the tool's home: only a recorded write is ours (2.69)
                linked = through_link(p, home) if home else os.path.realpath(p) != os.path.abspath(p)
                ours = (h == written.get(os.path.abspath(p))
                        or (not linked and os.path.isfile(s_) and h == sha(open(s_, "rb").read()))
                        or "__pycache__" in p.split(os.sep) or f.endswith(".pyc"))
                if ours:
                    os.remove(p)
                else:
                    kept.append(p)
            if not os.listdir(root):
                os.rmdir(root)
        return kept

    def keep_edited_block(self, path, text, block_shas, keep_dir):
        """Our block was edited by the user: save its text before removing it. Returns the saved file or None."""
        r = self.find_block(text)
        if not r:
            return None
        blk = text[r[0]:r[1]]
        if not block_shas or sha(blk) in block_shas:
            return None
        os.makedirs(keep_dir, exist_ok=True)
        out = os.path.join(keep_dir, os.path.abspath(path).strip(os.sep).replace(os.sep, "_") + ".block.md")
        write(out, blk + "\n")
        return out

    def block_sha_of(self, path):
        t = read(path) or ""
        r = self.find_block(t)
        return sha(t[r[0]:r[1]]) if r else None

    def put_block(self, rel, body, after_base=True):
        """Insert or replace our block; returns the placement mode (stored in .kits.json for exact removal)."""
        old = read(self.p(rel))
        core = self.core(body)
        r = self.find_block(old)
        modes = self._modes
        if r:  # replace in place, keep the recorded mode
            new = old[:r[0]] + core + old[r[1]:]
            self.change(rel, new)
            return modes.get(rel, "append")
        if not old:
            mode, new = "new", core + "\n"
        elif after_base and BASE_END in old:
            i = old.index(BASE_END) + len(BASE_END)
            mode, new = "after-base", old[:i] + "\n\n" + core + old[i:]
        elif old.endswith("\n"):
            mode, new = "append", old + "\n" + core + "\n"
        else:
            mode, new = "append-noeol", old + "\n\n" + core + "\n"
        self.change(rel, new)
        return mode

    # ---------------------------------------------------------------- one copy of the rules, one hook entry
    def global_cover(self):
        """The user-level install's registry ($FRUGAL_HOME/global.json) when this folder is the knowledge base it
        serves and it wrote the rules for at least one tool; else None. Any other folder is never "covered": a
        project's files travel with the project (git, other people, other machines), so its install stays whole."""
        try:
            r = json.loads(read(os.path.join(frugal_home(), "global.json")) or "{}")
        except (json.JSONDecodeError, OSError):
            return None
        b = r.get("base") if isinstance(r, dict) else None
        if not b or not isinstance(b, str) or os.path.realpath(b) != os.path.realpath(self.d):
            return None
        tools = r.get("tools") or {}
        return r if any(i.get("file") or i.get("rules_copy") for i in tools.values() if isinstance(i, dict)) else None

    @staticmethod
    def rules_text():
        return open(os.path.join(KIT, "AGENTS.md")).read() + "\n\n" + open(os.path.join(KIT, "ROUTING.md")).read()

    def put_rules(self, me):
        """The rules block of this folder's AGENTS.md: the whole text, or (the user-level install serves this base)
        the short pointer plus the whole text in RULES_FILE. Returns (mode, sha of RULES_FILE or None)."""
        full = self.rules_text()
        if self.global_cover():
            text = full.rstrip() + "\n"
            self.change(RULES_FILE, text)
            self._modes["AGENTS.md"] = self.put_block("AGENTS.md", RULES_POINTER)
            return "pointer", sha(text)
        self._modes["AGENTS.md"] = self.put_block("AGENTS.md", full)
        self.drop_rules_file(me)
        return "full", None

    def drop_rules_file(self, me):
        """Remove RULES_FILE when it is ours and unchanged; a file the user changed is kept."""
        f = self.p(RULES_FILE)
        cur = read(f)
        if cur is None:
            return
        if sha(cur) == (me or {}).get("rules_sha") or cur.strip() == self.rules_text().strip():
            os.remove(f)
        else:
            self.log.append(f"kept {RULES_FILE} (you changed it)")

    def claude_hooks(self, created):
        """This folder's Claude Code hook entries in .claude/settings.json (merged key by key). While the user-level
        install serves this base and has its own entries for Claude Code, none are written here and ours are taken
        out: two declared entries start the script twice per event (and answer twice when their homes differ)."""
        rel = ".claude/settings.json"
        t = read(self.p(rel))
        try:
            data = json.loads(t) if t and t.strip() else {}
        except json.JSONDecodeError:
            raise SystemExit(f"{rel} is not valid JSON; fix it by hand first (nothing changed there).")
        cover = self.global_cover()
        if cover and "claude-code" in (cover.get("native_hooks") or []):
            if t is None:
                return
            had = json.dumps(data, sort_keys=True)
            self.drop_hooks(data)
            if json.dumps(data, sort_keys=True) == had:
                return
            if not data and rel in created:
                self.backup(rel); os.remove(self.p(rel)); created.discard(rel)
                self.log.append(f"removed {rel} (only Frugal-Bridge's hook entries were in it; the user-level ones serve this base)")
            else:
                self.change(rel, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
            return
        if t is None:
            created.add(rel)
        self.merge_hooks(data, ("SessionStart", "UserPromptSubmit"), self.p(HOOK_MARK))   # replaces our old entries
        self.change(rel, json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    def resync(self):
        """Run by the user-level install and uninstall for the knowledge base they serve. When that base has its own
        install, its rules block and its Claude Code hook entries follow: pointer and no entries while it is served,
        the whole text and its own entries again when the user-level install is gone. Nothing else is touched."""
        try:
            k = self.kits()
        except SystemExit:
            return []
        me = (k.get("kits") or {}).get("frugal-bridge")
        if not isinstance(me, dict):
            return []
        v = str(me.get("version", "0"))
        if v.isdigit() and int(v) > int(VERSION):
            return [f"a newer Frugal-Bridge is installed in this folder (block v{v}): its rules block is left as it is"]
        self._modes = dict(me.get("placement", {}))
        created = set(me.get("created", []))
        mode, rsha = self.put_rules(me)
        if "claude-code" in (me.get("adapters") or []):
            self.claude_hooks(created)
        self.record_rules(me, mode, rsha)
        me["release"] = RELEASE                      # 2.66: the release that wrote this rules block (products page)
        me["placement"], me["created"] = self._modes, sorted(created)
        self.save_kits(k)
        return self.log

    def record_rules(self, entry, mode, rsha):
        bs = entry.setdefault("block_sha", {})
        h = self.block_sha_of(self.p("AGENTS.md"))
        if h and h not in bs.setdefault("AGENTS.md", []):
            bs["AGENTS.md"].append(h)
        entry.pop("rules", None); entry.pop("rules_sha", None)
        th = entry.setdefault("template_hashes", {})
        th.pop(RULES_FILE, None)
        if mode == "pointer":
            entry["rules"], entry["rules_sha"] = "pointer", rsha
            # listed with the files Frugal wrote from its own text: an installer that puts back "your" files after
            # an uninstall (the Mothership's safety net reads this list) then knows this one is ours
            th[RULES_FILE] = rsha

    # ---------------------------------------------------------------- install
    def install(self, hosts=("claude-code", "gemini"), hermes_home=None):
        os.makedirs(self.d, exist_ok=True)
        k = self.kits()
        kits = k.setdefault("kits", {})
        prev = kits.get("frugal-bridge", {})
        self.prev_written = prev.get("written") or {}
        created = set(prev.get("created", []))
        hashes = dict(prev.get("template_hashes", {}))
        base = "base-folder" in kits
        self._modes = dict(prev.get("placement", {}))

        # 1. AGENTS.md block (after the base block when present): the rules, or the pointer (see put_rules)
        existed = os.path.exists(self.p("AGENTS.md"))
        rules_mode, rules_sha = self.put_rules(prev)
        if not existed:
            created.add("AGENTS.md")

        # 2. pointer files: one line '@AGENTS.md' (Claude Code / Gemini CLI import it; plain prose does not load it)
        for rel, host in (("CLAUDE.md", "claude-code"), ("GEMINI.md", "gemini")):
            if host not in hosts:
                continue
            t = read(self.p(rel))
            if t is None:
                self.change(rel, POINTER + "\n"); created.add(rel)
            elif self.find_block(t) or not any(l.strip() == POINTER for l in t.splitlines()):
                self._modes[rel] = self.put_block(rel, POINTER, after_base=False)

        # 3. slots: base owns them when present; else Frugal's own files (created once, from templates)
        slots = k.setdefault("slots", {})
        if not base:
            for name, default in DEFAULT_SLOTS.items():
                slots.setdefault(name, default)
            for name, tpl in SLOT_TEMPLATES.items():
                rel = slots[name]
                if not os.path.exists(self.p(rel)):
                    body = open(os.path.join(KIT, "templates", tpl)).read()
                    write(self.p(rel), body); created.add(rel); hashes[rel] = sha(body); self.log.append(f"created {rel}")
            src = slots["sources"]
            if not os.path.exists(self.p(src)):
                os.makedirs(self.p(src)); created.add(src.rstrip("/") + "/")

        # 4. hosts
        adapters = set(prev.get("adapters", []))
        if "claude-code" in hosts:
            self.install_claude(created); adapters.add("claude-code")
        if "gemini" in hosts:
            adapters.add("gemini")
        if "hermes" in hosts and hermes_home:
            self.install_hermes(hermes_home); adapters.add("hermes")
            prev_h = prev.get("hermes_home")
            if prev_h and prev_h != hermes_home:
                self.log.append(f"note: hermes plugin also left in {prev_h}")
            kits_hermes = hermes_home
        else:
            kits_hermes = prev.get("hermes_home")

        bs = {k_: list(v) for k_, v in (prev.get("block_sha") or {}).items()}
        for rel in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            h = self.block_sha_of(self.p(rel))
            if h and h not in bs.setdefault(rel, []):
                bs[rel].append(h)
        entry = {"version": VERSION, "release": RELEASE, "installed": prev.get("installed") or dt.date.today().isoformat(),
                 "adapters": sorted(adapters), "created": sorted(created), "template_hashes": hashes,
                 "placement": self._modes, "block_sha": {k_: v for k_, v in bs.items() if v},
                 "written": {**(prev.get("written") or {}), **(getattr(self, "written", None) or {})}}
        if kits_hermes:
            entry["hermes_home"] = kits_hermes
            bp = prev.get("hermes_backend_prev") or hermes_backend(kits_hermes)
            entry["hermes_backend_prev"] = bp if bp != TIERS_BACKEND else "default"
        self.record_rules(entry, rules_mode, rules_sha)
        kits["frugal-bridge"] = entry
        self.save_kits(k)
        return self.check(), self.log

    def install_claude(self, created):
        # hook script lives inside the project so its path is stable; settings merged key by key
        hook_src = os.path.join(ROOT, "adapter", "hooks", "frugal_hook.py")
        dst = self.p(HOOK_MARK)
        new = open(hook_src).read()
        if read(dst) != new:
            write(dst, new); os.chmod(dst, 0o755)
        for sk in sorted(os.listdir(os.path.join(KIT, "skills"))):
            if os.path.islink(self.p(f".claude/skills/{sk}")):
                continue     # the owner linked this skill to one shared copy: never write through the link
            s_src = os.path.join(KIT, "skills", sk, "SKILL.md"); rel = f".claude/skills/{sk}/SKILL.md"
            body = open(s_src).read()
            if (os.path.lexists(self.p(rel)) and through_link(self.p(rel), self.d)   # 2.69: only an EXISTING file
                    and not self.ours_unchanged(self.p(rel))):                         # not Frugal's own unchanged one
                self.log.append(f"kept {self.p(rel)}: it is reached through a link (never written through)")
                continue
            if read(self.p(rel)) != body:
                if self.user_changed_copy(self.p(rel)):
                    self.log.append(f"kept {self.p(rel)}: you changed it (the kit's new text was not written; "
                                    "delete the file to take the kit's)")
                    continue
                write(self.p(rel), body)
            self.note_written(self.p(rel))
        self.claude_hooks(created)

    @staticmethod
    def _is_ours(group):
        """Our hook entries, in any tool's JSON hook list: the stable tag, or (older versions) our script name/path."""
        def mine(c):
            return HOOK_TAG in c or HOOK_MARK in c or re.search(r"(^|[/\s\"'])" + re.escape(HOOK_FILE) + r"[\"']?(\s|$)", c)
        return any(mine(h.get("command") or "") for h in (group.get("hooks") or []) if isinstance(h, dict))

    @classmethod
    def merge_hooks(cls, data, events, script):
        """Rule for every hook Frugal writes, in any tool's settings: replace our old entries, add one tagged entry."""
        cmd = f'python3 "{script}" {HOOK_TAG}'
        hooks = data.setdefault("hooks", {})
        for ev in events:
            lst = hooks.setdefault(ev, [])
            lst[:] = [g for g in lst if not (isinstance(g, dict) and cls._is_ours(g))]
            lst.append({"hooks": [{"type": "command", "command": cmd}]})

    @classmethod
    def drop_hooks(cls, data):
        hooks = data.get("hooks", {})
        for ev in list(hooks):
            hooks[ev] = [g for g in hooks[ev] if not (isinstance(g, dict) and cls._is_ours(g))]
            if not hooks[ev]:
                del hooks[ev]
        if not hooks:
            data.pop("hooks", None)

    def install_hermes(self, home):
        dst = self.copy_plugins(home)
        cfgp = os.path.join(home, "frugal-bridge", "config.json")
        cfg = json.loads(read(cfgp) or "{}")
        cfg["base_dir"] = self.d
        write(cfgp, json.dumps(cfg, indent=2) + "\n")
        self.log.append(f"hermes plugin copied to {dst}; enable with: hermes plugins enable frugal-bridge (then restart the gateway)")
        self.log.append(f"tiers plugin copied beside it; per-subagent tiers: hermes plugins enable {TIERS_BACKEND} && "
                        f"hermes config set delegation.backend {TIERS_BACKEND}")

    # ---------------------------------------------------------------- uninstall
    def uninstall(self):
        k = self.kits()
        kits = k.get("kits", {})
        me = kits.get("frugal-bridge")
        if not me:
            return ["frugal-bridge not installed here (nothing changed)"]
        created = set(me.get("created", []))
        hashes = me.get("template_hashes", {})
        base = "base-folder" in kits
        kept = []
        modes = me.get("placement", {})

        written = me.get("written") or {}
        keep_dir = self.p(".frugal-bridge/kept")
        # blocks (a block the user edited is saved first)
        for rel in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            t = read(self.p(rel))
            if t is None:
                continue
            saved = self.keep_edited_block(self.p(rel), t, (me.get("block_sha") or {}).get(rel), keep_dir)
            if saved:
                self.log.append(f"you had edited the Frugal-Bridge block in {rel}: saved to {saved}")
            new, had = self.strip_block(t, modes.get(rel))
            if rel in created and rel != "AGENTS.md" and new.strip() == POINTER and not base:
                self.backup(rel); os.remove(self.p(rel)); self.log.append(f"removed {rel}"); continue
            if had:
                if rel in created and not new.strip():
                    self.backup(rel); os.remove(self.p(rel)); self.log.append(f"removed {rel}")
                else:
                    self.change(rel, new)

        # claude settings / hook / skills
        rel = ".claude/settings.json"
        t = read(self.p(rel))
        if t:
            data = json.loads(t)
            had = json.dumps(data, sort_keys=True)
            self.drop_hooks(data)
            if not data and rel in created:
                self.backup(rel); os.remove(self.p(rel))
            elif json.dumps(data, sort_keys=True) != had:      # nothing of ours in it: the user's bytes stay
                self.change(rel, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        self.drop_rules_file(me)
        for sk in os.listdir(os.path.join(KIT, "skills")):
            kept += [os.path.relpath(x, self.d) for x in
                     self.remove_copy(self.p(f".claude/skills/{sk}"), os.path.join(KIT, "skills", sk), written, self.d)]
        for d in (".claude/skills", ".claude"):
            if os.path.isdir(self.p(d)) and not os.listdir(self.p(d)):
                os.rmdir(self.p(d))
        if os.path.exists(self.p(HOOK_MARK)):
            os.remove(self.p(HOOK_MARK))

        # hermes plugin copy (not enabled/disabled here)
        h = me.get("hermes_home")
        if h:
            kept += self.remove_plugins(os.path.join(h, "plugins", "frugal-bridge"), written, h)
            self.log.append("plugin files removed; if you enabled it, also run its disable command")
            self.restore_backend(h, me.get("hermes_backend_prev"))

        # slot files we created: remove only if untouched and no base owns slots
        for rel in sorted(created):
            if rel in ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".claude/settings.json"):
                continue
            full = self.p(rel)
            if rel.endswith("/"):
                if os.path.isdir(full) and not os.listdir(full) and not base:
                    os.rmdir(full)
                elif os.path.isdir(full):
                    kept.append(rel)
                continue
            if not os.path.exists(full):
                continue
            if not base and sha(open(full, encoding="utf-8").read()) == hashes.get(rel):
                os.remove(full)
            else:
                kept.append(rel)
        if kept:
            self.log.append("kept (your content, or a base folder uses it): " + ", ".join(kept))
        self.log.append("your data is kept: your own text in every file, files you changed or added, usage logs, "
                        "backups in .frugal-bridge/backup/")

        # registry
        del kits["frugal-bridge"]
        if not base:
            mine = {v for v in DEFAULT_SLOTS.values()}
            for s, v in list(k.get("slots", {}).items()):
                if v in mine and v not in kept and not os.path.exists(self.p(v)):
                    del k["slots"][s]
            if not k.get("slots"):
                k.pop("slots", None)
        if not kits and not k.get("slots") and set(k) <= {"kits", "slots"}:
            self.backup(".kits.json"); os.remove(self.p(".kits.json"))
        else:
            self.save_kits(k)
        fb = self.p(".frugal-bridge")
        if os.path.isdir(fb) and not os.listdir(fb):
            os.rmdir(fb)  # backups (if any) are kept
        return self.log

    # ---------------------------------------------------------------- check
    def check(self):
        out, ok = [], True
        t = read(self.p("AGENTS.md")) or ""
        n = len(START_RE.findall(t))
        out.append(f"AGENTS.md frugal block: {n}"); ok &= n == 1
        me = (self.kits().get("kits") or {}).get("frugal-bridge") or {}
        covered = bool(self.global_cover())
        if me.get("rules") == "pointer":
            ex = os.path.isfile(self.p(RULES_FILE))
            out.append(f"rules: a pointer here, one copy per session (each tool's user-level rules file holds them; "
                       f"the whole text for a tool without it: {RULES_FILE}{'' if ex else ' — MISSING, re-run install'})")
            ok &= ex
            if not covered:
                out.append("  note: no user-level install serves this folder now (this FRUGAL_HOME): re-run install "
                           "here to put the whole rules back in AGENTS.md")
        elif covered and n:
            out.append("  note: the user-level install serves this base too, so the rules load twice here: re-run "
                       "install (this folder or --global) to leave a pointer")
        b = len(t.encode())
        if b > CODEX_LIMIT:
            out.append(f"AGENTS.md size {b} bytes > {CODEX_LIMIT} (Codex reads only the first 32 KiB): shorten a block"); ok = False
        elif b > SOFT_LIMIT:
            out.append(f"AGENTS.md size {b} bytes: close to the 32 KiB Codex limit")
        else:
            out.append(f"AGENTS.md size {b} bytes (limit {CODEX_LIMIT})")
        if line_note(t, "AGENTS.md"):
            out.append(line_note(t, "AGENTS.md").strip())
        if "<!-- base-folder:start" in t and t.find("<!-- base-folder:start") > (START_RE.search(t).start() if n else 1e9):
            out.append("order: frugal block is before the base block (should be after)"); ok = False
        for rel in ("CLAUDE.md", "GEMINI.md"):
            c = read(self.p(rel))
            if c is not None:
                has = any(l.strip() == POINTER for l in c.splitlines())
                out.append(f"{rel} imports AGENTS.md: {has}"); ok &= has
        k = self.kits()
        for s, v in (k.get("slots") or {}).items():
            if s in ("user", "now") and not os.path.exists(self.p(v)):
                out.append(f"slot {s} -> {v}: missing"); ok = False
        out.insert(0, "OK" if ok else "PROBLEMS")
        return "\n".join(out)


def frugal_home():
    return os.environ.get("FRUGAL_HOME") or os.path.expanduser("~/.frugal-bridge")


EXTRA_TOOLS = ("claude-code", "codex", "gemini", "opencode", "hermes")   # tools whose config dir can be wired more than once


def global_targets():
    """tool -> (home dir, user-level instruction file, binary). Homes follow each tool's own env override (hosts.root):
    CLAUDE_CONFIG_DIR, CODEX_HOME, GEMINI_CLI_HOME (parent of .gemini/), XDG_CONFIG_HOME (opencode), HERMES_HOME."""
    return {t: (HOSTS.root(t), HOSTS.H[t]["rules"][len("@root/"):], HOSTS.H[t]["bins"][0]) for t in EXTRA_TOOLS}


def dir_registry(log):
    """(tool, dir) pairs from the shared registry other installers write: every ~/.config/ai-tool-dirs.d/*.json (each
    entry names its tool) and ~/.config/claude-code-dirs.d/*.json (tool = claude-code). A file is one object or a list
    of objects {"tool", "dir", "owner", "purpose"}. Bad or missing files are skipped with a note, never a crash."""
    out, home = [], os.path.expanduser("~")
    for sub, default_tool in ((".config/ai-tool-dirs.d", None), (".config/claude-code-dirs.d", "claude-code")):
        d = os.path.join(home, sub)
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for f in names:
            if not f.endswith(".json"):
                continue
            p = os.path.join(d, f)
            try:
                data = json.loads(read(p) or "")
            except (ValueError, OSError):
                log.append(f"skipped {p}: not valid JSON")
                continue
            for item in (data if isinstance(data, list) else [data]):
                if not isinstance(item, dict):
                    log.append(f"skipped an entry in {p}: not an object")
                    continue
                t, dr = item.get("tool") or default_tool, item.get("dir")
                if not isinstance(dr, str) or not dr.strip() or not isinstance(t, str):
                    log.append(f'skipped an entry in {p}: needs "tool" and "dir"')
                    continue
                out.append((t, dr.strip()))
    return out


GLOBAL_NOTE_BASE = """
## Where your files are (installed for every project)
These rules apply in every folder. A knowledge base owns the user's files: `{base}`. Its `.kits.json` slots say
where the user file and the "now" file are (user = `{user}`, now = `{now}`); use them instead of USER.md /
PROGRESS.md and never create a second copy. Project files (`PROGRESS.md`, `PROJECT.md`, `DECISIONS.md`) still live in
the current project folder, created only when needed. If the project has its own `.kits.json`, its slots win.
"""

KIT_BLOCK_RE = re.compile(r"<!-- (?!frugal-bridge)[a-z0-9-]+:start")
BASE_PATH_RE = re.compile(r"<!-- base-folder:start[^>]*-->.*?^Path:[ \t]*(.+?)[ \t]*$", re.S | re.M)


def parse_base_path(raw):
    """'Path:' value: `quoted`, "quoted" or 'quoted' (spaces allowed), else the rest of the line."""
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] in "`\"'" and raw[0] in raw[1:]:
        return raw[1:raw.index(raw[0], 1)]
    return raw


def is_base(d):
    k = read(os.path.join(d, ".kits.json")) if d else None
    try:
        return bool(k) and "base-folder" in json.loads(k).get("kits", {})
    except (json.JSONDecodeError, AttributeError):
        return False


def unit_base_paths(home):
    """--base <dir> from the base's own systemd user units (its registry when no tool rules file carries a block)."""
    import shlex
    d = os.path.join(home, ".config", "systemd", "user")
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not (f.startswith("skeleton-base") and f.endswith(".service")):
            continue
        for line in (read(os.path.join(d, f)) or "").splitlines():
            if line.startswith("ExecStart="):
                try:
                    w = shlex.split(line[len("ExecStart="):].replace("%%", "%").replace("$$", "$"))
                except ValueError:
                    continue
                if "--base" in w and w.index("--base") + 1 < len(w):
                    out.append(w[w.index("--base") + 1])
    return out


def find_base(files, home=None, extra=()):
    """The connected knowledge base, which owns the user's slots. Sources, in order: `extra` (--base, FRUGAL_BASE,
    a base recorded earlier), the 'Path:' line of its block in any tool rules file, its pointer file
    (~/.config/skeleton-base/base), its systemd user units (--base <dir>). Each candidate must have a .kits.json
    registering `base-folder`."""
    cands = [c for c in extra if c]
    for f in files:
        m = BASE_PATH_RE.search(read(f) or "")
        if m:
            cands.append(parse_base_path(m.group(1)))
    if home:
        ptr = (read(os.path.join(home, ".config", "skeleton-base", "base")) or "").strip().splitlines()
        cands += ptr[:1]
        cands += unit_base_paths(home)
    for c in cands:
        d = os.path.abspath(os.path.expanduser(c))
        if is_base(d):
            return d
    return None


GLOBAL_NOTE = """
## Where your files are (installed for every project)
These rules apply in every folder. The user file is `{user}`: read it at session start together with the
current project's `PROGRESS.md` (one call). Project files (`PROGRESS.md`, `PROJECT.md`, `DECISIONS.md`, `sources/`)
live in the current project folder; create one only when you have something to put in it. If the project has a
`.kits.json`, its slots win. A preference or the user's name goes to `{user}`, not to a project file.
"""


class GlobalSetup(Setup):
    """User-level install: one marked block per tool's own rules file (any folder, any session), plus each tool's
    strongest enforcement (hooks / plugin / proxy hint) and its helper tiers (model + effort). Table: kit/hosts.py."""

    def __init__(self):
        super().__init__(frugal_home())

    def backup(self, rel):
        src = self.p(rel)
        if not os.path.exists(src):
            return
        if not self.backup_dir:
            self.backup_dir = os.path.join(self.d, "backup", f"{dt.datetime.now():%Y%m%d-%H%M%S-%f}")
        dst = os.path.join(self.backup_dir, os.path.abspath(src).lstrip(os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst) if os.path.isfile(src) else shutil.copytree(src, dst, dirs_exist_ok=True)

    def reg_path(self):
        return os.path.join(self.d, "global.json")

    # what was there before Frugal first touched a file / folder, so uninstall leaves no empty leftovers
    def remember(self, path):
        orig = self.r.setdefault("orig", {})
        if path not in orig:
            t = read(path)
            orig[path] = t if (t is None or len(t) < 256 * 1024) else "<big>"
        self.remember_dirs(path)

    def remember_dirs(self, path):
        made = self.r.setdefault("made_dirs", [])
        stop = os.path.expanduser("~")
        d = os.path.dirname(os.path.abspath(path))
        while d and d != stop and d != os.path.dirname(d) and not os.path.exists(d):
            if d not in made:
                made.append(d)
            d = os.path.dirname(d)

    @staticmethod
    def leftover(orig_known, orig, empty_now):
        """After our parts are removed and the file is empty: 'remove' it, 'restore' the user's own empty original,
        or None (keep). An original that had content now gone was another kit's (e.g. a disconnected base)."""
        if not empty_now:
            return None
        if not orig_known or orig is None or orig == "<big>":
            return "remove"
        return "restore" if (not orig.strip() or orig.strip() == "{}") else "remove"

    def reg(self):
        try:
            return json.loads(read(self.reg_path()) or "{}")
        except json.JSONDecodeError:
            raise SystemExit(f"{self.reg_path()} is not valid JSON; fix it by hand first (nothing changed).")

    def detect(self):
        return [t for t in HOSTS.H if HOSTS.installed(t)]

    # ------------------------------------------------------------ rules targets
    def rules_target(self, t):
        """The rules file for tool t: the base's file when it holds a base block, else the tool's own file
        (Codex: AGENTS.override.md when present, since it hides AGENTS.md). None = no rules file (hook/rules copy)."""
        h = HOSTS.H[t]
        if h.get("rules") in (None, "aider-read"):
            return None
        for bf in h.get("base_files") or []:
            f = HOSTS.expand(t, bf)
            if "<!-- base-folder:start" in (read(f) or ""):
                return f
        ov = h.get("override")
        if ov and (read(HOSTS.expand(t, ov)) or "").strip():
            return HOSTS.expand(t, ov)
        return HOSTS.expand(t, h["rules"])

    def plan_rules(self, insts):
        """{instance: file} and {instance: (other instance, file)} for instances that already load another wired
        instance's file (instances = (key, tool, dir or None) as install() builds them)."""
        files = {}
        for ik, t, home in insts:
            with HOSTS.home_override(t, home):
                files[ik] = self.rules_target(t)
        via = {}
        for ik, t, home in insts:
            with HOSTS.home_override(t, home):
                reads = [HOSTS.expand(t, x) for x in HOSTS.H[t].get("reads") or []]
            for uk, u, _ in insts:
                if uk != ik and uk not in via and files.get(uk) and files[uk] in reads and not HOSTS.H[u].get("policy"):
                    via[ik] = (uk, files[uk])
                    break
        return files, via

    # ------------------------------------------------------------ owned files and config edits (ledger)
    def own_file(self, t, path, text, mode=None):
        """Write a file Frugal owns entirely. A file there that is not ours is left alone (returns False)."""
        ed = self.r.setdefault("edits", {})
        cur = read(path)
        rec = ed.get(path)
        if cur is not None and cur != text and not (rec and rec.get("fmt") == "file" and sha(cur) == rec.get("sha")):
            self.log.append(f"{t}: {path} exists and is not Frugal's: left alone")
            return False
        self.remember_dirs(path)
        if cur != text:
            self.backup(path) if cur is not None else None
            write(path, text)
        if mode:
            os.chmod(path, mode)
        ed[path] = {"fmt": "file", "tool": t, "sha": sha(text), "created": rec["created"] if rec else cur is None}
        self.note_written(path)
        return True

    def cfg_edit(self, t, fmt, path, hooks=None, changes=(), lines=()):
        """Merge Frugal's part into a config file of another format, recording the text from before (first install)
        and a hash of the text after, so uninstall gives the exact bytes back when nothing else changed."""
        ed = self.r.setdefault("edits", {})
        rec = ed.get(path) or {}
        cur = read(path)
        if fmt == "lines" and cur is None and HOSTS.H[t].get("hooks") == "crush" and \
                os.path.exists(HOSTS.expand(t, "@root/crush.json")):
            self.log.append(f"{t}: only the old crush.json is there; not creating crushrc (add the hook by hand)")
            return False
        # the text from before = as it is now, on the first run of this ledger (an older install's snapshot would
        # drop what others added since, e.g. a base's permissions: never restore from it)
        orig = rec["orig"] if "orig" in rec else cur
        # the file changed since our last write (another kit or the user): the recorded text from before is out of
        # date (e.g. it still holds a base's hooks that its disconnect removed since). Uninstall must then remove
        # only our entries, never put that old text back.
        orig_stale = bool(rec.get("orig_stale")) or ("orig" in rec and rec.get("after") is not None
                                                     and (cur is None or sha(cur) != rec["after"]))
        notes, made = [], list(rec.get("made") or [])
        if fmt in ("json", "jsonc") and changes:   # record only keys Frugal adds (a value the user had stays theirs)
            try:
                data = json.loads(HOSTS.strip_jsonc(cur)) if cur and cur.strip() else {}
            except ValueError:
                data = {}
            before = [tuple([c[0], tuple(c[1]), c[2]]) for c in rec.get("changes") or []]
            def ours(c):
                if c in before:
                    return True
                v = HOSTS._get(data, c[1]) if isinstance(data, dict) else None
                return v is None if c[0] == "set" else not (isinstance(v, list) and c[2] in v)
            for c in changes:
                v = HOSTS._get(data, tuple(c[1])) if isinstance(data, dict) else None
                if not ours(tuple([c[0], tuple(c[1]), c[2]])) and c[0] == "set" and v != c[2]:
                    notes.append(f"{'.'.join(c[1])} already set by you: left as is")
            changes = [c for c in changes if ours(tuple([c[0], tuple(c[1]), c[2]]))]
        if fmt in ("json", "jsonc"):
            new, notes, m2 = HOSTS.json_apply(cur, hooks or {}, list(changes))
            if new is None:
                self.log.append(f"{t}: {path}: " + "; ".join(notes)); return False
            made += [m for m in m2 if m not in made]
        elif fmt == "lines":
            new = HOSTS.lines_apply(cur, list(lines))
        elif fmt == "toml":
            new, notes = HOSTS.toml_apply(cur, [(a, b, v) for _, (a, b), v in changes])
        elif fmt == "yaml-list":
            new, notes = cur, []
            for key, item in lines:
                n2, nn = HOSTS.yaml_list_apply(new, key, item)
                notes += nn
                new = n2 if n2 is not None else new
        else:
            raise ValueError(fmt)
        for n in notes:
            self.log.append(f"{t}: {path}: {n}")
        if new is None or (new == (cur or "") and cur is None):
            return False
        self.remember_dirs(path)
        if new != cur:
            self.backup(path) if cur is not None else None
            write(path, new)
        ed[path] = {"fmt": fmt, "tool": t, "orig": orig, "after": sha(new), "hooks": hooks or {},
                    "changes": [list(c) for c in changes], "made": made}
        if orig_stale:
            ed[path]["orig_stale"] = True
        return True

    def undo_edit(self, path, rec):
        cur = read(path)
        if cur is None:
            return
        orig = rec.get("orig")
        if rec["fmt"] == "file":
            if sha(cur) == rec.get("sha"):
                os.remove(path); self.log.append(f"removed {path}")
            else:
                self.log.append(f"kept {path} (you changed it)")
            return
        stale = rec["fmt"] in ("json", "jsonc") and orig and rec.get("hooks") and \
            (HOOK_TAG in orig or HOOK_FILE in orig)    # the text from before had an older Frugal's hooks
        stale = stale or bool(rec.get("orig_stale"))    # changed by someone else between two of our runs
        if sha(cur) == rec.get("after") and not stale:
            new = orig                                 # nothing else touched it: the exact bytes from before
        elif rec["fmt"] in ("json", "jsonc"):
            ch = [tuple([c[0], tuple(c[1]), c[2]]) for c in rec.get("changes") or []]
            data = HOSTS.json_remove(cur, rec.get("hooks"), ch, rec.get("made") or [])
            if data is None:
                self.log.append(f"{path} is not valid JSON now: Frugal's entries left for you to remove"); return
            try:
                od = json.loads(HOSTS.strip_jsonc(orig)) if orig and orig.strip() else ({} if orig is not None else None)
            except ValueError:
                od = None
            if rec.get("orig_stale") and od:
                od = None                              # out-of-date text: never compared, never put back
            if od is not None and data == od:
                new = orig
            elif data == {}:   # empty now: the user's own empty file back, else (another kit's content gone) remove
                new = orig if orig is not None and orig.strip() in ("", "{}") else None
            elif HOSTS.has_comments(cur):
                self.log.append(f"{path} has comments and was changed since: remove Frugal's entries by hand"); return
            else:
                new = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        else:
            new = HOSTS.lines_remove(cur)
            if orig is not None and new.strip() == orig.strip():
                new = orig
            elif orig is None and not new.strip():
                new = None
        self.backup(path)
        if new is None:
            os.remove(path); self.log.append(f"removed {path} (only Frugal's part was in it)")
        elif new != cur:
            write(path, new)

    def wanted_dirs(self, r):
        """(tool, dir) pairs wired besides each tool's default dir: --claude-config-dir / --tool-dir, the shared registry
        files (dir_registry), and dirs an earlier run recorded in global.json. Duplicates and the default dir drop out."""
        cand = list(getattr(self, "extra_dirs_arg", None) or [])
        cand += dir_registry(self.log)
        cand += [(t, d) for t, ds in (r.get("config_dirs") or {}).items() for d in ds]
        out = []
        for t, d in cand:
            if not isinstance(t, str) or t not in EXTRA_TOOLS:
                self.log.append(f"skipped config dir for {t!r}: only {', '.join(EXTRA_TOOLS)} take a second dir")
                continue
            d = os.path.abspath(os.path.expanduser(d))
            if d == HOSTS.root(t):
                continue                                   # the tool's default dir: already wired
            if (t, d) not in out:
                out.append((t, d))
        return out

    @staticmethod
    def _tag(info, t, home):
        """Ledger entry of one wired instance: its tool, and its dir when it is not the tool's default one."""
        info["tool"] = t
        if home:
            info["home"] = home
        return info

    # ------------------------------------------------------------ install
    def install(self, hosts=None, hermes_home=None):
        os.makedirs(self.d, exist_ok=True)
        r = self.r = self.reg()
        tools = r.setdefault("tools", {})
        table = HOSTS.load_tiers(KIT)
        if hosts:
            for h in hosts:
                if h not in HOSTS.H:
                    self.log.append(f"unknown tool {h!r} (known: {', '.join(HOSTS.H)})")
            asked = [h for h in hosts if h in HOSTS.H]
        else:
            asked = self.detect()
        sel = [t for t in asked if HOSTS.installed(t)]
        for t in asked:
            if t not in sel:
                self.log.append(f"skipped {t}: not installed (no {' / '.join(HOSTS.H[t]['bins'])} on PATH and none of "
                                f"{', '.join(HOSTS.expand(t, x) for x in HOSTS.H[t].get('proof') or []) or 'its own config files'})")
        # installed earlier, not installed now: nothing is written for it; its Frugal rules block is removed (see
        # drop_absent_rules). "tool@dir" keys (extra dirs) are wired below, never here.
        absent = []
        for t in list(tools) + list((r.get("copied") or {})):
            if t in HOSTS.H and t not in sel and t not in absent:
                absent.append(t)
                self.log.append(f"skipped {t}: not installed (installed earlier; its Frugal-Bridge rules block is "
                                f"removed, nothing is added)")
        # every (instance key, tool, dir or None for the default dir) to wire: the default dir of each tool, then each
        # extra dir of a tool (same block, hooks and settings as its default dir)
        extras = self.wanted_dirs(r)
        r["config_dirs"] = {}
        for t, d in extras:
            r["config_dirs"].setdefault(t, []).append(d)
            if not os.path.isdir(d):
                self.remember_dirs(os.path.join(d, "x"))
                os.makedirs(d, exist_ok=True)
                self.log.append(f"{t}: created {d} (a second config dir from --claude-config-dir / --tool-dir / registry)")
        if not r["config_dirs"]:
            r.pop("config_dirs")
        insts = [(t, t, None) for t in sel] + [(f"{t}@{d}", t, d) for t, d in extras]
        user = os.path.join(self.d, "USER.md")
        base_was = r.get("base")
        base = find_base(HOSTS.rules_candidates(), os.path.expanduser("~"),
                         (getattr(self, "base_arg", None), os.environ.get("FRUGAL_BASE"), r.get("base")))
        rules = open(os.path.join(KIT, "AGENTS.md")).read() + "\n\n" + open(os.path.join(KIT, "ROUTING.md")).read() + "\n"
        if base:  # coexistence contract: the base owns the slots, Frugal never makes a second copy
            sl = json.loads(read(os.path.join(base, ".kits.json"))).get("slots") or {}
            u, n = os.path.join(base, sl.get("user", "USER.md")), os.path.join(base, sl.get("now", "PROGRESS.md"))
            body = rules + GLOBAL_NOTE_BASE.format(base=base, user=u, now=n)
            r["base"] = base
            if os.path.exists(user):
                self.log.append(f"note: {user} exists from before the knowledge base — move what it says into {u}, then delete it")
        else:
            r.pop("base", None)
            if not os.path.exists(user):
                write(user, open(os.path.join(KIT, "templates", "USER.md")).read()); self.log.append(f"created {user}")
            body = rules + GLOBAL_NOTE.format(user=user)
        r.pop("needs_user", None)
        files, via = self.plan_rules(insts)
        tiers_out = r["tiers"] = {}
        hook = os.path.join(self.d, HOOK_FILE)
        need_hook = any(HOSTS.H[t].get("hooks") not in (None, "hermes-plugin") for _, t, _ in insts)
        has_cc = any(t == "claude-code" for _, t, _ in insts)
        if need_hook or has_cc:
            new = open(os.path.join(ROOT, "adapter", "hooks", "frugal_hook.py")).read()
            if read(hook) != new:
                write(hook, new); os.chmod(hook, 0o755)
        # 1. helper tiers first (the rules paragraph names the values written)
        tier_txt, pending = {}, {}
        for ik, t, home in insts:
            with HOSTS.home_override(t, home):
                fs, changes, rows, note = HOSTS.tier_files(t, table)
                changes = list(changes) + HOSTS.host_changes(t)
                for f, text in fs.items():
                    self.own_file(t, f, text)
                for c in changes:
                    if c[0] == "toml":
                        pending.setdefault((t, "toml", HOSTS.expand(t, "@root/config.toml")), [None, []])[1].append(c)
                    else:
                        cfgp = {"gemini": "@root/settings.json", "copilot": "@root/settings.json",
                                "qwen": "@root/settings.json"}[t]
                        fmt = "json" if t == "copilot" else "jsonc"
                        pending.setdefault((t, fmt, HOSTS.expand(t, cfgp)), [None, []])[1].append(c)
                tiers_out[ik] = {"rows": rows, "note": note}
                if note:
                    self.log.append(f"{ik} tiers: {note}")
                tier_txt[ik] = HOSTS.tier_rules(t, table, rows)
        # 2. hooks / plugins
        native = []          # an absent tool is not listed as wired (its record is dropped, see drop_absent_rules)
        for ik, t, home in insts:
            with HOSTS.home_override(t, home):
                spec = HOSTS.hook_spec(t, hook, has_cc)
                if spec is None:
                    pj = HOSTS.plugin_js(t, ROOT, hook, self.d)
                    if pj:
                        self.own_file(t, pj[0], pj[1]) and native.append(t)
                    continue
                if spec[0] == "via":
                    self.log.append(f"{ik}: hooks come from {spec[1]} (it runs ~/.claude/settings.json hooks)")
                    continue
                if spec[0] == "file":
                    if t == "cline" and any(os.path.splitext(x)[0].lower() == "taskstart" and os.path.join(
                            os.path.dirname(spec[1]), x) != spec[1] for x in (os.listdir(os.path.dirname(spec[1]))
                                                                             if os.path.isdir(os.path.dirname(spec[1])) else [])):
                        self.log.append(f"{t}: a TaskStart hook of yours exists (one file per event): not added")
                        continue
                    if self.own_file(t, spec[1], spec[2], 0o755 if t == "cline" else None):
                        native.append(t)
                    continue
                fmt, path, hk, sets = spec
                key = (t, fmt, path)
                pending.setdefault(key, [None, []])
                pending[key][0] = hk if fmt != "lines" else None
                pending[key][1] += [("set",) + tuple(x) for x in sets] if fmt != "lines" else []
                if fmt == "lines":
                    pending[key].append(hk)
                native.append(t)
        for (t, fmt, path), v in pending.items():
            if fmt == "lines":
                self.cfg_edit(t, "lines", path, lines=v[2])
            elif fmt == "toml":
                self.cfg_edit(t, "toml", path, changes=v[1])
            else:
                self.cfg_edit(t, fmt, path, hooks=v[0], changes=v[1])
        r["native_hooks"] = sorted(set(native))
        # 3. rules blocks
        done_files = {}
        for ik, t, home in insts:
            with HOSTS.home_override(t, home):
                self._wire_rules(r, tools, ik, t, home, body, tier_txt, files, via, done_files)
        for ik, t, home in insts:
            if ik in tools or ik in (r.get("copied") or {}):
                with HOSTS.home_override(t, home):
                    self.copy_skills_for(t, r)
        self.drop_own_copies(r, insts)
        self.drop_shared_skills(r, insts)
        self.drop_absent_rules(r, tools, insts)
        r["version"] = VERSION
        r["written"] = {**(r.get("written") or {}), **(getattr(self, "written", None) or {})}
        write(self.reg_path(), json.dumps(r, indent=2) + "\n")
        self.resync_bases(r.get("base"), base_was)
        return self.check(), self.log

    def resync_bases(self, *bases):
        """The knowledge base this install serves (and one it served before): its own Frugal install, when it has
        one, follows — a pointer instead of a second copy of the rules, no second hook entry (Setup.resync)."""
        for b in dict.fromkeys(x for x in bases if x and isinstance(x, str)):
            if os.path.isdir(b):
                self.log += [f"{b}: {line}" for line in Setup(b).resync()]

    def _wire_rules(self, r, tools, ik, t, home, body, tier_txt, files, via, done_files):
        """Step 3 of install for one instance (the caller set its home): its rules block, or the file it shares."""
        tools_ = tools
        h = HOSTS.H[t]
        prev = tools_.get(ik, {})
        full = body + "\n" + tier_txt.get(ik, "") + "\n"
        if ik in via:
            tools_[ik] = self._tag({"via": via[ik][0], "file": via[ik][1]}, t, home)
            return
        if h.get("rules") is None or h.get("rules") == "aider-read":
            rp = os.path.join(self.d, "RULES.md")
            write(rp, self.core(full) + "\n")
            if h.get("rules") == "aider-read":
                self.cfg_edit(t, "yaml-list", os.path.expanduser("~/.aider.conf.yml"), lines=[("read", rp)])
            tools_[ik] = self._tag({"rules_copy": rp}, t, home)
            return
        f = files[ik]
        if f in done_files:
            tools_[ik] = self._tag({"same_as": done_files[f], "file": f}, t, home)
            return
        if h.get("policy") == "existing" and not os.path.exists(f):
            tools_.pop(ik, None)
            # Creating it would replace the tool's default identity / seed: only add to an existing one.
            r.setdefault("needs_user", {})[ik] = f
            self.pending_block = self.core(full)
            if t == "hermes":
                self.copy_skills_for(t, r)
                dst = self.copy_plugins(HOSTS.root(t), remember=True)
                r.setdefault("copied", {})[ik] = self._tag({"home": HOSTS.root(t), "plugin": dst}, t, home)
                self.note_backend(r, HOSTS.root(t))
            return
        self._modes = {f: prev.get("mode")} if prev.get("mode") and prev.get("file") == f else {}
        cur = read(f) or ""
        m_ = START_RE.search(cur)
        if m_ and "<!-- base-folder:start" in cur[m_.end():]:      # a base came later, below us: move after it
            stripped, _ = self.strip_block(cur, self._modes.get(f))
            self.change(f, stripped)
            self._modes = {}
            prev = {**prev, "mode": None}
        existed = os.path.exists(f)
        self.remember(f)
        mode = self.put_block(f, full, after_base=True)
        bsh = list(prev.get("block_sha") or [])
        hh = self.block_sha_of(f)
        if hh and hh not in bsh:
            bsh.append(hh)
        tools_[ik] = self._tag({"file": f, "mode": mode, "created": prev.get("created", not existed) if prev.get("file") == f
                                else not existed, "block_sha": bsh}, t, home)
        if prev.get("file") and prev["file"] != f:
            self.log.append(f"{ik}: the rules moved to {f}; the old block in {prev['file']} is left (uninstall it first to move cleanly)")
        done_files[f] = ik
        if t == "hermes":
            tools_[ik]["plugin"] = self.copy_plugins(HOSTS.root(t), remember=True)
            self.note_backend(r, HOSTS.root(t))

    def skills_dir_for(self, t):
        """The folder a tool reads Frugal's skills from: its own folder when it has one, else the shared
        ~/.agents/skills (None: the tool has no skills)."""
        s = HOSTS.H[t].get("skills")
        if not s:
            return None
        if t == "hermes":
            ext = HOSTS._read(os.path.join(HOSTS.root(t), "config.yaml")) or ""
            dirs = _yaml_key(ext, "skills", "external_dirs") or []
            if any(os.path.expanduser(x).rstrip("/") == os.path.expanduser(HOSTS.SHARED_SKILLS) for x in dirs):
                s = "shared"
        shared = os.path.expanduser(HOSTS.SHARED_SKILLS)
        if t in READS_SHARED_TOO and self.shared_serves_kit():
            return shared      # the tool reads ~/.agents/skills too: a second copy in its own folder = each skill twice
        return shared if s == "shared" else HOSTS.expand(t, s)

    @staticmethod
    def shared_serves_kit():
        """True when ~/.agents/skills already holds every kit skill (a copy or a link, e.g. a base's skills/)."""
        shared = os.path.expanduser(HOSTS.SHARED_SKILLS)
        return all(os.path.isfile(os.path.join(shared, sk, "SKILL.md")) for sk in os.listdir(os.path.join(KIT, "skills")))

    def drop_own_copies(self, r, insts):
        """A tool that reads ~/.agents/skills too and is served there loses Frugal's earlier copies in its own folder.
        Only files Frugal recorded (unchanged since written, or the kit's own text) go, each backed up first."""
        shared = os.path.expanduser(HOSTS.SHARED_SKILLS)
        written = {**(r.get("written") or {}), **(getattr(self, "written", None) or {})}
        for ik, t, home in insts:
            if t not in READS_SHARED_TOO:
                continue
            with HOSTS.home_override(t, home):
                if self.skills_dir_for(t) != shared:
                    continue
                own = HOSTS.expand(t, HOSTS.H[t]["skills"])
            for sk in sorted(os.listdir(os.path.join(KIT, "skills"))):
                d = os.path.join(own, sk)
                f = os.path.join(d, "SKILL.md")
                if os.path.islink(d) or os.path.islink(f) or not os.path.isfile(f):
                    continue
                key = os.path.abspath(f)
                if key not in written:
                    self.log.append(f"kept {f}: not written by Frugal-Bridge")
                    continue
                cur = open(f, "rb").read()
                if sha(cur) != written[key] and cur != open(os.path.join(KIT, "skills", sk, "SKILL.md"), "rb").read():
                    self.log.append(f"kept {f}: you changed it")
                    continue
                self.backup(f); os.remove(f); written.pop(key, None)
                (r.get("written") or {}).pop(key, None)
                if getattr(self, "written", None):
                    self.written.pop(key, None)
                self.log.append(f"removed {f} ({t} reads the same skill from {shared})")
                if not os.listdir(d):
                    os.rmdir(d)
            sd = r.get("skills_dirs") or []
            if own in sd and not any(os.path.isfile(os.path.join(own, sk, "SKILL.md"))
                                     for sk in os.listdir(os.path.join(KIT, "skills"))):
                sd.remove(own)

    def copy_skills_for(self, t, r):
        """Skills once per tool: into the tool's own folder, or the shared ~/.agents/skills for a tool that reads only that."""
        d = self.skills_dir_for(t)
        if not d:
            return
        if t in READS_SHARED_TOO and d == os.path.expanduser(HOSTS.SHARED_SKILLS):
            return      # already served there (maybe by another kit's copies or links): never write over them
        sd = r.setdefault("skills_dirs", [])
        if d not in sd:
            sd.append(d)
        shared = os.path.expanduser(HOSTS.SHARED_SKILLS)
        self.copy_skills(d, os.path.dirname(shared) if d == shared else HOSTS.root(t))

    def drop_shared_skills(self, r, insts):
        """Frugal's copies in the shared ~/.agents/skills go when no installed tool reads that folder. Only our files
        are removed (unchanged since written, or the kit's own text), each backed up first; the folder itself stays
        for Skeleton Base to remove."""
        shared = os.path.expanduser(HOSTS.SHARED_SKILLS)
        needed = False
        for t in HOSTS.H:
            if HOSTS.installed(t) and self.skills_dir_for(t) == shared:
                needed = True
        for ik, t, home in insts:
            with HOSTS.home_override(t, home):
                if self.skills_dir_for(t) == shared:
                    needed = True
        if needed:
            return
        written = r.get("written") or {}
        for sk in sorted(os.listdir(os.path.join(KIT, "skills"))):
            f = os.path.join(shared, sk, "SKILL.md")
            if not os.path.isfile(f):
                continue
            if os.path.islink(os.path.join(shared, sk)) or os.path.islink(f):
                self.log.append(f"kept {f}: a link to another folder's skill, not our copy")
                continue
            cur = open(f, "rb").read()
            kit = open(os.path.join(KIT, "skills", sk, "SKILL.md"), "rb").read()
            ours = sha(cur) == written.get(os.path.abspath(f))
            if not ours and (cur != kit or through_link(f, os.path.dirname(shared))):
                # changed by the user, or reached through a linked folder and not a recorded write of ours (2.69)
                self.log.append(f"kept {f}: you changed it" if cur != kit else f"kept {f}: reached through a link, not our copy")
                continue
            self.backup(f); os.remove(f); written.pop(os.path.abspath(f), None)
            self.log.append(f"removed {f} (no installed tool reads ~/.agents/skills any more)")
            d = os.path.dirname(f)
            if not os.listdir(d):
                os.rmdir(d)
        r["written"] = written

    @staticmethod
    def note_backend(r, home):
        """Record delegation.backend from before Frugal (once), so uninstall can put it back."""
        prev = r.setdefault("hermes_backend_prev", {})
        if home not in prev:
            b = hermes_backend(home)
            prev[home] = b if b != TIERS_BACKEND else "default"

    def copy_skills(self, dst_root, home=None):
        """home = the tool's own folder: a link at or below it (a linked skills/ folder too) is never written through."""
        for sk in sorted(os.listdir(os.path.join(KIT, "skills"))):
            if os.path.islink(os.path.join(dst_root, sk)):
                continue     # linked to one shared copy by the owner: never write through the link
            body = open(os.path.join(KIT, "skills", sk, "SKILL.md")).read()
            f = os.path.join(dst_root, sk, "SKILL.md")
            if (os.path.lexists(f) and through_link(f, home or os.path.dirname(os.path.abspath(dst_root)))
                    and not self.ours_unchanged(f)):
                self.log.append(f"kept {f}: it is reached through a link (never written through)")
                continue
            if hasattr(self, "r"):
                self.remember_dirs(f)
            if read(f) != body:
                if self.user_changed_copy(f):
                    self.log.append(f"kept {f}: you changed it (the kit's new text was not written; "
                                    "delete the file to take the kit's)")
                    continue     # the old record stays: the file is still the user's
                write(f, body)
            self.note_written(f)

    def drop_or_restore(self, f, new, empty_now):
        orig = self.r.get("orig", {})
        o = orig.get(f)
        if (not empty_now and isinstance(o, str) and f.endswith(".md") and KIT_BLOCK_RE.search(o)
                and not KIT_BLOCK_RE.search(new)):
            # another kit's block (e.g. a base) was there when we came and is gone now: its separators were joined
            # to ours, so leave the user's text tidy — no extra blank lines at the start or end.
            new = new.strip("\n") + "\n"
        how = self.leftover(f in orig, orig.get(f), empty_now)
        if how == "remove":
            self.backup(f); os.remove(f); self.log.append(f"removed {f} (empty after removing Frugal-Bridge)")
        elif how == "restore":
            self.change(f, orig[f])
        else:
            self.change(f, new)

    def rule_files(self, t):
        """Every user-level rules file a tool may hold a Frugal block in (in the tool's current home)."""
        h = HOSTS.H[t]
        names = [h.get("rules"), h.get("override")] + list(h.get("base_files") or [])
        return list(dict.fromkeys(HOSTS.expand(t, x) for x in names if x and x != "aider-read"))

    def drop_absent_rules(self, r, tools, insts):
        """A tool that is not installed (installed(t) False) gets no Frugal block. Its block is removed from its rules
        files, unless an installed host (any installed tool, any of its homes) reads the same file. Only the Frugal
        block goes (another kit's block stays); a file left empty is deleted, every changed file is backed up first."""
        keep = set()
        for t in HOSTS.H:
            if HOSTS.installed(t):
                keep.update(self.rule_files(t))
        for ik, t, home in insts:
            with HOSTS.home_override(t, home):
                keep.update(self.rule_files(t))
        for t in HOSTS.H:
            if HOSTS.installed(t):
                continue
            info = tools.get(t) or {}
            cands = list(dict.fromkeys(self.rule_files(t) + ([info["file"]] if info.get("file") else [])))
            for f in cands:
                if f in keep or not os.path.isfile(f):
                    continue
                cur = read(f) or ""
                if not self.find_block(cur):
                    continue
                new = self.strip_frugal(cur, info.get("mode") if info.get("file") == f else None)
                if new.strip():
                    self.change(f, new)
                    self.log.append(f"removed the Frugal-Bridge block from {f} ({t} is not installed; the rest of the "
                                    f"file is kept)")
                else:
                    self.backup(f); os.remove(f)
                    self.log.append(f"removed {f} (empty after removing the Frugal-Bridge block; {t} is not installed)")
            if t in tools:      # the record goes: nothing lists or re-wires a tool that is not installed
                tools.pop(t)
                self.log.append(f"dropped the record of {t} (not installed)")

    def strip_frugal(self, cur, mode):
        """`cur` without our block. A base block nested inside our block is another kit's: it is kept verbatim. The
        blank lines our block left in front of another kit's block go."""
        a, b = self.find_block(cur)
        nested = re.compile(r"<!-- base-folder:start[^>]*-->.*?<!-- base-folder:end -->", re.S).search(cur, a, b)
        if nested:
            keep = nested.group(0)
            if cur[b:b + 1] == "\n" and keep.endswith("\n"):
                b += 1
            return cur[:a] + keep + cur[b:]
        new, _ = self.strip_block(cur, mode)
        if not cur[:a].strip():
            new = re.sub(r"^\n+(?=<!-- )", "", new)
        return new

    # ------------------------------------------------------------ uninstall
    def uninstall(self):
        r = self.r = self.reg()
        written, kept = r.get("written") or {}, []
        edits = r.get("edits") or {}
        for path in reversed(list(edits)):
            self.undo_edit(path, edits[path])
        legacy_claude = os.path.join(HOSTS.root("claude-code"), "settings.json")
        if "claude-code" in (r.get("tools") or {}) and legacy_claude not in edits:   # installs before the ledger
            st = read(legacy_claude)
            if st:
                data = json.loads(st)
                self.drop_hooks(data)
                self.drop_or_restore(legacy_claude, json.dumps(data, indent=2, ensure_ascii=False) + "\n", data == {})
        for t, info in (r.get("tools") or {}).items():
            f, tool = info.get("file"), info.get("tool", t)
            if f and not info.get("via") and not info.get("same_as"):
                txt = read(f)
                if txt is not None:
                    saved = self.keep_edited_block(f, txt, info.get("block_sha"), os.path.join(self.d, "kept"))
                    if saved:
                        self.log.append(f"you had edited the Frugal-Bridge block in {f}: saved to {saved}")
                    new, had = self.strip_block(txt, info.get("mode"))
                    if had:
                        self.drop_or_restore(f, new, not new.strip())
            if tool == "hermes":
                with HOSTS.home_override(tool, info.get("home")):
                    home = HOSTS.root(tool) if not info.get("plugin") else os.path.dirname(os.path.dirname(info["plugin"]))
                    kept += self.remove_plugins(info.get("plugin") or os.path.join(home, "plugins", "frugal-bridge"), written,
                                                home)
                    self.log.append("plugin files removed; if you enabled it, also run its disable command")
                    self.restore_backend(home, (r.get("hermes_backend_prev") or {}).get(home))
        dirs = list(r.get("skills_dirs") or [])
        for t, info in list((r.get("tools") or {}).items()) + list((r.get("copied") or {}).items()):   # older versions' copies
            tool = info.get("tool", t)
            if tool == "hermes":
                h = info.get("home") or HOSTS.root(tool)
                dirs.append(os.path.join(h, "skills", "frugal-bridge"))
            elif tool in ("claude-code", "codex"):
                dirs.append(os.path.join(info.get("home") or HOSTS.root(tool), "skills"))
        for d in dict.fromkeys(dirs):
            # the tool's home: <home>/skills, or <home>/skills/frugal-bridge for Hermes
            h = os.path.dirname(os.path.dirname(d) if d.endswith(os.path.join("skills", "frugal-bridge")) else d)
            for sk in os.listdir(os.path.join(KIT, "skills")):
                kept += self.remove_copy(os.path.join(d, sk), os.path.join(KIT, "skills", sk), written, h)
            if d.endswith(os.path.join("skills", "frugal-bridge")) and os.path.isdir(d) and not os.listdir(d):
                os.rmdir(d)
        for t, info in (r.get("copied") or {}).items():
            kept += self.remove_plugins(info["plugin"], written, info.get("home"))
            self.restore_backend(info["home"], (r.get("hermes_backend_prev") or {}).get(info["home"]))
        for f in ("frugal_hook.py", "RULES.md", "hook-state.json", "global.json"):
            if os.path.exists(os.path.join(self.d, f)):
                os.remove(os.path.join(self.d, f))
        if os.path.isdir(os.path.join(self.d, "once")):
            shutil.rmtree(os.path.join(self.d, "once"), ignore_errors=True)
        self.resync_bases(r.get("base"))      # the base's own install is the only copy again: whole text, own hooks
        for d in sorted(r.get("made_dirs", []), key=len, reverse=True):   # folders we made, only if now empty
            if os.path.isdir(d) and not os.listdir(d):
                os.rmdir(d)
        if kept:
            self.log.append("kept (you changed or added them): " + ", ".join(kept))
        self.log.append(f"your data is kept: {os.path.join(self.d, 'USER.md')}, your own text in every file, files "
                        f"you changed or added, usage logs, backups in {os.path.join(self.d, 'backup')}")
        return self.log

    @staticmethod
    def tiers_status(home):
        copied = os.path.isfile(os.path.join(home, "plugins", TIERS_BACKEND, "__init__.py"))
        on = hermes_plugin_enabled(home, TIERS_BACKEND)
        b = hermes_backend(home)
        state = "on" if copied and on and b == TIERS_BACKEND else "off"
        return (f"hermes tiers: {state} (plugin {'copied' if copied else 'missing'}, "
                f"{'enabled' if on else 'not enabled'}, delegation.backend={b})")

    def check(self):
        out, ok = [], True
        r = self.reg()
        tools = r.get("tools") or {}
        for t, f in (r.get("needs_user") or {}).items():
            out.append(f"{t}: needs user — {f} does not exist; not created (it would replace the default identity)")
        if not tools and r.get("needs_user"):
            for t, info in (r.get("copied") or {}).items():
                if t == "hermes" and info.get("plugin"):
                    out.append(self.tiers_status(info["home"]))
            out.insert(0, "OK")
            return "\n".join(out)
        if not tools:
            return "PROBLEMS\nnot installed for any tool (no agent tool found? use --hosts)"
        for t, info in tools.items():
            if info.get("via"):
                txt = read(info["file"]) or ""
                n = len(START_RE.findall(txt))
                out.append(f"{t}: loads the block from {info['file']} ({info['via']}) block={n}"); ok &= n == 1
                continue
            if info.get("rules_copy"):
                ex = os.path.isfile(info["rules_copy"])
                out.append(f"{t}: rules from {info['rules_copy']} ({'hook / read: list' if ex else 'MISSING'})"); ok &= ex
                continue
            if not info.get("file"):      # a tool that is not installed now: no rules block recorded for it
                continue
            txt = read(info["file"]) or ""
            n = len(START_RE.findall(txt)); b = len(txt.encode())
            if info.get("same_as"):
                out.append(f"{t}: same file as {info['same_as']} ({info['file']}) block={n}"); ok &= n == 1
                continue
            out.append(f"{t}: {info['file']} block={n} size={b}"); ok &= n == 1
            note = line_note(txt, os.path.basename(info["file"]))
            if note:
                out.append(note)
            cap = (HOSTS.H.get(info.get("tool", t)) or {}).get("cap")
            if cap and info.get("tool", t) == "hermes":
                cap = hermes_cap(info["file"], cap)
            if cap:
                size = b if cap[0] == "bytes" else len(txt)
                if size > cap[1]:
                    out.append(f"  over {cap[1]} {cap[0]} ({cap[2]}): {t} drops the rest; shorten it"); ok = False
                elif t == "codex" and size > SOFT_LIMIT:
                    out.append(f"  close to the 32 KiB limit (counts with the project AGENTS.md)")
            if "<!-- base-folder:start" in txt and START_RE.search(txt) and \
                    txt.find("<!-- base-folder:start") > START_RE.search(txt).start():
                out.append(f"  order: frugal block before the base block (should be after)"); ok = False
        for t, info in list(tools.items()) + list((r.get("copied") or {}).items()):
            if info.get("tool", t) == "hermes" and info.get("plugin"):
                out.append(self.tiers_status(os.path.dirname(os.path.dirname(info["plugin"]))))
        hooks = r.get("native_hooks") or []
        if hooks:
            out.append("hooks/plugins: " + ", ".join(hooks))
        for t, ti in (r.get("tiers") or {}).items():
            if ti.get("rows"):
                out.append(f"{t} tiers: " + ", ".join(f"{n}={m}" + (f"/{e}" if e else "") for n, m, e, _ in ti["rows"]))
        for path, rec in (r.get("edits") or {}).items():
            if rec.get("fmt") == "file" and not os.path.exists(path):
                out.append(f"  missing: {path} (re-run install --global)"); ok = False
        base = r.get("base")
        if base:
            if not os.path.isdir(base):
                out.append(f"knowledge base {base} is gone: re-run install --global"); ok = False
            else:
                out.append(f"user files: owned by the knowledge base {base}")
        elif not os.path.exists(os.path.join(self.d, "USER.md")):
            out.append("USER.md missing"); ok = False
        out.insert(0, "OK" if ok else "PROBLEMS")
        return "\n".join(out)


def usage_files():
    """Every usage.jsonl Frugal writes: hooks/plugins ($FRUGAL_HOME), the Hermes plugin (each profile), the proxy."""
    fs = [(os.path.join(frugal_home(), "usage.jsonl"), None)]
    hh = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    fs.append((os.path.join(hh, "frugal-bridge", "usage.jsonl"), "hermes"))
    prof = os.path.join(hh, "profiles")
    for p in sorted(os.listdir(prof)) if os.path.isdir(prof) else []:
        fs.append((os.path.join(prof, p, "frugal-bridge", "usage.jsonl"), f"hermes:{p}"))
    fs.append((os.path.expanduser("~/.local/share/frugal-bridge/proxy/usage.jsonl"), "proxy"))
    return fs


PRICE = {"opus": (5, 25, 0.5, 6.25), "sonnet": (3, 15, 0.3, 3.75), "haiku": (1, 5, 0.1, 1.25)}


def report(days=7, now=None):
    """One table over every tool: calls, tokens, ~cost at API list prices, biggest context, alerts."""
    import time
    now = now or time.time()
    rows, sess = {}, {}
    for path, tool in usage_files():
        if not os.path.isfile(path):
            continue
        for line in open(path, encoding="utf-8", errors="replace"):
            try:
                x = json.loads(line)
            except ValueError:
                continue
            if not isinstance(x, dict) or now - x.get("ts", 0) > days * 86400:
                continue
            t = x.get("tool") or tool or "?"
            m = x.get("model") or "?"
            a = rows.setdefault((t, m), dict(calls=0, input=0, output=0, cache_read=0, cache_write=0, cost=0.0))
            a["calls"] += 1
            for k in ("input", "output", "cache_read", "cache_write"):
                a[k] += int(x.get(k) or 0)
            p = next((v for k, v in PRICE.items() if k in m.lower()), None)
            if p:
                a["cost"] += (int(x.get("input") or 0) * p[0] + int(x.get("output") or 0) * p[1] +
                              int(x.get("cache_read") or 0) * p[2] + int(x.get("cache_write") or 0) * p[3]) / 1e6
            s = sess.setdefault((t, x.get("session") or x.get("conv") or "?"), dict(calls=0, maxctx=0, model=m))
            s["calls"] += 1; s["maxctx"] = max(s["maxctx"], int(x.get("context") or 0))
    if not rows:
        return f"Frugal-Bridge: no usage logged in the last {days} days (files: " + \
               ", ".join(p for p, _ in usage_files()) + ")"
    out = [f"Frugal-Bridge usage, last {days} days (cost at API list prices; plans weigh output more)",
           "| tool | model | calls | input | output | cache read | cache write | ~$ |", "|---|---|---|---|---|---|---|---|"]
    for (t, m), a in sorted(rows.items(), key=lambda kv: (-kv[1]["cost"], kv[0])):
        out.append(f"| {t} | {m} | {a['calls']} | {a['input']:,} | {a['output']:,} | {a['cache_read']:,} | "
                   f"{a['cache_write']:,} | {a['cost']:.2f} |")
    alerts = []
    for (t, sid), s in sess.items():
        lim = 100000 if any(k in s["model"].lower() for k in ("haiku", "flash", "mini", "luna", "nano")) else 150000
        if s["maxctx"] > lim:
            alerts.append(f"- {t} session {str(sid)[:18]}: context reached {s['maxctx'] // 1000}k ({s['model']}) → hand off earlier")
        if s["calls"] > 300:
            alerts.append(f"- {t} session {str(sid)[:18]}: {s['calls']} calls → split the work into sessions")
    if alerts:
        out.append("\nAlerts:\n" + "\n".join(alerts[:15]))
    return "\n".join(out)


def matrix_lines(g):
    """What each installed tool got, one line each (printed after install)."""
    r = g.reg()
    out = []
    for t, info in (r.get("tools") or {}).items():
        h = HOSTS.H.get(info.get("tool", t), {})
        rules = (f"via {info['via']}" if info.get("via") else "hook (RULES.md)" if info.get("rules_copy") and t == "cursor"
                 else "read: list" if info.get("rules_copy") else info.get("file", "?"))
        hk = "yes" if t in (r.get("native_hooks") or []) else ("plugin" if t == "hermes" else
                                                               "via claude-code" if h.get("hooks") in ("devin", "continue") and "claude-code" in r.get("tools", {}) else "no")
        ti = (r.get("tiers") or {}).get(t) or {}
        tiers = ", ".join(f"{n}={m}" + (f"/{e}" if e else "") for n, m, e, _ in ti.get("rows") or []) or \
            ("frugal-tiers backend" if t == "hermes" else "rules" if (h.get("tiers") or "").startswith("rules-") else "none")
        out.append(f"  {t}: rules {rules}; hooks {hk}; filter {'yes' if h.get('filter') and hk != 'no' else 'no'}; "
                   f"tiers {tiers}; proxy {h.get('proxy') or 'no'}")
    return out


def global_dir_args(argv):
    """--claude-config-dir DIR and --tool-dir TOOL=DIR (both repeatable) as [(tool, dir)]; None when a value is bad."""
    out = []
    for i, a in enumerate(argv):
        if a not in ("--claude-config-dir", "--tool-dir"):
            continue
        val = argv[i + 1] if i + 1 < len(argv) else ""
        if a == "--claude-config-dir":
            t, d = "claude-code", val
        else:
            t, _, d = val.partition("=")
        if not d or t not in EXTRA_TOOLS:
            print(f"{a} {val or '(no value)'}: want {'DIR' if a == '--claude-config-dir' else 'TOOL=DIR'}, TOOL one of "
                  f"{', '.join(EXTRA_TOOLS)}; nothing changed")
            return None
        out.append((t, os.path.abspath(os.path.expanduser(d))))
    return out


def main_global(argv):
    g = GlobalSetup()
    extra = global_dir_args(argv)
    if extra is None:
        return 2
    g.extra_dirs_arg = extra
    if "--base" in argv:
        g.base_arg = os.path.abspath(os.path.expanduser(argv[argv.index("--base") + 1]))
        if not is_base(g.base_arg):
            print(f"--base {g.base_arg}: no knowledge base there (.kits.json without base-folder); nothing changed")
            return 2
    hosts = None
    if "--hosts" in argv and argv[argv.index("--hosts") + 1] != "auto":
        hosts = argv[argv.index("--hosts") + 1].split(",")
    if argv[1] == "install":
        rep, log = g.install(hosts)
        print("\n".join(log)); print(rep)
        r = g.reg()
        for t, ds in (r.get("config_dirs") or {}).items():
            print(f"  {t}: also wired: {', '.join(ds)} (same block, hooks and settings as the default dir)")
        tools = r.get("tools", {})
        print("Enforcement on this machine (every folder, every new session):")
        print("\n".join(matrix_lines(g)))
        if "codex" in (r.get("native_hooks") or []):
            print("  codex: open /hooks once in Codex and trust the Frugal-Bridge hooks (Codex runs hooks only after review)")
        for t, f in (r.get("needs_user") or {}).items():
            print(f"  {t}: NEEDS USER — {f} does not exist and was not created (creating it would replace the")
            print(f"    tool's default identity). To turn the rules on there, create that file with your own identity text")
            print(f"    and re-run install --global, or paste this block into it:")
            print(getattr(g, "pending_block", ""))
            c = (r.get("copied") or {}).get(t)
            if c:
                print(f"  {t} plugin: copied to {c['plugin']} — enable it to turn it on (restarts that tool's gateway)")
        hh = HOSTS.root("hermes")
        on = "hermes" in tools and hermes_plugin_enabled(hh, "frugal-bridge")
        if "hermes" in tools and on:
            print(f"  hermes plugin: {tools['hermes'].get('plugin')} — enabled")
        elif "hermes" in tools:
            print(f"  plugin: copied to {tools['hermes'].get('plugin')} — enable it to turn it on (restarts that tool's gateway)")
        if ("hermes" in tools or "hermes" in (r.get("copied") or {})) and g.tiers_status(hh).startswith("hermes tiers: on"):
            print(f"  {g.tiers_status(hh)}")
        elif "hermes" in tools or "hermes" in (r.get("copied") or {}):
            print(f"  tiers (per-subagent cheap/mid/top models): turn on with")
            print(f"    hermes plugins enable {TIERS_BACKEND}")
            print(f"    hermes config set delegation.backend {TIERS_BACKEND}")
            prev = next(iter((r.get("hermes_backend_prev") or {}).values()), "default")
            print(f"    undo: hermes config set delegation.backend {prev} && hermes plugins disable {TIERS_BACKEND}")
        if r.get("base"):
            print(f"  user files: the knowledge base {r['base']} owns them (no second copy made)")
        else:
            print(f"  user file: {os.path.join(g.d, 'USER.md')} — fill it (language, answer style; agent names go in role files, not here)")
        print("  usage report: python3 kit/setup.py report [days]")
        return 0 if rep.startswith("OK") else 1
    if argv[1] == "uninstall":
        print("\n".join(g.uninstall())); return 0
    rep = g.check(); print(rep)
    return 0 if rep.startswith("OK") else 1


def main(argv):
    if len(argv) >= 2 and argv[1] == "report":
        print(report(int(argv[2]) if len(argv) > 2 and argv[2].isdigit() else 7)); return 0
    if len(argv) >= 2 and "--global" in argv and argv[1] in ("install", "uninstall", "check"):
        return main_global(argv)
    if len(argv) < 3 or argv[1] not in ("install", "uninstall", "check"):
        print(__doc__); return 2
    s = Setup(argv[2])
    hosts_arg = argv[argv.index("--hosts") + 1] if "--hosts" in argv else "auto"
    proxy_tools = []
    if hosts_arg == "auto":
        found, proxy_tools = detect(s.d)
        hosts = tuple(found) + ("claude-code", "gemini")  # pointer files are harmless and help those tools later
        hosts = tuple(dict.fromkeys(hosts))
    else:
        hosts = tuple(h for h in hosts_arg.split(",") if h and h != "none")
    home = None
    if "--hermes-home" in argv:
        home = argv[argv.index("--hermes-home") + 1]
    elif "hermes" in hosts:
        home = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    if argv[1] == "install":
        rep, log = s.install(hosts, home)
        print("\n".join(log)); print(rep)
        print("Enforcement on this machine:")
        print("  rules (AGENTS.md, skills): every agent that reads the project folder")
        for h in hosts:
            if h == "claude-code" and os.path.exists(s.p(".claude/settings.json")):
                print("  hooks: context watch + start files (agents with session/prompt hooks)")
            if h == "hermes" and home:
                print(f"  plugin: copied to {home}/plugins/frugal-bridge — enable it to turn it on (restarts that tool's gateway)")
        if proxy_tools:
            print(f"  proxy available for: {', '.join(proxy_tools)} — run adapter/proxy/frugal_proxy.py and point its base URL at it (optional)")
        return 0 if rep.startswith("OK") else 1
    if argv[1] == "uninstall":
        print("\n".join(s.uninstall())); return 0
    rep = s.check(); print(rep)
    return 0 if rep.startswith("OK") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
