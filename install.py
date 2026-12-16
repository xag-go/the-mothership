#!/usr/bin/env python3
"""The Mothership: one install for Skeleton Base (knowledge base) + Frugal-Bridge (token-saving rules).

Usage
  python3 install.py [install] [--base DIR] [--yes] [--no-frugal] [--watch|--no-watch] [--timer] [--mcp] [--dry-run]
                               [--force]
  python3 install.py check | status            [--base DIR]
  python3 install.py report [DAYS]             token usage of every tool Frugal-Bridge logs (its setup.py report)
  python3 install.py update                     [--base DIR] [--yes] [--force]
  python3 install.py uninstall                  [--base DIR] [--yes] [--keep-backups] [--no-backup] [--backup-dir DIR]
                                                [--purge [--yes-purge-BASENAME]]
  python3 install.py offsite                    one encrypted archive (the vault + the newest backups) for another
                                                machine: [--offsite-dir DIR] [--passphrase-file FILE] [--max-mb N]
                                                [--keep N] [--cipher age|openssl] [--timer] [--steps] [--no-vault]
  python3 install.py offsite --restore ARCHIVE --to DIR      decrypt and unpack one archive into an empty folder
  python3 install.py boot-check                 doctor + failed user units, sent to the base's notify command
                                                [--wait SECONDS] [--settle SECONDS] [--no-notify]

uninstall first writes a full backup of the base (.git and dotfiles too) to ~/skeleton-base-backups/
NAME-YYYYmmdd-HHMMSS.tar.gz (mode 600) and prints a restore command; it removes only what the products added and
you did not change. --purge (delete the base) asks you to type the base's folder name, always backs up first.

Python 3.10+ standard library only. Works offline from the vendored copies in components/ (checked against
components.lock before anything is written). Nothing leaves your machine. See README.md and docs/DESIGN.md.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

VERSION = "1.5.1"
ROOT = Path(__file__).resolve().parent
LOCK = "components.lock"
STATE = ".mothership.json"
DEFAULT_BASE = "~/skeleton-base-home"
SB, FB = "skeleton-base", "frugal-bridge"
COMPONENTS = (SB, FB)
WATCH_UNITS = ["skeleton-base-watch.service", "skeleton-base-collect.timer", "skeleton-base-tidy.timer",
               "skeleton-base-review.timer"]          # review: Skeleton Base 1.8.4+ connect
TIMER_UNITS = ["skeleton-base-collect.timer", "skeleton-base-tidy.timer",   # tidy: Skeleton Base 1.5.0+ connect
               "skeleton-base-review.timer"]                                # review: 1.8.4+
UNIT_DIR = ".config/systemd/user"
PAYLOAD = ("install.py", LOCK, "components", "LICENSE", "README.md", "CHANGELOG.md")
SKIP = {"__pycache__", ".git"}
BASE_START = "<!-- base-folder:start"
FRUGAL_START_RE = re.compile(r"<!-- frugal-bridge:start[^>]*-->")
PATH_RE = re.compile(r"<!-- base-folder:start[^>]*-->.*?^Path: *(.+?) *$", re.S | re.M)
FRUGAL_MARK = ".frugal-bridge-home"        # Frugal-Bridge 2.70+: marks its folder while it keeps files there
FRUGAL_MARK_TEXTS = (b"Frugal-Bridge's own folder: do not put other things in the root of it; uninstall keeps this file.\n",)
# keep every text a vendored Frugal ever wrote: a marker from an older release must still be recognised
BACKUPS_DIR = "skeleton-base-backups"     # under HOME, outside the base
# files in the base the products own (their removal or rewrite is expected); anything else that a product removed
# is put back from the backup archive. Unmodified kit files are recognised by their bytes.
OWNED = {".kits.json", STATE, "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".gitignore", ".claude/settings.json",
         ".gemini/settings.json", "maps/brain.canvas", "maps/brain.html", ".brain/map.json", ".brain/search.db",
         ".brain/watch.lock", ".brain/collector.lock", ".brain/kick",
         # pages Skeleton Base 1.7.4+ writes itself (it keeps them on uninstall when the owner added text)
         "wiki/glossary.md", "wiki/how-this-base-works.md", "wiki/sessions.md", "wiki/memories.md", "wiki/dashboard.md",
         "wiki/decisions-newest.base", "wiki/projects-by-status.base", "wiki/stale-pages.base", "wiki/plans.md",
         "wiki/products.md", "wiki/server.md"}   # 1.2.37: the products and server pages (Skeleton Base 1.7.7+)
# builds the base's products page with the base's own brain.py (argv: brain.py, base)
PRODUCTS_PAGE_PY = ("import importlib.util, sys; s = importlib.util.spec_from_file_location('brain', sys.argv[1]); "
                    "b = importlib.util.module_from_spec(s); s.loader.exec_module(b); b.products_page(sys.argv[2])")
OWNED_PREFIXES = (".brain/pycache/", "wiki/weekly/")
STEPS = ("stage", "base-init", "frugal-project", "connect", "frugal-global", "frugal-kit-key", "claude-access", "reconnect",
         "systemd", "checks")
# off-site copy: one encrypted archive in a folder of its own, outside the base, for another machine to pull
OFFSITE_DIR = "~/offsite-copy"
OFFSITE_KEY = "~/.config/the-mothership/offsite.key"   # the passphrase file: never in the base, the vault or the folder
OFFSITE_KEY_NV = "~/.config/the-mothership/offsite-novault.key"   # the --no-vault copies: never the older key's path
OFFSITE_CFG = "offsite.json"                           # in $MOTHERSHIP_HOME: the choices of the first run + the last copy
OFFSITE_MAX_MB = 500                                   # cap for the backup items in one archive (the vault always goes in)
OFFSITE_KEEP = 3                                       # archives kept in the folder
OFFSITE_MAX_AGE_DAYS = 2                               # check warns when the newest archive is older
OFFSITE_RE = re.compile(r"^offsite-.+-\d{8}-\d{6}(?:-\d+)?(?:\.novault)?\.tar\.gz\.(enc|age)$")
OPENSSL_ENC = ["enc", "-aes-256-cbc", "-pbkdf2", "-iter", "600000", "-md", "sha256"]
OFFSITE_SERVICE, OFFSITE_TIMER = "the-mothership-offsite.service", "the-mothership-offsite.timer"
BOOT_UNIT = "the-mothership-boot-check.service"
OWN_UNITS = (OFFSITE_SERVICE, OFFSITE_TIMER, BOOT_UNIT)
PINNED_UNITS = "ops/systemd"                           # Skeleton Base 1.7.5+: where a base with pinned units keeps them
RESTORE_PAGE = "wiki/sops/restore.md"
BASE_STATE_FILES = (STATE, ".kits.json", "engines.json", "projects.json")


class Fail(Exception):
    pass


# ------------------------------------------------------------------ small helpers
def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def read(p):
    try:
        return Path(p).read_text(encoding="utf-8")
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError, UnicodeDecodeError):
        return None


def load_json(p, default=None):
    t = read(p)
    if t is None:
        return default
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        return default


def dump(obj):
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_if_changed(p, text):
    p = Path(p)
    if read(p) != text:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, p)


def home():
    return Path(os.path.expanduser("~"))


def mothership_home():
    e = os.environ.get("MOTHERSHIP_HOME")
    if e:
        return Path(e).expanduser()
    x = os.environ.get("XDG_DATA_HOME")
    return (Path(x).expanduser() if x else home() / ".local" / "share") / "the-mothership"


def frugal_home():
    e = os.environ.get("FRUGAL_HOME")
    return Path(e).expanduser() if e else home() / ".frugal-bridge"


def platform_name():
    return os.environ.get("MOTHERSHIP_PLATFORM") or sys.platform


def is_linux():
    return platform_name().startswith("linux")


def sb_tools_table(root=ROOT):
    """Skeleton Base's own tool table (brain.py TOOLS, 1.4.0+) from the vendored copy; {} when it has none."""
    f = Path(root) / "components" / SB / "tools" / "brain.py"
    src = read(f) or ""
    if "\nTOOLS = " not in src:
        return {}
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location("mothership_sb_brain", f)
        mod = importlib.util.module_from_spec(spec)
        old = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec.loader.exec_module(mod)
        finally:
            sys.dont_write_bytecode = old
        return dict(getattr(mod, "TOOLS", {}) or {})
    except Exception:                    # an unreadable table only costs the extra paths below
        return {}


def tool_rules_files():
    """User-level rules files Skeleton Base may connect (used to find an already connected base): every rules file
    of its tool table (all known tools), plus the fixed list older Skeleton Base releases used."""
    e, h = os.environ.get, home()
    c = Path(e("CLAUDE_CONFIG_DIR") or h / ".claude")
    x = Path(e("CODEX_HOME") or h / ".codex")
    m = Path(e("HERMES_HOME") or h / ".hermes")
    out = [c / "CLAUDE.md", x / "AGENTS.md", h / ".gemini/GEMINI.md", h / ".qwen/QWEN.md",
           h / ".config/opencode/AGENTS.md", h / ".codeium/windsurf/memories/global_rules.md",
           h / ".kiro/steering/skeleton-base.md", h / ".openclaw/workspace/AGENTS.md", m / "SOUL.md"]
    roots = {".claude": c, ".codex": x, ".hermes": m}
    for row in sb_tools_table().values():
        for rel, _how in row.get("rules") or ():
            first, rest = (rel.split("/", 1) + [""])[:2]
            f = (roots[first] / rest) if first in roots and rest else h / rel
            if f not in out:
                out.append(f)
    return out


def json_configs():
    """Tool settings files the products merge keys into (JSON has no blocks; they rewrite its formatting)."""
    e, h = os.environ.get, home()
    return [Path(e("CLAUDE_CONFIG_DIR") or h / ".claude") / "settings.json", h / ".gemini" / "settings.json"]


def test_hook(kind, step):
    """Fault injection for the test suite only: MOTHERSHIP_TEST_FAIL / MOTHERSHIP_TEST_KILL = step name."""
    if os.environ.get("MOTHERSHIP_TEST_FAIL") == step and kind == "fail":
        raise Fail(f"test failure injected after step {step}")
    if os.environ.get("MOTHERSHIP_TEST_KILL") == step and kind == "kill":
        sys.stdout.flush()
        os._exit(9)


# ------------------------------------------------------------------ lock and manifests
def iter_files(d):
    d = Path(d)
    for root, dirs, files in os.walk(d):
        dirs[:] = sorted(x for x in dirs if x not in SKIP)
        for f in sorted(files):
            if f.endswith(".pyc"):
                continue
            p = Path(root) / f
            yield p.relative_to(d).as_posix(), p


def manifest_text(d):
    rows = sorted((rel, sha_bytes(p.read_bytes())) for rel, p in iter_files(d))
    return "".join(f"{h}  {rel}\n" for rel, h in rows)


def parse_manifest(text):
    out = {}
    for line in (text or "").splitlines():
        if "  " in line:
            h, rel = line.split("  ", 1)
            out[rel] = h
    return out


def verify_lock(root=ROOT):
    """[] when every vendored file matches components.lock, else one line per problem."""
    root = Path(root)
    lock = load_json(root / LOCK)
    if not isinstance(lock, dict) or not isinstance(lock.get("components"), dict):
        return [f"{LOCK} is missing or not valid JSON ({root / LOCK})"]
    probs = []
    for name in COMPONENTS:
        ent = lock["components"].get(name)
        if not ent:
            probs.append(f"{name}: not listed in {LOCK}")
            continue
        d = root / ent.get("path", f"components/{name}")
        mf = root / ent.get("manifest", f"components/{name}.manifest")
        if not d.is_dir():
            probs.append(f"{name}: vendored copy missing ({d.relative_to(root)}/)")
            continue
        stored = read(mf)
        if stored is None:
            probs.append(f"{name}: manifest missing ({mf.relative_to(root)})")
            continue
        if sha_bytes(stored.encode()) != ent.get("manifest_sha256"):
            probs.append(f"{name}: manifest does not match {LOCK} (manifest_sha256)")
        now = manifest_text(d)
        if now != stored:
            a, b = parse_manifest(stored), parse_manifest(now)
            diff = [f"changed {r}" for r in sorted(a) if r in b and a[r] != b[r]]
            diff += [f"missing {r}" for r in sorted(a) if r not in b]
            diff += [f"extra {r}" for r in sorted(b) if r not in a]
            more = f" (+{len(diff) - 8} more)" if len(diff) > 8 else ""
            probs.append(f"{name}: vendored files do not match the lock: " + ", ".join(diff[:8]) + more)
    return probs


def component_release(root, name, ent):
    """1.2.36: the product release of a vendored component, read from its own files (Frugal-Bridge: RELEASE in
    kit/setup.py; Skeleton Base: RELEASE in tools/brain.py); None when it has none. The lock's "version" stays what
    it was (Frugal-Bridge: the rules-block format "6", not a release)."""
    d = Path(root) / ent.get("path", f"components/{name}")
    if name == SB:
        return release_in(d / "tools" / "brain.py")
    if (d / "kit" / "setup.py").is_file():
        rel = frugal_kit_release(d)
        return release_text(rel) if rel != (0,) else None
    return None


def lock_summary(root=ROOT):
    lock = load_json(Path(root) / LOCK) or {}
    out = {}
    for n, e in sorted((lock.get("components") or {}).items()):
        out[n] = {k: e.get(k) for k in ("commit", "version", "manifest_sha256")}
        rel = component_release(root, n, e)
        if rel:
            out[n]["release"] = rel
    return out


def drop_frugal_mark(fh, created_dirs):
    """Frugal-Bridge 2.70+ keeps <its folder>/.frugal-bridge-home while it keeps files there (its backups). After the
    undo moved those backups away, the marker goes when ALL hold: fh is the default ~/.frugal-bridge; this install
    made that folder (created_dirs); fh is a real folder; the marker is a plain file (not followed) with Frugal's own
    text; beside it there is nothing, or only an empty real folder `backup`. Then plain unlink; prune removes the
    empty folders. Returns a line to say, or None."""
    fh = Path(fh)
    if os.path.abspath(fh) != os.path.abspath(home() / ".frugal-bridge") or str(fh) not in set(created_dirs):
        return None
    mk = fh / FRUGAL_MARK
    try:
        if fh.is_symlink() or not fh.is_dir():
            return None
        names = set(os.listdir(fh))
        bk = fh / "backup"
        if FRUGAL_MARK not in names or names - {FRUGAL_MARK, "backup"} \
                or ("backup" in names and (bk.is_symlink() or not bk.is_dir() or os.listdir(bk))):
            return None
        if not stat.S_ISREG(os.lstat(mk).st_mode):
            return None
        fd = os.open(mk, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as f_:
            if f_.read(4096) not in FRUGAL_MARK_TEXTS:
                return None
        os.unlink(mk)
        return f"- removed {mk} (Frugal-Bridge's marker; nothing else of it was left there)"
    except OSError as ex:
        return f"- kept {mk}: could not check or remove it ({ex.strerror or ex})"


# ------------------------------------------------------------------ snapshots (created folders, backups)
def walk_dirs(root, depth):
    out = set()
    root = Path(root)
    if not root.is_dir():
        return out
    base = len(root.parts)
    for r, dirs, _ in os.walk(root):
        p = Path(r)
        out.add(str(p))
        if len(p.parts) - base >= depth:
            dirs[:] = []
    return out


def chain(p):
    """p and its parents up to (not including) the home folder."""
    out, p, h = [], Path(p), home()
    if h not in p.parents:
        return [p]
    while p != h and p != p.parent and h in p.parents:
        out.append(p)
        p = p.parent
    return out


def dir_roots(base):
    h, e = home(), os.environ.get
    roots = [h / ".claude", h / ".codex", h / ".gemini", h / ".qwen", h / ".config", h / ".hermes", h / ".openclaw",
             h / ".codeium", h / ".kiro", h / ".local/share", frugal_home(), mothership_home()]
    roots += [Path(v) for v in (e("CLAUDE_CONFIG_DIR"), e("CODEX_HOME"), e("HERMES_HOME"), e("OPENCLAW_STATE_DIR"),
                                e("COPILOT_HOME")) if v]
    for v in ((load_json(Path(base) / STATE, {}) or {}).get("options") or {}).get("tool_dirs") or []:
        roots.append(Path(v.partition("=")[2]))      # extra config dirs wired with --tool-dir
    return roots, [Path(base), frugal_home(), mothership_home()]


def dir_snapshot(base):
    roots, chains = dir_roots(base)
    s = set()
    for r in roots:
        s |= walk_dirs(r, 3)
    for c in chains:
        s |= {str(p) for p in chain(c) if p.is_dir()}
    return s


def backup_roots(base):
    return [frugal_home() / "backup", Path(base) / ".brain" / "backups", Path(base) / ".frugal-bridge" / "backup",
            Path(base) / ".base-folder" / "backup"]


def backup_snapshot(base):
    out = set()
    for r in backup_roots(base):
        if r.is_dir():
            out |= {str(x) for x in r.iterdir()}
    return out


def shq(s):
    s = str(s)
    return s if re.fullmatch(r"[A-Za-z0-9_./:@%+=,-]+", s) else "'" + s.replace("'", "'\\''") + "'"


def archive_base(base, dest=None):
    """Write the WHOLE base (dotfiles, .git, everything) to DEST/BASENAME-TIME.tar.gz (mode 600, folder 700),
    outside the base; read it back to prove it is complete. Returns (archive path, number of files)."""
    import io
    import tarfile
    import time
    base = Path(base).resolve()
    dest = Path(os.path.expanduser(str(dest))).resolve() if dest else (home() / BACKUPS_DIR).resolve()
    if dest == base or base in dest.parents:
        raise Fail(f"backup: {dest} is inside the base {base}; pass --backup-dir DIR outside it")
    dest.mkdir(parents=True, exist_ok=True)
    os.chmod(dest, 0o700)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out, n = dest / f"{base.name}-{stamp}.tar.gz", 2
    while out.exists():
        out, n = dest / f"{base.name}-{stamp}-{n}.tar.gz", n + 1
    tmp = out.with_name("." + out.name + ".part")
    names = []
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh, tarfile.open(fileobj=fh, mode="w:gz") as tar:
            tar.addfile(tar.gettarinfo(str(base), arcname=base.name))
            for cur, dirs, files in os.walk(base):
                dirs.sort()
                for name in dirs + sorted(files):
                    pth = Path(cur) / name
                    arc = base.name + "/" + pth.relative_to(base).as_posix()
                    ti = tar.gettarinfo(str(pth), arcname=arc)
                    if ti is None:
                        continue
                    if ti.isreg():
                        data = pth.read_bytes()
                        ti.size = len(data)
                        tar.addfile(ti, io.BytesIO(data))
                        names.append(arc)
                    else:
                        tar.addfile(ti)
                dirs[:] = [d for d in dirs if not (Path(cur) / d).is_symlink()]
            fh.flush()
            os.fsync(fh.fileno())
        with tarfile.open(tmp, "r:gz") as tar:
            got = sorted(m.name for m in tar if m.isreg())
        if got != sorted(names):
            raise Fail("backup: the archive did not read back complete")
        os.replace(tmp, out)
        os.chmod(out, 0o600)
    except BaseException:
        if tmp.exists():
            tmp.unlink()
        raise
    return out, len(names)


def archive_paths(paths, name, dest=None):
    """Put files/folders (absolute paths) into DEST/NAME-TIME.tar.gz (mode 600), stored under their full path."""
    import tarfile
    import time
    dest = Path(os.path.expanduser(str(dest))).resolve() if dest else (home() / BACKUPS_DIR).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    os.chmod(dest, 0o700)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out, n = dest / f"{name}-{stamp}.tar.gz", 2
    while out.exists():
        out, n = dest / f"{name}-{stamp}-{n}.tar.gz", n + 1
    tmp = out.with_name("." + out.name + ".part")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh, tarfile.open(fileobj=fh, mode="w:gz") as tar:
            for pth in paths:
                tar.add(pth, arcname=str(pth).lstrip(os.sep))
        with tarfile.open(tmp, "r:gz") as tar:
            tar.getmembers()
        os.replace(tmp, out)
        os.chmod(out, 0o600)
    except BaseException:
        if tmp.exists():
            tmp.unlink()
        raise
    return out


def restore_line(archive, base):
    base = Path(base).resolve()
    return f"mkdir -p {shq(base.parent)} && tar -xpzf {shq(archive)} -C {shq(base.parent)}"


def file_index(base):
    """rel -> sha256 of every file in the base (symlinks: 'link:target'), .git excluded (never touched)."""
    out, base = {}, Path(base)
    if not base.is_dir():
        return out
    for cur, dirs, files in os.walk(base):
        c = Path(cur)
        if c == base and ".git" in dirs:
            dirs.remove(".git")
        links = [d for d in dirs if (c / d).is_symlink()]
        dirs[:] = [d for d in dirs if d not in links]
        for name in files + links:
            pth = c / name
            rel = pth.relative_to(base).as_posix()
            try:
                out[rel] = "link:" + os.readlink(pth) if pth.is_symlink() else sha_bytes(pth.read_bytes())
            except OSError:
                pass
    return out


def kit_hashes(*roots):
    out = set()
    for r in roots:
        if Path(r).is_dir():
            for _, f in iter_files(r):
                out.add(sha_bytes(f.read_bytes()))
    return out


def kept_report(base):
    base = Path(base)
    if not base.is_dir():
        return []
    lines = [f"Your data is kept in {base}:"]
    for p in sorted(base.iterdir(), key=lambda x: x.name):
        if p.name == ".git":
            n = "?"
            if shutil.which("git"):
                r = subprocess.run(["git", "-C", str(base), "rev-list", "--count", "--all"], capture_output=True,
                                   text=True)
                n = r.stdout.strip() if r.returncode == 0 else "?"
            lines.append(f"  .git/  git repository and history ({n} commits), untouched")
        elif p.is_dir() and not p.is_symlink():
            lines.append(f"  {p.name}/  {sum(1 for f in p.rglob('*') if f.is_file() or f.is_symlink())} file(s)")
        else:
            lines.append(f"  {p.name}")
    return lines


# ------------------------------------------------------------------ the installed products
def kits(base):
    return (load_json(Path(base) / ".kits.json", {}) or {}).get("kits", {}) or {}


def frugal_reg():
    r = load_json(frugal_home() / "global.json")
    return r if isinstance(r, dict) else None


def parse_path_value(v):
    """The folder in a `Path:` line: as it is, or wrapped in one of " ' ` (a path with spaces; no escaping)."""
    v = v.strip()
    if len(v) >= 2 and v[0] in "\"'`" and v[0] in v[1:]:
        if v[0] == '"' and v.endswith('"') and v.count('"') > 2:
            try:
                return json.loads(v)          # Skeleton Base's fallback for a path holding all three quotes
            except json.JSONDecodeError:
                pass
        return v[1:v.index(v[0], 1)]
    return v


def connected_base():
    for f in tool_rules_files():
        m = PATH_RE.search(read(f) or "")
        if m:
            d = Path(os.path.expanduser(parse_path_value(m.group(1))))
            if "base-folder" in kits(d):
                return d
    r = frugal_reg()
    if r and r.get("base") and "base-folder" in kits(r["base"]):
        return Path(r["base"])
    return None


def frugal_kit_version(kit):
    """The rules-block marker VERSION of a Frugal-Bridge kit (kit/setup.py); 0 when unknown. Not a release number."""
    m = re.search(r'^VERSION *= *"?(\d+)', read(Path(kit) / "kit" / "setup.py") or "", re.M)
    return int(m.group(1)) if m else 0


def frugal_kit_release(kit):
    """The RELEASE of a Frugal-Bridge kit as a tuple ("2.42" -> (2, 42)); (0,) when the kit has none (older kits)."""
    m = re.search(r'^RELEASE *= *"(\d+(?:\.\d+)*)"', read(Path(kit) / "kit" / "setup.py") or "", re.M)
    return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)


def release_text(rel):
    return ".".join(map(str, rel))


def own_frugal_kit():
    """A Frugal-Bridge kit the user has on their own (Skeleton Base looks in the same places)."""
    reg = frugal_reg() or {}
    for c in (os.environ.get("FRUGAL_BRIDGE_KIT"), reg.get("kit"), str(home() / "frugal-bridge")):
        if c and (Path(c).expanduser() / "kit" / "setup.py").is_file():
            return Path(c).expanduser()
    return None


def version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "")))


def release_in(brain_py):
    m = re.search(r'^RELEASE *= *"([^"]+)"', read(brain_py) or "", re.M)
    return m.group(1) if m else None


def base_release(base):
    """(release, sha256 of tools/brain.py) of the Skeleton Base already in a folder. The release comes from
    .kits.json (kits.base-folder.release, 1.3.2+) or the RELEASE line of its brain.py; None = older or unknown."""
    b = Path(base) / "tools" / "brain.py"
    rel = (kits(base).get("base-folder") or {}).get("release") or release_in(b)
    return rel, (sha_bytes(b.read_bytes()) if b.is_file() else None)


def frugal_reads_quoted_paths(kit_dir):
    """Frugal-Bridge versions that read a quoted `Path:` value (a base path with spaces) have parse_base_path."""
    return "def parse_base_path" in (read(Path(kit_dir) / "kit" / "setup.py") or "")


def lint_lines(out):
    """The problem lines of `brain.py lint` output (its warning lines and the summary line left out)."""
    return [l for l in out.splitlines() if l.strip() and not l.startswith("warning:") and not l.startswith("lint (")]


def systemctl_ok():
    if not shutil.which("systemctl"):
        return False
    try:
        r = subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def systemctl(*args):
    try:
        r = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=60)
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as ex:
        return 1, str(ex)


# ------------------------------------------------------------------ off-site copy, own units, notify
def inside(p, root):
    """True when p is root or lies under it (both resolved: a link into root counts as inside)."""
    # realpath, not Path.resolve(): Python 3.10-3.12 raise RuntimeError on a link loop, realpath does not
    p, root = Path(os.path.realpath(p)), Path(os.path.realpath(root))
    return p == root or root in p.parents


def vault_root(base):
    """Skeleton Base's vault folder: engines.json "vault", else ~/.<base folder name>-secret (its own rule)."""
    v = (load_json(Path(base) / "engines.json", {}) or {}).get("vault")
    if isinstance(v, str) and v.strip():
        return Path(os.path.abspath(os.path.expanduser(v)))
    return home() / f".{Path(base).resolve().name}-secret"


def unit_esc(s):
    """One word of an ExecStart= / Environment= line: % and $ doubled, quoted when it holds a space or a quote."""
    s = str(s)
    if "\n" in s or "\r" in s:
        raise Fail(f"a path with a line break cannot go into a systemd unit: {s!r}")
    s = s.replace("%", "%%").replace("$", "$$").replace("\\", "\\\\")
    return '"' + s.replace('"', '\\"') + '"' if any(c.isspace() for c in s) or any(c in s for c in "\"';") else s


def own_unit_dir(base):
    """Where our units go: the base's ops/systemd when Skeleton Base keeps its own units there (pinned), else the
    user folder ~/.config/systemd/user."""
    ops = Path(base) / PINNED_UNITS
    if any((ops / u).is_file() for u in WATCH_UNITS):
        return ops
    return home() / UNIT_DIR


def own_unit_texts(base, payload):
    """Unit name -> text: the off-site copy (service + daily timer) and the check after boot (oneshot)."""
    inst, b = unit_esc(Path(payload) / "install.py"), unit_esc(base)
    env = ""
    if os.environ.get("MOTHERSHIP_HOME") or os.environ.get("XDG_DATA_HOME"):
        env = "Environment=" + unit_esc(f"MOTHERSHIP_HOME={mothership_home()}") + "\n"
    head = "Type=oneshot\nWorkingDirectory=" + str(base).replace("%", "%%") + "\n" + env
    return {
        OFFSITE_SERVICE: "[Unit]\nDescription=The Mothership: encrypted off-site copy (newest backups; no vault)\n\n"
                         f"[Service]\n{head}ExecStart=/usr/bin/env python3 {inst} offsite --base {b} --no-vault\n"
                         "TimeoutStartSec=2h\nNice=10\n",
        OFFSITE_TIMER: "[Unit]\nDescription=The Mothership: daily off-site copy\n\n"
                       f"[Timer]\nOnCalendar=daily\nRandomizedDelaySec=30min\nPersistent=true\nUnit={OFFSITE_SERVICE}\n\n"
                       "[Install]\nWantedBy=timers.target\n",
        # a user manager has no network-online.target of its own: the command itself waits for a default route
        BOOT_UNIT: "[Unit]\nDescription=The Mothership: health check after boot (doctor + failed units, sent to the "
                   "notify command)\nAfter=network-online.target\n\n"
                   f"[Service]\n{head}ExecStart=/usr/bin/env python3 {inst} boot-check --base {b} --wait 180 "
                   "--settle 90\nTimeoutStartSec=15min\n\n[Install]\nWantedBy=default.target\n"}


def offsite_cfg():
    c = load_json(mothership_home() / OFFSITE_CFG)
    return c if isinstance(c, dict) else {}


def is_novault(name):
    """True for an archive made with --no-vault: `.novault` right after the date, before `.tar.gz`. The kind sits
    after the date, where no base folder name can reach (the name is offsite-BASE-DATE[-N][.novault].tar.gz.EXT),
    so a base with any name, `x+novault` or `x.novault` too, never looks like the other kind."""
    return bool(re.search(r"-\d{8}-\d{6}(?:-\d+)?\.novault\.tar\.gz\.(enc|age)$", str(name)))


def offsite_parts(names):
    """What an archive covers, from its file names: `vault`, `base-state`, and one `backups/LABEL` per backup
    folder (the entry inside it changes from day to day; the folder does not)."""
    return {"/".join(x.split("/")[:2]) if x.startswith("backups/") else x.split("/")[0]
            for x in names if "/" in x}


def offsite_mine(d, base_name, nv):
    """This base's archives of one kind (with or without the vault) in folder d, oldest first: the name must be
    exactly offsite-BASE-DATE[-N][.novault].tar.gz.EXT for this base, so other bases' copies never count."""
    r = re.compile(rf"^offsite-{re.escape(base_name)}-\d{{8}}-\d{{6}}(?:-\d+)?"
                   rf"{re.escape('.novault') if nv else ''}\.tar\.gz\.(enc|age)$")
    return [a for a in offsite_archives(d) if r.match(a.name)]


def offsite_archives(d):
    """Our archives in the off-site folder, oldest first."""
    d = Path(d)
    if not d.is_dir():
        return []
    fs = [f for f in d.iterdir() if f.is_file() and OFFSITE_RE.match(f.name)]
    return sorted(fs, key=lambda f: (f.stat().st_mtime_ns, f.name))


def offsite_warning(now=None):
    """None, or why the off-site copy needs a look (only once it was set up: offsite.json exists)."""
    import time
    c = offsite_cfg()
    if not c.get("dir"):
        return None
    arcs = offsite_archives(c["dir"])
    fix = "run `install.py offsite` and look at the timer (systemctl --user status " + OFFSITE_TIMER + ")"
    if not arcs:
        return f"no archive in {c['dir']}: {fix}"
    age = ((now or time.time()) - arcs[-1].stat().st_mtime) / 86400
    if age > OFFSITE_MAX_AGE_DAYS:
        return (f"the newest copy ({arcs[-1].name}) is {age:.1f} days old (limit {OFFSITE_MAX_AGE_DAYS}): {fix}")
    if c.get("key_unsaved") and Path(c["key_unsaved"]).is_file():
        return (f"a new passphrase file {c['key_unsaved']} was made for the daily copies (they are encrypted with it, "
                "not with the older one): copy it to your password manager or the other machine, outside the shared "
                "folder, then run `install.py offsite --key-saved`")
    last = c.get("last") if isinstance(c.get("last"), dict) else {}
    skipped = int(last.get("skipped") or 0) if (Path(c["dir"]) / str(last.get("archive") or "\0")).is_file() else 0
    if skipped:
        return f"the last copy skipped {skipped} unreadable file(s) (see `offsite.json`, or run `install.py offsite`)"
    return None


def tree_bytes(p, exclude=()):
    """Bytes of the regular files in p (a file or a folder; links are not followed)."""
    p = Path(p)
    if p.is_symlink():
        return 0
    if p.is_file():
        return p.stat().st_size
    n = 0
    if any(inside(p, x) for x in exclude):
        return 0
    for cur, dirs, files in os.walk(p):
        dirs[:] = [d for d in dirs if not any(inside(os.path.join(cur, d), x) for x in exclude)]   # never listed
        for f in files:
            try:
                st = os.lstat(os.path.join(cur, f))
            except OSError:
                continue
            n += st.st_size if os.path.isfile(os.path.join(cur, f)) and not os.path.islink(os.path.join(cur, f)) else 0
    return n


DATED = re.compile(r"\d{4}-\d{2}-\d{2}")


def newest_night(entry):
    """A backup entry that is itself a store of dated nights (backups/hermes-db/2026-12-13/, ...): its newest night
    (by name), so the copy holds one night, not every night the store keeps. Only when every child is a folder named
    YYYY-MM-DD...; any other entry: None (it is sent whole)."""
    try:
        if entry.is_symlink() or not entry.is_dir():
            return None
        kids = [k for k in entry.iterdir() if not k.name.startswith(".")]
        # every child a real folder named by date: dated FILES (one backup in parts, daily logs) are sent whole
        if not kids or any(k.is_symlink() or not k.is_dir() or not DATED.match(k.name) for k in kids):
            return None
        return max(kids, key=lambda k: (k.name, k.stat().st_mtime_ns))     # the date in the name decides, not mtime
    except OSError:
        return None


def offsite_plan(base, st, max_bytes, skip=(), vault=True):
    """What goes into one archive: [(name in the archive, path)], and [text] for what was left out. The vault whole;
    the base's small registry files; from each backup folder only its newest entry (a store of dated nights: its
    newest night), while the cap allows. Never the base itself: its notes are synced and in git already.
    vault=False (--no-vault): the vault is left out on purpose and never read."""
    base = Path(base)
    items, left_out = [], []
    v = vault_root(base)
    if not vault:
        left_out.append("vault: left out on purpose (--no-vault): the user that makes this copy must not read it")
    elif v.is_dir():
        items.append(("vault", v))
    else:
        left_out.append(f"vault: {v} does not exist (nothing to copy from it)")
    for f in BASE_STATE_FILES:
        if (base / f).is_file():
            items.append((f"base-state/{f}", base / f))
    fh = Path((st or {}).get("frugal_home") or frugal_home())
    roots = [("frugal-bridge-backup", fh / "backup"), ("base-brain-backups", base / ".brain" / "backups"),
             ("base-frugal-bridge-backup", base / ".frugal-bridge" / "backup"),
             ("base-folder-backup", base / ".base-folder" / "backup"), ("base-backups", base / "backups"),
             ("home-" + BACKUPS_DIR, home() / BACKUPS_DIR)]
    room = max_bytes
    for label, r in roots:
        try:
            if not r.is_dir() or any(inside(s, r) for s in skip):
                continue
            kids, stamps = [], {}
            for k in r.iterdir():
                if k.is_symlink() or k.name.startswith("."):
                    continue
                try:
                    stamps[k] = k.stat().st_mtime_ns
                except OSError as e:
                    left_out.append(f"{k}: cannot be read ({e.strerror or e}): skipped")
                    continue
                kids.append(k)
            if not kids:
                continue
            newest = max(kids, key=lambda k: (stamps[k], k.name))
            night = newest_night(newest)
            arc = f"{newest.name}/{night.name}" if night else newest.name
            newest = night or newest
            size = tree_bytes(newest, () if vault else (v,))
        except OSError as e:
            left_out.append(f"{r}: cannot be read ({e.strerror or e}): skipped")
            continue
        if size > room:
            left_out.append(f"{r}: newest entry {arc} is {size / 1e6:.1f} MB, over what is left of the cap "
                            f"({room / 1e6:.1f} MB): not copied")
            continue
        room -= size
        items.append((f"backups/{label}/{arc}", newest))
    return items, left_out


class _Exact:
    """Reads exactly `size` bytes from a file that may change while it is read (padded with zeros when it shrank)."""
    def __init__(self, fh, size):
        self.fh, self.left, self.short = fh, size, 0

    def read(self, n=-1):
        n = self.left if n is None or n < 0 else min(n, self.left)
        b = self.fh.read(n)
        if len(b) < n:
            self.short += n - len(b)
            b += b"\0" * (n - len(b))
        self.left -= n
        return b


def tar_add(tar, src, arc, names, errors, exclude=()):
    """Add a file or a folder under the name arc. Links stay links; a file that cannot be read is noted, not fatal."""
    vino = []

    def vault_inode(pth):
        """True when pth is a hard link of a file in an excluded folder (same device and inode). Only files with more
        than one link are asked; the excluded folder is stat'ed (never opened) once, and only when it can be."""
        if not vino:
            seen, blind = set(), []
            for x in exclude:
                try:
                    os.lstat(x)
                except FileNotFoundError:                # no vault: no file of it can be linked anywhere
                    continue
                except OSError as e:                     # there, but out of reach: nothing can be cleared
                    blind.append(e)
                    continue
                for cur, _d, fs in os.walk(x, onerror=lambda e: blind.append(e)):
                    for f in fs:
                        try:
                            q = os.lstat(os.path.join(cur, f))
                        except FileNotFoundError:        # removed meanwhile: it is no longer a vault file
                            continue
                        except OSError as e:             # listed but not stat'ed: its inode is unknown
                            blind.append(e)
                            continue
                        seen.add((q.st_dev, q.st_ino))
            vino.append(None if blind else seen)         # the vault cannot be walked: no hard link can be cleared
        if vino[0] is None:
            errors.append(f"{pth}: has several links and the vault cannot be checked: skipped")
            return True
        try:
            q = os.lstat(pth)
        except OSError:
            return False
        return (q.st_dev, q.st_ino) in vino[0]

    def one(pth, name):
        try:
            if exclude and os.path.isfile(pth) and not os.path.islink(pth) and os.lstat(pth).st_nlink > 1 \
                    and vault_inode(pth):
                return                                  # a hard link of a vault file: same secret, other name
            if os.path.isfile(pth) and not os.path.islink(pth):
                # opened before tar notes its inode: a file that cannot be opened never becomes the target of a
                # later hard-link entry (which would point at nothing in the archive)
                with open(pth, "rb") as fh:
                    ti = tar.gettarinfo(arcname=name, fileobj=fh)
                    if ti.isreg():
                        ex = _Exact(fh, ti.size)
                        tar.addfile(ti, ex)
                        if ex.short:
                            errors.append(f"{pth}: changed while it was read")
                        names.append(name)
                    else:
                        tar.addfile(ti)                 # a hard link of a file already in the archive
                return
            ti = tar.gettarinfo(str(pth), arcname=name)
            if ti is None:
                return                                  # a socket or the like
            tar.addfile(ti)
        except OSError as e:
            errors.append(f"{pth}: {e}")
    def skip(pth):                                       # never read a path that is (inside) an excluded one
        return any(inside(pth, x) for x in exclude)
    src = Path(src)
    if skip(src):
        return
    one(src, arc)
    if src.is_dir() and not src.is_symlink():
        for cur, dirs, files in os.walk(src, onerror=lambda e: errors.append(f"{e.filename}: {e.strerror}")):
            dirs.sort()
            dirs[:] = [d for d in dirs if not skip(Path(cur) / d)]
            for name in dirs + sorted(f for f in files if not skip(Path(cur) / f)):
                pth = Path(cur) / name
                one(pth, arc + "/" + pth.relative_to(src).as_posix())
            dirs[:] = [d for d in dirs if not (Path(cur) / d).is_symlink()]


def cipher_pick(key, asked=None):
    """'age' or 'openssl': what was asked, else what the key file is, else what is installed (age first)."""
    t = read(key) if Path(key).is_file() else None
    is_age = bool(t) and "AGE-SECRET-KEY-" in t
    if asked:
        c = asked
    elif t is not None:
        c = "age" if is_age else "openssl"
    else:
        c = "age" if shutil.which("age") and shutil.which("age-keygen") else "openssl"
    if t is not None and (c == "age") != is_age:
        raise Fail(f"{key} is {'an age key' if is_age else 'a passphrase'} file: it cannot be used with {c}")
    need = ["age"] + ([] if t is not None else ["age-keygen"]) if c == "age" else ["openssl"]
    miss = [n for n in need if not shutil.which(n)]
    if miss:
        raise Fail(f"the off-site copy needs {' and '.join(miss)} on PATH (install `age`, or `openssl`); nothing was "
                   "written")
    return c


def cipher_cmd(cipher, key, out=None, src=None):
    """The command that encrypts stdin into `out`, or (src given) decrypts `src` to stdout. The passphrase never
    appears in the command line: only the path of its file."""
    if cipher == "age":
        return ["age", "-d", "-i", str(key), str(src)] if src else ["age", "-e", "-i", str(key), "-o", str(out)]
    if src:
        return ["openssl", *OPENSSL_ENC, "-d", "-pass", f"file:{key}", "-in", str(src)]
    return ["openssl", *OPENSSL_ENC, "-salt", "-pass", f"file:{key}", "-out", str(out)]


def decrypt_line(cipher, key, archive, dest):
    if cipher == "age":
        return f"age -d -i {shq(key)} {shq(archive)} | tar -xzpf - -C {shq(dest)}"
    return (f"openssl {' '.join(OPENSSL_ENC)} -d -pass file:{shq(key)} -in {shq(archive)} | tar -xzpf - -C {shq(dest)}")


def key_create(cipher, key):
    """Make the passphrase file (mode 600, folder 700). age: an identity from age-keygen; openssl: 48 random bytes
    as text. Its content is never printed."""
    import secrets
    key = Path(key)
    if not key.parent.is_dir():                         # a folder we make is private; yours keeps its mode
        key.parent.mkdir(parents=True)
        os.chmod(key.parent, 0o700)
    if cipher == "age":
        r = subprocess.run(["age-keygen", "-o", str(key)], capture_output=True, text=True)
        if r.returncode or not key.is_file():
            raise Fail(f"age-keygen could not write {key}: {(r.stdout + r.stderr).strip()}")
    else:
        fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(secrets.token_urlsafe(48) + "\n")
    os.chmod(key, 0o600)


def offsite_build(items, left_out, dest, name, cipher, key, exclude=(), kind=""):
    """Stream a tar.gz of `items` straight into the cipher (no clear copy touches the disk), then decrypt it again
    and compare the file list: an archive that cannot be opened with the key is never kept.
    Returns (archive path, number of files, notes about unreadable files)."""
    import tarfile
    import tempfile
    import time
    import io
    dest = Path(dest)
    ext = "age" if cipher == "age" else "enc"
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out, n = dest / f"offsite-{name}-{stamp}{kind}.tar.gz.{ext}", 2
    while out.exists():
        out, n = dest / f"offsite-{name}-{stamp}-{n}{kind}.tar.gz.{ext}", n + 1
    tmp = out.with_name("." + out.name + ".part")
    names, errors = [], []
    manifest = "\n".join(
        [f"The Mothership {VERSION} off-site copy, made {time.strftime('%Y-%m-%d %H:%M:%S %z')}", f"cipher: {cipher}", "",
         "In this archive:"] + [f"  {arc}  <-  {src}" for arc, src in items] +
        ["", "Left out:"] + [f"  {x}" for x in left_out or ["nothing"]] +
        ["", "A file that could not be read is skipped and listed in the output of the run and in offsite.json "
             "(\"unreadable\"), not here."] +
        ["", "Restore: python3 install.py offsite --restore ARCHIVE --to EMPTY-FOLDER, then follow docs/RESTORE.md "
             "(or wiki/sops/restore.md in the base)."]) + "\n"
    try:
        if tmp.exists():
            tmp.unlink()
        with tempfile.TemporaryFile() as errf:
            old = os.umask(0o077)
            try:
                proc = subprocess.Popen(cipher_cmd(cipher, key, out=tmp), stdin=subprocess.PIPE,
                                        stdout=subprocess.DEVNULL, stderr=errf)
            finally:
                os.umask(old)
            try:
                with tarfile.open(fileobj=proc.stdin, mode="w|gz") as tar:
                    ti = tarfile.TarInfo("MANIFEST.txt")
                    data = manifest.encode()
                    ti.size, ti.mtime, ti.mode = len(data), int(time.time()), 0o600
                    tar.addfile(ti, io.BytesIO(data))
                    names.append("MANIFEST.txt")
                    for arc, src in items:
                        tar_add(tar, src, arc, names, errors, exclude)
                proc.stdin.close()
            except (BrokenPipeError, OSError) as ex:
                proc.kill()
                proc.wait()
                errf.seek(0)
                raise Fail(f"the off-site copy could not be encrypted with {cipher} ({ex}): "
                           f"{errf.read().decode(errors='replace').strip()[:400]}")
            if proc.wait() != 0:
                errf.seek(0)
                raise Fail(f"{cipher} failed: {errf.read().decode(errors='replace').strip()[:400]}")
        os.chmod(tmp, 0o600)
        got = offsite_list(cipher, key, tmp)
        if sorted(got) != sorted(names):
            raise Fail("the off-site copy did not read back complete with the passphrase file; nothing was kept")
        os.replace(tmp, out)
    except BaseException:
        if tmp.exists():
            tmp.unlink()
        raise
    h = hashlib.sha256()
    with open(out, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    side = out.with_name(out.name + ".sha256")
    side.write_text(f"{h.hexdigest()}  {out.name}\n", encoding="utf-8")
    os.chmod(side, 0o600)
    return out, len(names), errors


def offsite_open(cipher, key, archive):
    """(process, tar stream) of a decrypted archive; the caller reads the stream and then calls offsite_close."""
    import tarfile
    proc = subprocess.Popen(cipher_cmd(cipher, key, src=archive), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        return proc, tarfile.open(fileobj=proc.stdout, mode="r|gz")
    except (tarfile.TarError, OSError, EOFError) as ex:
        # Close our end of stdout first: openssl may be blocked writing to a full pipe (wrong key = garbage output),
        # and reading stderr before that would wait forever. After the close it gets EPIPE, exits and stderr ends.
        proc.stdout.close()
        try:
            err = proc.stderr.read().decode(errors="replace").strip()
        finally:
            proc.stderr.close()
            proc.kill()
            proc.wait()
        detail = f"{ex}; {err[:300]}" if err else str(ex)
        raise Fail(f"{archive} could not be opened with {key} ({cipher}): wrong passphrase file or damaged archive "
                   f"({detail})")


def offsite_list(cipher, key, archive, links=False):
    """Names of the regular files in the archive (links=True: hard links too, which also hold file content)."""
    import tarfile
    proc, tar = offsite_open(cipher, key, archive)
    try:
        return [m.name for m in tar if m.isreg() or (links and m.islnk())]
    except (tarfile.TarError, OSError, EOFError) as ex:
        raise Fail(f"{archive} did not read back ({ex})")
    finally:
        proc.stdout.close()
        proc.stderr.close()
        proc.wait()


def offsite_extract(cipher, key, archive, dest):
    """Decrypt and unpack into dest (must be empty or absent). Names that would leave dest are refused."""
    import tarfile
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    os.chmod(dest, 0o700)
    proc, tar = offsite_open(cipher, key, archive)
    n = 0
    kw = {"filter": "tar"} if hasattr(tarfile, "tar_filter") else {}
    try:
        for m in tar:
            parts = Path(m.name).parts
            if m.name.startswith("/") or ".." in parts:
                raise Fail(f"{archive}: unsafe name in the archive ({m.name}); stopped")
            tar.extract(m, dest, **kw)
            n += 1 if m.isreg() else 0
        while proc.stdout.read(1 << 16):     # read to the end, so openssl is not cut off on its last bytes
            pass
    except (tarfile.TarError, OSError, EOFError) as ex:
        raise Fail(f"{archive} could not be unpacked ({ex})")
    finally:
        proc.stdout.close()
        err = proc.stderr.read().decode(errors="replace").strip()
        proc.stderr.close()
        rc = proc.wait()
    if rc:
        raise Fail(f"{archive} could not be decrypted with {key} ({cipher}): {err[:300]}")
    return n


def syncthing_steps(d, key, cipher):
    """The exact steps to get the folder onto another machine with Syncthing (never run here: its GUI holds an API
    key and the device IDs), plus what to do with the passphrase file."""
    there = "found on PATH here" if shutil.which("syncthing") else \
        "NOT found on PATH here: install it first, or move the folder another way (rsync, a disk): the archive is encrypted either way"
    return [
        f"Share {d} with your other machine (Syncthing: {there}):",
        "  A. Your own machine (the archive is already encrypted with your passphrase file):",
        f"     1. This machine, Syncthing GUI (http://127.0.0.1:8384) > Add Folder: Folder Path {d}, Folder Label "
        "offsite-copy.",
        "     2. Advanced tab > Folder Type: Send Only. Sharing tab: tick the other machine. Save.",
        "     3. The other machine: accept the folder, choose its path (for example ~/offsite-copy), Advanced > Folder "
        "Type: Receive Only.",
        "        File Versioning there: Simple File Versioning, keep 5 (a bad copy can then never replace every good one).",
        "  B. A machine you do not fully trust (Syncthing encrypts once more):",
        "     1. As A.1, Folder Type Send Only.",
        "     2. Sharing tab > Untrusted (Encrypted): tick that device and type an encryption password for it. Save.",
        "     3. That device: accept the folder with Folder Type: Receive Encrypted (it stores unreadable data only).",
        "        Keep that password with the passphrase file: without it Syncthing cannot give the files back.",
        f"  The passphrase file {key} ({'an age key' if cipher == 'age' else 'openssl AES-256, PBKDF2'}) opens every "
        "archive. Put a copy where this machine's disk is not:",
        "  your password manager, or the other machine OUTSIDE the shared folder. Never in the base, the vault or "
        "the shared folder.",
        "  Without it the copies cannot be read; with only it and one archive everything in the vault comes back."]


def restore_page_text(base, d, key, cipher, payload):
    """wiki/sops/restore.md: how to get this machine back from the off-site copy (written once, then yours)."""
    today = os.environ.get("BRAIN_TODAY") or __import__("time").strftime("%Y-%m-%d")
    v = vault_root(base)
    return f"""---
title: Restore from the off-site copy
sources: [The Mothership install.py offsite]
updated: {today}
scope: private
---

# Restore from the off-site copy

What exists outside this machine: one encrypted archive per day in `{d}` (shared with another machine), made by
`install.py offsite`. It holds the vault (`{v}`), the base's registry files and the newest entry of each backup
folder. It does not hold the base itself: the notes are synced and in git. An archive whose name ends in `.novault.tar.gz...`
(the daily copy) holds no vault: take the vault from the newest archive without it, or from your own vault backup.

You need: one archive (`offsite-*.tar.gz.{'age' if cipher == 'age' else 'enc'}`) and the passphrase file (here: `{key}`; your copy
is in your password manager or on the other machine, outside the shared folder).

## Steps on a new or repaired machine
1. Copy the newest archive and the passphrase file to the machine. Check the archive: `sha256sum -c ARCHIVE.sha256`.
   (A machine that holds the folder as "Receive Encrypted" stores unreadable data: sync the folder from it to a
   machine you trust first, with the folder's encryption password.)
2. Unpack into an empty folder:
   `python3 {payload}/install.py offsite --restore ARCHIVE --passphrase-file KEYFILE --to ~/restore`
   Without The Mothership: `mkdir -p ~/restore && cd ~ && {decrypt_line(cipher, 'KEYFILE', 'ARCHIVE', 'restore')}`
   ({'needs `age`' if cipher == 'age' else 'needs OpenSSL 1.1.1+ or LibreSSL 3.1+'}).
3. Read `~/restore/MANIFEST.txt`: what is in the archive and what was left out.
4. The vault (only in an archive made without `--no-vault`, a name without `.novault.`): `mv ~/restore/vault {v}` and
   `chmod 700 {v}` (only when no vault is there; never over a live one).
5. The base: clone it from its git remote, or let the sync bring the notes back, into `{base}`.
6. The products: get The Mothership and run `python3 install.py --base {base} --yes`.
7. The links from the base into the vault: `python3 tools/brain.py doctor` in the base names what is missing;
   `~/restore/base-state/engines.json` lists which tool folders have vault links.
8. Backups, when you need an older state: `~/restore/backups/` (one newest entry per backup folder).
9. Check: `python3 {payload}/install.py check`, then make a fresh copy: `install.py offsite`.

## Keep it working
- `install.py check` warns when the newest copy is older than {OFFSITE_MAX_AGE_DAYS} days.
- The daily timer: `systemctl --user status {OFFSITE_TIMER}`.
- Try a restore into a scratch folder a few times a year: an untested copy is a hope, not a backup.
"""


def wait_network(seconds):
    """Wait until a default route exists (Linux /proc/net/route), at most `seconds`. True when it does."""
    import time
    end = time.time() + max(0, seconds)
    while True:
        t = read("/proc/net/route")
        if t is None or any(l.split()[1:2] == ["00000000"] for l in t.splitlines()[1:]):
            return True
        if time.time() >= end:
            return False
        time.sleep(2)


def notify(base, title, text):
    """The base's notify command (.brain/notify.json {"command": [...]}; Skeleton Base's contract): it gets
    {"title", "text"} as JSON on stdin. Returns None when none is set, else (ok, message)."""
    cmd = (load_json(Path(base) / ".brain" / "notify.json", {}) or {}).get("command")
    if not (isinstance(cmd, list) and cmd and all(isinstance(x, str) for x in cmd)):
        return None
    try:
        r = subprocess.run(cmd, input=json.dumps({"title": title, "text": text}), capture_output=True, text=True,
                           timeout=60)
    except (OSError, subprocess.SubprocessError) as ex:
        return False, str(ex)
    return r.returncode == 0, f"exit {r.returncode}"


# ------------------------------------------------------------------ runner
class Mothership:
    def __init__(self, args):
        self.a = args
        self.log = []
        self.payload = mothership_home() / "payload"

    def say(self, msg):
        print(msg, flush=True)

    @property
    def sbk(self):
        return self.payload / "components" / SB

    @property
    def fbk(self):
        return self.payload / "components" / FB

    def run(self, cmd, env=None, cwd=None, check=True):
        e = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        e.update(env or {})
        cmd = [str(c) for c in cmd]
        r = subprocess.run(cmd, capture_output=True, text=True, env=e, cwd=cwd)
        out = (r.stdout + r.stderr).rstrip()
        if self.a.verbose and out:
            self.say("    " + out.replace("\n", "\n    "))
        if check and r.returncode != 0:
            raise Fail(f"command failed ({r.returncode}): {' '.join(cmd)}\n{out}")
        return r.returncode, out

    def py(self, *a, **kw):
        return self.run([sys.executable, *a], **kw)

    # ---- which base
    def resolve_base(self, for_install):
        if self.a.base:
            return Path(os.path.abspath(os.path.expanduser(self.a.base)))
        j = load_json(mothership_home() / "journal.json")
        if j and j.get("base"):
            return Path(j["base"])
        i = load_json(mothership_home() / "installed.json")
        if i and i.get("base"):
            return Path(i["base"])
        if not for_install:
            raise Fail("The Mothership is not installed for this user (no installed.json); pass --base DIR")
        c = connected_base()
        if c:
            self.say(f"found an existing knowledge base: {c} (it will be adopted)")
            return c
        d = Path(os.path.expanduser(DEFAULT_BASE))
        if not self.a.yes and not self.a.dry_run and sys.stdin.isatty():
            ans = input(f"Where should your knowledge base live? [{d}] ").strip()
            if ans:
                d = Path(os.path.abspath(os.path.expanduser(ans)))
        return d

    # ---- install / update
    def install(self, update=False):
        probs = verify_lock(ROOT)
        if probs:
            raise Fail("components.lock check failed, nothing was installed:\n  " + "\n  ".join(probs)
                       + "\nGet a clean copy of The Mothership (or run tools/update-components.py) and retry.")
        base = self.resolve_base(True)
        if "\n" in str(base) or "\r" in str(base):
            raise Fail(f"the base path contains a line break: {base!r}")
        if base.exists() and not base.is_dir():
            raise Fail(f"{base} exists and is not a folder")
        mh = mothership_home()
        jpath = mh / "journal.json"
        journal = load_json(jpath)
        if journal and Path(journal.get("base", "")) != base:
            raise Fail(f"an unfinished install for another base is recorded in {jpath} ({journal.get('base')}); "
                       "run it again with that --base, or uninstall it first")
        prev = load_json(base / STATE)
        if update and not prev:
            raise Fail(f"nothing to update: {base / STATE} not found (run install first)")
        resumed = bool(journal)
        st = journal or prev or {}
        opts = {"frugal": True, "watch": True, "timer": False, "mcp": False}
        opts.update(st.get("options") or {})          # a re-run or update keeps the first install's choices
        if self.a.no_frugal:
            opts["frugal"] = False
        if self.a.watch is not None:
            opts["watch"] = self.a.watch
        if self.a.timer:
            opts["timer"] = True
        if self.a.mcp:
            opts["mcp"] = True                       # kept for re-runs and updates, like the other choices
        tdirs = list(opts.get("tool_dirs") or [])
        for v in (self.a.tool_dir or []) + ["claude-code=" + d for d in (self.a.claude_config_dir or [])]:
            name, eq, d = v.partition("=")
            if not eq or not name or not d:
                raise Fail(f"--tool-dir needs TOOL=DIR (got {v!r})")
            v = f"{name}={os.path.abspath(os.path.expanduser(d))}"
            if v not in tdirs:
                tdirs.append(v)
        if tdirs:
            opts["tool_dirs"] = tdirs                # one more config dir of a tool: kept for re-runs too
        if not is_linux():
            opts["watch"] = opts["timer"] = False
        own = dict(st.get("own") or {})
        k = kits(base)
        found = {"base": "base-folder" in k, "connect": bool((k.get("base-folder") or {}).get("connect")),
                 "frugal_project": "frugal-bridge" in k, "frugal_global": frugal_reg() is not None}
        for part, there in found.items():
            if part not in own:
                if there:
                    own[part] = "adopted"
                elif part in ("base", "connect") or opts["frugal"]:
                    own[part] = "installed"
        fresh = not prev and not resumed and not any(v == "adopted" for v in own.values())
        use_frugal = opts["frugal"] or own.get("frugal_global") == "adopted"
        if use_frugal and re.search(r"[\s\"'`$\\]", str(base)):
            kits_used = [ROOT / "components" / FB] + ([own_frugal_kit()] if own.get("frugal_global") == "adopted"
                                                       and own_frugal_kit() else [])
            old = [str(k) for k in kits_used if not frugal_reads_quoted_paths(k)]
            if old:
                raise Fail(f"the base path contains a space or quote: {base}\nSkeleton Base writes it quoted, but "
                           f"this Frugal-Bridge ({', '.join(old)}) reads the base path only up to the first space and "
                           "would keep a second user file. Pick a path without spaces (for example "
                           f"{home() / 'skeleton-base-home'}) and run again with --base, or use --no-frugal.")
        keep = self.newer_base(base)
        connect_flags = ["--watch"] if opts["watch"] else (["--timer"] if opts["timer"] else [])
        self.connect_extra = (["--mcp"] if opts.get("mcp") else []) + \
            [a for v in opts.get("tool_dirs") or [] for a in ("--tool-dir", v)]
        self.frugal_extra = [a for v in opts.get("tool_dirs") or [] for a in ("--tool-dir", v)] \
            if "--tool-dir" in (read(self.fbk / "kit" / "setup.py") or "") else []

        plan = self.plan(base, opts, own, connect_flags, keep)
        if self.a.dry_run:
            self.say("dry run: nothing is written. The install would:")
            for i, line in enumerate(plan, 1):
                self.say(f"  {i}. {line}")
            return 0

        old_components = (prev or {}).get("components") or {}
        st = {"mothership": VERSION, "base": str(base), "frugal_home": str(frugal_home()), "data": str(mh),
              "options": opts, "own": own, "kit_key": st.get("kit_key") or {"set": False},
              "systemd": st.get("systemd") or {"units": [], "enabled_by_us": []},
              "created_dirs": list(st.get("created_dirs") or []), "backups": list(st.get("backups") or []),
              "platform": "linux" if is_linux() else platform_name(),
              # what existed before: from the journal when resuming (the killed run may have made folders)
              "dirs_before": (journal or {}).get("dirs_before") or sorted(dir_snapshot(base)),
              "backups_before": (journal or {}).get("backups_before") or sorted(backup_snapshot(base)),
              # folders already in the base: never removed by uninstall or rollback, even when empty
              "base_dirs_before": st["base_dirs_before"] if "base_dirs_before" in st else
              [] if prev or not base.is_dir() else sorted(str(Path(r)) for r, _, _ in os.walk(base)),
              "originals": st["originals"] if "originals" in st else self.save_originals(),
              "claude_access": dict(st.get("claude_access") or {}),
              "base_kept": keep,
              # user-level rules files that did not exist yet: removed on uninstall when only whitespace is left
              "absent_before": st["absent_before"] if "absent_before" in st else
              sorted(str(f) for f in tool_rules_files() if not f.exists()),
              "done": list((journal or {}).get("done") or [])}
        self.st, self.base = st, base
        self.pre_archive = None
        if fresh and base.is_dir() and any(base.iterdir()):
            try:
                self.pre_archive, n = archive_base(base, self.a.backup_dir)
            except OSError as ex:
                raise Fail(f"could not back up the existing folder {base} first ({ex}); nothing was installed")
            self.say(f"- backup of the existing folder before installing: {self.pre_archive} ({n} files, mode 600)\n"
                     f"    restore: {restore_line(self.pre_archive, base)}")
        self.say(("resuming an interrupted install" if resumed else "updating" if update else "installing")
                 + f" The Mothership {VERSION} -> base {base}")
        self.save_journal()
        try:
            self.steps(base, opts, own, use_frugal, connect_flags, keep)
        except Fail as ex:
            if fresh:
                self.say(f"ERROR: {ex}\nrolling back what this install did ...")
                self.rollback()
                self.say("rolled back: nothing of this install is left (see above for any note).")
            else:
                self.say(f"ERROR: {ex}\nyour earlier install is kept as it was; fix the cause and run again "
                         f"(progress is in {jpath}).")
            return 3
        report = self.checks(base, quiet=True)
        self.finish()
        self.summary(base, report, old_components)
        return 0 if not report else 1

    def newer_base(self, base):
        """None, or what is kept: the base's Skeleton Base is newer than the vendored one (never downgraded
        unless --force)."""
        if "base-folder" not in kits(base):
            return None
        have, have_sha = base_release(base)
        vend_brain = ROOT / "components" / SB / "tools" / "brain.py"
        vend = release_in(vend_brain) or (load_json(ROOT / LOCK, {}) or {}).get("components", {}).get(SB, {}) \
            .get("version")
        if not have or have_sha == sha_bytes(vend_brain.read_bytes()) \
                or version_tuple(have) <= version_tuple(vend):
            return None
        if self.a.force:
            self.say(f"--force: Skeleton Base {have} in the base is replaced by the vendored {vend}")
            return None
        return {"release": have, "brain_sha256": have_sha, "vendored": vend}

    def plan(self, base, opts, own, flags, keep=None):
        p = [f"check {LOCK} against the vendored components", f"copy itself to {self.payload}"]
        if keep:
            p.append(f"keep Skeleton Base {keep['release']} in {base}: newer than the vendored {keep['vendored']} "
                     "(--force installs the vendored one)")
        else:
            p.append(("adopt and refresh" if own.get("base") == "adopted" else "install")
                     + f" Skeleton Base in {base} (brain.py init --frugal=no)")
        if opts["frugal"]:
            p.append(f"install Frugal-Bridge into the base (kit/setup.py install {base})")
        p.append("connect the base for this user and every AI tool found (Skeleton Base's tool table: one pointer "
                 "block per tool, the base on each tool's own allow list, Claude Code hooks"
                 + (", the base's MCP server in each tool's MCP config" if opts.get("mcp") else "")
                 + (", systemd user units (watcher + daily timer)" if flags == ["--watch"] else
                    ", a daily systemd user timer" if flags else "") + ")")
        if opts["frugal"]:
            p.append("install Frugal-Bridge for this user and every AI tool found (kit/setup.py install --global "
                     "--hosts auto: its hosts table; rules after the base block, hooks / plugins, helper tiers "
                     "model + effort), using the base as its user file")
        if is_linux() and flags:
            p.append("enable the units with systemctl --user (--yes) or print the command")
        elif not is_linux():
            p.append("no systemd on this system: the watcher is skipped (hooks still collect)")
        if is_linux():
            p.append(f"write its own user units: {OFFSITE_TIMER} (daily off-site copy; not enabled until `install.py "
                     f"offsite --timer`) and {BOOT_UNIT} (check after boot; enabled with --yes)")
        p.append("run checks (brain.py check + lint, Frugal-Bridge check, block order)")
        p.append(f"record everything in {base / STATE}")
        return p

    def save_originals(self):
        """Keep an exact copy of each existing JSON settings file (outside the base, mode 600). Uninstall puts these
        bytes back when the products' undo leaves the same JSON in a different layout."""
        out = {}
        d = mothership_home() / "originals"
        for i, f in enumerate(json_configs()):
            if f.is_file():
                d.mkdir(parents=True, exist_ok=True)
                os.chmod(d, 0o700)
                c = d / f"{i}-{f.parent.name.lstrip('.')}-{f.name}"
                c.write_bytes(f.read_bytes())
                os.chmod(c, 0o600)
                out[str(f)] = {"copy": str(c), "sha256": sha_bytes(f.read_bytes())}
        return out

    def restore_originals(self, originals):
        differs = []
        for f, info in sorted((originals or {}).items()):
            f, c = Path(f), Path(info["copy"])
            if not (f.is_file() and c.is_file()):
                continue
            orig, now = c.read_bytes(), f.read_bytes()
            if orig == now:
                continue
            try:
                same = json.loads(orig) == json.loads(now)
            except ValueError:
                same = False
            if same:
                f.write_bytes(orig)
                self.say(f"- {f}: your original layout restored (same settings)")
            else:
                differs.append(str(f))
                self.say(f"- {f}: differs from before the install (changed since?); left as it is")
        return differs

    def save_journal(self):
        write_if_changed(mothership_home() / "journal.json", dump(self.st))

    def track(self, step):
        """After each step: remember new folders and new backups, mark the step done (crash-safe)."""
        base = self.base
        now_dirs = dir_snapshot(base)
        new = sorted(set(self.st["created_dirs"]) | (now_dirs - set(self.st["dirs_before"])))
        self.st["created_dirs"] = new
        nb = backup_snapshot(base) - set(self.st["backups_before"])
        self.st["backups"] = sorted(set(self.st["backups"]) | nb)
        if step not in self.st["done"]:
            self.st["done"].append(step)
        self.save_journal()
        test_hook("kill", step)
        test_hook("fail", step)

    def steps(self, base, opts, own, use_frugal, flags, keep=None):
        # Frugal-Bridge's skill files in the base that you changed (compared with the kit that put them there,
        # before the new one is staged): its install would copy its own over them
        mine_sk = self.skill_edits(base, self.fbk if self.fbk.is_dir() else ROOT / "components" / FB)
        self.stage()
        self.track("stage")
        probs = verify_lock(self.payload)
        if probs:
            raise Fail("the staged copy does not match the lock:\n  " + "\n  ".join(probs))

        if keep:
            self.say(f"- Skeleton Base in the base: {keep['release']} is newer than the vendored {keep['vendored']}; "
                     "kept as it is (--force installs the vendored one)")
        else:
            self.say(f"- Skeleton Base: init {base}")
            self.py(self.sbk / "tools" / "brain.py", "init", base, "--frugal=no")
        self.track("base-init")

        if opts["frugal"]:
            k = kits(base).get("frugal-bridge") or {}
            if own.get("frugal_project") == "adopted" and str(k.get("version", "0")).isdigit() \
                    and int(k.get("version", "0")) > int(self.frugal_version()):
                self.say("- Frugal-Bridge in the base: a newer version is installed there; kept as it is")
            else:
                self.say("- Frugal-Bridge: install into the base")
                # its own default hosts minus "hermes": a project install for Hermes writes into the user's Hermes
                # home; the user-level install below covers Hermes properly (rules block + plugin)
                self.py(self.fbk / "kit" / "setup.py", "install", base, "--hosts", "claude-code,gemini")
                for f, data in mine_sk.items():
                    if not f.is_file() or f.read_bytes() != data:
                        f.parent.mkdir(parents=True, exist_ok=True)
                        f.write_bytes(data)
                        self.say(f"- kept your edited {f.relative_to(base)} (the kit's new version was not "
                                 "copied over it)")
        self.track("frugal-project")

        kit = self.frugal_kit_for_base(own)
        env = {"FRUGAL_BRIDGE_KIT": str(kit)} if (use_frugal and kit) else {}
        extra = getattr(self, "connect_extra", [])
        self.say("- Skeleton Base: connect for this user and every tool found " + " ".join(flags + extra))
        self.py(base / "tools" / "brain.py", "connect", "--base", base, *flags, *extra, env=env)
        self.track("connect")

        if opts["frugal"]:
            # always re-run (never "already installed"): connect only adds tools new since its last run and does not
            # refresh the hook script or the hooks of tools already there
            gk, why = self.global_kit(own)
            self.say(f"- Frugal-Bridge for this user: install --global --hosts auto with {why} (hook script, hooks, "
                     "plugin and tiers of every tool)")
            self.py(gk / "kit" / "setup.py", "install", "--global", *self.frugal_hosts_arg(gk),
                    *getattr(self, "frugal_extra", []))
        self.track("frugal-global")

        self.set_kit_key(own)
        self.track("frugal-kit-key")

        self.claude_access(base)
        self.track("claude-access")

        self.py(base / "tools" / "brain.py", "connect", "--base", base, *flags, *extra, env=env)
        rc, out = self.py(base / "tools" / "brain.py", "map", "--root", base, check=False)   # redraw (import)
        if rc:                                       # a map file of yours is left alone: a note, not a failure
            self.say("- map: " + " ".join(l for l in out.splitlines() if "left alone" in l))
        self.track("reconnect")

        self.systemd(base, opts, flags)
        self.own_units(base)
        self.track("systemd")

    def claude_access(self, base):
        """Tool folder access is Skeleton Base's job since its 1.3.5: `connect` adds the base to every tool's own
        allow list (Claude Code permissions.additionalDirectories, Codex writable_roots, ...), records it and removes
        it on disconnect. An entry The Mothership 1.0.5 or older added itself is handed over: removed here, so the
        reconnect step right after adds it again as the base's own (one entry, one owner)."""
        if (self.st.get("claude_access") or {}).get("added"):
            self.claude_access_undo(self.st)
            self.say("- Claude Code access: now kept by Skeleton Base's connect (handed over)")
        self.st["claude_access"] = {}

    def claude_access_undo(self, st):
        ca = st.get("claude_access") or {}
        if not ca.get("added"):
            return
        f = Path(ca["file"])
        t = read(f)
        try:
            data = json.loads(t) if t and t.strip() else None
        except json.JSONDecodeError:
            self.say(f"- {f} is not valid JSON; remove {ca['dir']} from permissions.additionalDirectories by hand")
            return
        if not isinstance(data, dict):
            return
        perms = data.get("permissions") or {}
        lst = perms.get("additionalDirectories")
        if isinstance(lst, list) and ca["dir"] in lst:
            lst.remove(ca["dir"])
            if not lst and ca.get("created_list"):
                perms.pop("additionalDirectories")
            if not perms and ca.get("created_permissions"):
                data.pop("permissions", None)
            write_if_changed(f, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
            self.say("- Claude Code: base removed from permissions.additionalDirectories")

    def frugal_hosts_arg(self, kit=None):
        """`--hosts auto` when the kit has its hosts table (kit/hosts.py: every tool it knows, installed ones only);
        older kits pick their tools themselves."""
        return ["--hosts", "auto"] if ((kit or self.fbk) / "kit" / "hosts.py").is_file() else []

    def frugal_version(self):
        return str(frugal_kit_version(self.fbk))

    def global_kit(self, own):
        """(kit dir, why) for Frugal-Bridge's user-level install. A kit the user has on their own (adopted: global.json
        points at it, e.g. a developer checkout) is used only when its RELEASE is newer than the vendored one; a
        checkout with the same or no RELEASE (stale) is not used: the vendored kit is installed and global.json keeps
        the user's kit path. VERSION is the rules-block marker and is not compared."""
        mine = own_frugal_kit() if own.get("frugal_global") == "adopted" else None
        ours = frugal_kit_release(self.fbk)
        if mine and mine.resolve() != self.fbk.resolve():
            theirs = frugal_kit_release(mine)
            if theirs > ours:
                return mine, f"your own kit {mine}, release {release_text(theirs)}"
            return self.fbk, (f"vendored release {release_text(ours)}: your own kit {mine} (release "
                              f"{release_text(theirs)}) is not newer, so it is not used; its global.json kit path is "
                              "kept")
        return self.fbk, f"vendored release {release_text(ours)}"

    def frugal_kit_for_base(self, own):
        return self.global_kit(own)[0]

    def set_kit_key(self, own):
        """Skeleton Base's watcher re-runs Frugal-Bridge's setup when a new tool appears; it finds the kit
        through global.json "kit". Point it at the stable payload copy (only when nothing else is set)."""
        p = frugal_home() / "global.json"
        reg = frugal_reg()
        kk = self.st["kit_key"]
        if reg is None:
            return
        if own.get("frugal_global") == "adopted" and own_frugal_kit():
            return                       # the user's own kit stays the kit, also on a later update (never switched)
        if own.get("frugal_global") == "adopted" and not kk.get("set"):
            kk.update({"set": True, "previous": reg.get("kit")})
        elif not kk.get("set"):
            kk.update({"set": True, "previous": None})
        if reg.get("kit") != str(self.fbk):
            reg["kit"] = str(self.fbk)
            write_if_changed(p, json.dumps(reg, indent=2) + "\n")

    def stage(self):
        dst = self.payload
        if dst.resolve() == ROOT:
            return
        want = {}
        for name in PAYLOAD:
            src = ROOT / name
            if src.is_dir():
                for rel, p in iter_files(src):
                    want[f"{name}/{rel}"] = p
            elif src.is_file():
                want[name] = src
        for rel, src in want.items():
            t = dst / rel
            b = src.read_bytes()
            if not t.is_file() or t.read_bytes() != b:
                t.parent.mkdir(parents=True, exist_ok=True)
                t.write_bytes(b)
                shutil.copymode(src, t)
        if dst.is_dir():
            for rel, p in list(iter_files(dst)):
                if rel not in want:
                    p.unlink()
            for r, dirs, files in sorted(os.walk(dst), reverse=True):
                if r != str(dst) and not os.listdir(r):
                    os.rmdir(r)

    def systemd(self, base, opts, flags):
        if not flags:
            if not is_linux():
                self.say("- watcher: skipped (no systemd on this system). Hooks still collect at session end; to run "
                         f"the watcher by hand: python3 {base / 'tools' / 'brain.py'} watch")
            return
        units = WATCH_UNITS if flags == ["--watch"] else TIMER_UNITS
        # enable what this base's connect wrote (an older vendored base writes no tidy timer)
        # a base with pinned units keeps them in its ops/systemd, not in ~/.config/systemd/user (1.2.25)
        units = [u for u in units if (home() / UNIT_DIR / u).is_file() or (base / PINNED_UNITS / u).is_file()] \
            or units[:1]
        sd = self.st["systemd"]
        sd["units"] = sorted(set(sd["units"]) | set(units))
        cmd = "systemctl --user daemon-reload && systemctl --user enable --now " + " ".join(units)
        if not systemctl_ok():
            self.say(f"- systemd: systemctl --user is not available here. When it is, run:\n    {cmd}")
            return
        go = self.a.yes
        if not go and sys.stdin.isatty():
            go = input(f"Start the watcher now ({' '.join(units)})? [Y/n] ").strip().lower() in ("", "y", "yes")
        if not go:
            self.say(f"- systemd: not started. To start it:\n    {cmd}")
            return
        for u in units:
            if u not in sd["enabled_by_us"]:
                rc, out = systemctl("is-enabled", u)
                if rc == 0 and out.strip() == "enabled":
                    continue      # it was on before: not ours to switch off later
                sd["enabled_by_us"].append(u)
        rc, out = systemctl("daemon-reload")
        rc2, out2 = systemctl("enable", "--now", *units)
        if rc or rc2:
            self.say(f"- systemd: could not enable ({out or out2}); run by hand:\n    {cmd}")
            return
        self.say(f"- systemd: enabled {' '.join(units)}")
        # enable --now leaves a running service as it is: after an update it would keep the old code in memory
        svcs = [u for u in units if u.endswith(".service")]
        if svcs:
            rc3, out3 = systemctl("try-restart", *svcs)
            self.say(f"- systemd: restarted {' '.join(svcs)} (new code)" if rc3 == 0 else
                     f"- systemd: could not restart ({out3}); run by hand:\n    systemctl --user restart {' '.join(svcs)}")

    def own_units(self, base):
        """Our own user units (Linux only). The off-site copy service and its daily timer are written and never
        enabled here (`install.py offsite --timer` does that, once a copy exists). The check after boot is enabled
        when --yes was given and systemctl --user works; else the command is printed."""
        if not is_linux():
            return
        sd = self.st["systemd"]
        d = own_unit_dir(base)
        for name, text in own_unit_texts(base, self.payload).items():
            write_if_changed(d / name, text)
        now = sorted(str(d / n) for n in OWN_UNITS)
        for f in sd.get("own_units") or []:            # the base's unit folder changed (pinned since): no second copy
            if f not in now and Path(f).name in OWN_UNITS and Path(f).is_file():
                Path(f).unlink()
        sd["own_units"] = now
        en = sd.setdefault("own_enabled", [])
        cmd = f"systemctl --user daemon-reload && systemctl --user enable {BOOT_UNIT}"
        if not self.a.yes or not systemctl_ok():
            if BOOT_UNIT not in en:
                self.say(f"- check after boot: unit written, not enabled. To enable it:\n    {cmd}")
            return
        systemctl("daemon-reload")
        rc, out = systemctl("enable", BOOT_UNIT)
        if rc:
            self.say(f"- check after boot: could not enable ({out}); run by hand:\n    {cmd}")
            return
        if BOOT_UNIT not in en:
            en.append(BOOT_UNIT)
        self.say(f"- check after boot: enabled {BOOT_UNIT} (doctor + failed user units, sent to the base's notify "
                 "command when one is set)")

    def own_units_undo(self, st, rollback=False):
        sd = st.get("systemd") or {}
        en = [u for u in sd.get("own_enabled") or [] if u in OWN_UNITS]
        ok = systemctl_ok() if (en or sd.get("own_units")) else False
        if en and ok:
            systemctl("disable", "--now", *en)
            self.say("- systemd: disabled " + " ".join(en))
        elif en:
            self.say("- systemd: not reachable; if they are still enabled: systemctl --user disable --now " + " ".join(en))
        gone = False
        for f in sd.get("own_units") or []:
            f = Path(f)
            if f.name in OWN_UNITS and f.is_file():
                f.unlink()
                gone = True
        if gone and ok:
            systemctl("daemon-reload")
        cfg = mothership_home() / OFFSITE_CFG
        c = offsite_cfg()
        if cfg.is_file() and not rollback:             # a failed first install leaves an earlier set-up alone
            cfg.unlink()
            self.say(f"- off-site copy: your archives in {c.get('dir')} and the passphrase file {c.get('key')} are "
                     "kept (they are yours; delete them yourself when you no longer want them)")

    # ---- off-site copy
    def offsite_places(self, base):
        """(folder, passphrase file, cipher asked, max MB, keep): the flags, else the first run's choices, else the
        defaults. Refuses a folder or a passphrase file in a place that would defeat the copy."""
        c = offsite_cfg()
        pick = lambda flag, key, default: Path(os.path.abspath(os.path.expanduser(flag or c.get(key) or default)))
        d = pick(self.a.offsite_dir, "dir", OFFSITE_DIR)
        if self.a.no_vault:                              # a no-vault copy has a key of its own, never the old one
            key = pick(self.a.passphrase_file, "novault_key", OFFSITE_KEY_NV)
        else:
            key = pick(self.a.passphrase_file, "key", OFFSITE_KEY)
        v = vault_root(base)
        if d.resolve() == home().resolve():
            raise Fail(f"the off-site folder cannot be the home folder itself ({d}); nothing was written")
        for what, root in (("the base", base), ("the vault", v)):
            if inside(d, root) or inside(root, d):
                raise Fail(f"the off-site folder {d} is inside {what} ({root}) or holds it: it must be a folder of "
                           f"its own, outside (default {OFFSITE_DIR}); nothing was written")
        for what, root in (("the base", base), ("the vault", v), ("the off-site folder", d)):
            if inside(key, root):
                raise Fail(f"the passphrase file {key} is inside {what} ({root}): it would travel with what it "
                           f"protects. Keep it outside (default {OFFSITE_KEY}) and a copy in your password manager; "
                           "nothing was written")
        mx = self.a.max_mb if self.a.max_mb is not None else int(c.get("max_mb") or OFFSITE_MAX_MB)
        keep = self.a.keep if self.a.keep is not None else int(c.get("keep") or OFFSITE_KEEP)
        if mx < 0 or keep < 1:
            raise Fail("--max-mb must be 0 or more and --keep 1 or more")
        # a first no-vault key follows the cipher the owner already uses, so restoring needs no new tool
        return d, key, self.a.cipher or c.get("novault_cipher" if self.a.no_vault else "cipher") or c.get("cipher"), \
            mx, keep

    def offsite(self):
        import time
        if self.a.restore:                             # also on a machine with nothing installed yet
            try:
                base = self.resolve_base(False)
            except Fail:
                base = Path(os.path.expanduser(DEFAULT_BASE))
            oc = offsite_cfg()
            ex = lambda x: Path(os.path.abspath(os.path.expanduser(x)))
            if self.a.passphrase_file:
                return self.offsite_restore(base, ex(self.a.passphrase_file))
            normal, nv = ex(oc.get("key") or OFFSITE_KEY), ex(oc.get("novault_key") or OFFSITE_KEY_NV)
            cands = [nv, normal] if is_novault(Path(self.a.restore).name) else [normal, nv]
            cands = [k for i, k in enumerate(cands) if k.is_file() and k not in cands[:i]] or cands[:1]
            errs = []
            for k in cands:                              # every key file gets its try, whatever made the last one fail
                try:
                    return self.offsite_restore(base, k)
                except Fail as e:
                    if str(e) not in errs:
                        errs.append(str(e))
            raise Fail("\n".join(errs))
        if self.a.key_saved:
            c = offsite_cfg()
            k = c.pop("key_unsaved", None)
            if c.get("dir"):
                write_if_changed(mothership_home() / OFFSITE_CFG, dump(c))
            self.say(f"off-site copy: passphrase file {k} noted as saved" if k else "off-site copy: no new passphrase "
                     "file waits to be saved")
            return 0
        base = self.resolve_base(False)
        if not base.is_dir():
            raise Fail(f"{base} does not exist")
        st = load_json(base / STATE) or {}
        d, key, asked, max_mb, keep = self.offsite_places(base)
        if self.a.steps:
            cipher = cipher_pick(key, asked) if key.is_file() else (asked or "openssl")
            for line in syncthing_steps(d, key, cipher):
                self.say(line)
            self.say(f"Daily copy: python3 {self.payload / 'install.py'} offsite --timer   (enables {OFFSITE_TIMER})")
            self.say(f"Restore: python3 {self.payload / 'install.py'} offsite --restore ARCHIVE --to EMPTY-FOLDER   "
                     f"(steps: {base / RESTORE_PAGE}, docs/RESTORE.md)")
            return 0
        try:
            os.stat(key)
            if key.is_file() and not os.access(key, os.R_OK):
                raise PermissionError(13, "Permission denied", str(key))
        except FileNotFoundError:
            pass
        except OSError as ex:
            raise Fail(f"the passphrase file {key} exists but cannot be read ({ex.strerror or ex}): pass another "
                       "--passphrase-file (a new one is made when the path is free); nothing was written")
        cipher = cipher_pick(key, asked)
        first = not offsite_cfg().get("dir")
        made_key = not key.is_file()
        if made_key:
            key_create(cipher, key)
            if not first:                               # e.g. the first daily copy without the vault after an update
                oc0 = offsite_cfg()                     # noted at once: a run that fails later still leaves the reminder
                oc0["key_unsaved"] = str(key)
                write_if_changed(mothership_home() / OFFSITE_CFG, dump(oc0))
                self.say(f"WARN off-site copy: a new passphrase file was made: {key}. The copies from now on need it; "
                         "copy it to your password manager or the other machine, then run `install.py offsite "
                         "--key-saved` (`check` reminds you until then).")
            self.say(f"- passphrase file created: {key} (mode 600; {'an age key' if cipher == 'age' else '48 random bytes'}"
                     "). COPY IT NOW to your password manager or to the other machine, outside the shared folder: "
                     "without it no copy can be read.")
        elif key.stat().st_mode & 0o077:
            try:
                os.chmod(key, 0o600)
            except OSError as ex:
                raise Fail(f"the passphrase file {key} is readable by others and its mode cannot be changed "
                           f"({ex.strerror or ex}); nothing was written")
            self.say(f"- passphrase file {key}: mode set to 600 (it was readable by others)")
        if not (read(key) or "").strip():
            raise Fail(f"the passphrase file {key} is empty; nothing was written")
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
        if not (d / ".stignore").exists():
            (d / ".stignore").write_text("// written by The Mothership: half-written archives are not shared\n.*.part\n",
                                         encoding="utf-8")
        items, left_out = offsite_plan(base, st, max_mb * 1000 * 1000, skip=(d,), vault=not self.a.no_vault)
        if not any(arc == "vault" or arc.startswith("backups/") for arc, _ in items):
            raise Fail(("nothing to copy: no backup folder with an entry" if self.a.no_vault else
                        f"nothing to copy: no vault at {vault_root(base)} and no backup folder with an entry")
                       + "".join(f"\n  - left out: {x}" for x in left_out))
        nv = bool(self.a.no_vault)
        out, n, errors = offsite_build(items, left_out, d, base.name, cipher, key,
                                       exclude=(vault_root(base),) if nv else (), kind=".novault" if nv else "")
        changed = [x for x in errors if x.endswith("changed while it was read")]
        errors = [x for x in errors if x not in changed]
        held = offsite_list(cipher, key, out, links=True)   # read back once more: what the new copy really holds
        if not any(a.startswith(("vault/", "backups/")) for a in held):
            out.unlink()                                 # nothing useful was readable: never pass it off as a copy
            side = out.with_name(out.name + ".sha256")
            if side.exists():
                side.unlink()
            for x in errors:
                self.say(f"  ! skipped: {x}")
            raise Fail(f"no file of the backups could be copied ({len(errors)} unreadable, listed above; or they hold "
                       "nothing but the vault); the archive was removed and older copies were kept")
        # only this base's copies of the same kind (with or without the vault) are counted and pruned: daily
        # no-vault copies never push out a copy that holds the vault, and other bases' copies are never touched
        arcs = offsite_mine(d, base.name, nv)
        vr = str(vault_root(base))
        short = [] if nv else [x for x in errors if x == vr or x.startswith((vr + "/", vr + ":"))]
        if not nv and not any(arc == "vault" for arc, _ in items):
            short.append(f"{vr}: no vault to copy")     # a copy meant to hold the vault but without it
        if short:                                       # a copy with the vault where part of the vault is missing
            self.say(f"WARN off-site copy: the vault is missing or partly unreadable in this copy ({len(short)} path(s)): older copies are kept")
        # an older copy goes only when the new one read back complete and holds every part the older one held
        # (the vault, base-state, each backup folder): a copy that lost a part never pushes out one that had it
        parts = offsite_parts(held)
        for old in ([] if changed or short else arcs[:-keep]):   # a copy with a file that changed while read, or
            # with part of the vault missing, replaces nothing
            if old == out:                              # never the copy just written, whatever the file times say
                continue
            try:
                gone = offsite_parts(offsite_list("age" if old.name.endswith(".age") else "openssl", key, old,
                                                  links=True)) - parts
            except (Fail, OSError):
                self.say(f"WARN off-site copy: {old.name} cannot be read with {key}: kept")
                continue
            if gone:
                self.say(f"WARN off-site copy: {old.name} kept: the new copy lacks {', '.join(sorted(gone))}")
                continue
            old.unlink()
            side = old.with_name(old.name + ".sha256")
            if side.exists():
                side.unlink()
        oc = offsite_cfg()
        kk = {"novault_key": str(key), **({"key": oc["key"]} if oc.get("key") else {})} if nv else \
            {"key": str(key), **({"novault_key": oc["novault_key"]} if oc.get("novault_key") else {})}
        cc = {"novault_cipher": cipher, **({"cipher": oc["cipher"]} if oc.get("cipher") else {})} if nv else \
            {"cipher": cipher, **({"novault_cipher": oc["novault_cipher"]} if oc.get("novault_cipher") else {})}
        unsaved = str(key) if made_key and not first else oc.get("key_unsaved")
        cfg = {"dir": str(d), **kk, **cc, "max_mb": max_mb, "keep": keep, "base": str(base),
               **({"key_unsaved": unsaved} if unsaved else {}),
               "last": {"archive": out.name, "time": int(time.time()), "files": n, "bytes": out.stat().st_size,
                        "left_out": left_out, "unreadable": errors[:50], "skipped": len(errors),
                        "no_vault": bool(self.a.no_vault)}}
        write_if_changed(mothership_home() / OFFSITE_CFG, dump(cfg))
        self.say(f"off-site copy: {out} ({n} files, {out.stat().st_size / 1e6:.1f} MB, {cipher}, mode 600; read back "
                 f"with the passphrase file: complete). Kept in the folder: {len([a for a in arcs if a.exists()])} of at most {keep} (this kind).")
        for arc, src in items:
            self.say(f"  + {arc}  <-  {src}")
        for x in left_out:
            self.say(f"  - left out: {x}")
        if errors:
            self.say(f"WARN off-site copy: {len(errors)} file(s) could not be read and were skipped (the rest of the copy "
                     "is complete and was read back):")
            for x in errors:                            # all of them: the journal is where they are read
                self.say(f"  ! skipped: {x}")
        for x in changed[:20]:
            self.say(f"  ! kept, but changed while it was read: {x[:-len(': changed while it was read')]}")
        self.restore_page(base, d, key, cipher)
        if first:
            for line in syncthing_steps(d, key, cipher):
                self.say(line)
            self.say(f"Restore: python3 {self.payload / 'install.py'} offsite --restore {out.name} --to EMPTY-FOLDER   "
                     f"(steps: {base / RESTORE_PAGE})")
            if not self.a.timer:
                self.say(f"Daily copy: python3 {self.payload / 'install.py'} offsite --timer   (enables {OFFSITE_TIMER})")
        rc = 0                                          # an archive that was written and read back is a success
        if self.a.timer:
            rc = self.offsite_timer(base, st) or rc
        return rc

    def offsite_timer(self, base, st):
        """Enable the daily timer (only after a copy was made: the caller just made one)."""
        if not is_linux():
            self.say("- daily copy: no systemd on this system; run `install.py offsite` from your own scheduler")
            return 0
        d = own_unit_dir(base)
        texts = own_unit_texts(base, self.payload if (self.payload / "install.py").is_file() else ROOT)
        for name in (OFFSITE_SERVICE, OFFSITE_TIMER):
            write_if_changed(d / name, texts[name])
        cmd = f"systemctl --user daemon-reload && systemctl --user enable --now {OFFSITE_TIMER}"
        if st:
            sd = st.setdefault("systemd", {"units": [], "enabled_by_us": []})
            sd["own_units"] = sorted({f for f in sd.get("own_units") or [] if Path(f).name not in (OFFSITE_SERVICE, OFFSITE_TIMER)}
                                     | {str(d / n) for n in (OFFSITE_SERVICE, OFFSITE_TIMER)})
        if not systemctl_ok():
            if st:
                write_if_changed(base / STATE, dump(st))
            self.say(f"- daily copy: systemctl --user is not available here. When it is, run:\n    {cmd}")
            return 0
        systemctl("daemon-reload")
        rc, out = systemctl("enable", "--now", OFFSITE_TIMER)
        if rc:
            self.say(f"- daily copy: could not enable ({out}); run by hand:\n    {cmd}")
            return 1
        if st:
            en = st["systemd"].setdefault("own_enabled", [])
            if OFFSITE_TIMER not in en:
                en.append(OFFSITE_TIMER)
            write_if_changed(base / STATE, dump(st))
        self.say(f"- daily copy: enabled {OFFSITE_TIMER}")
        return 0

    def restore_page(self, base, d, key, cipher):
        """The restore steps as a page of the base, written once (then it is yours); the index gets its line."""
        f = base / RESTORE_PAGE
        if f.exists() or not (base / "wiki").is_dir():
            return
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(restore_page_text(base, d, key, cipher, self.payload), encoding="utf-8")
        brain = base / "tools" / "brain.py"
        if brain.is_file():
            self.py(brain, "index", cwd=base, check=False)
        self.say(f"- restore steps written to {f} (yours from now on: never overwritten)")

    def offsite_restore(self, base, key):
        arc = Path(os.path.abspath(os.path.expanduser(self.a.restore)))
        if not arc.is_file():
            raise Fail(f"{arc}: no such archive")
        if not self.a.to:
            raise Fail("--restore needs --to DIR (an empty or new folder; never the live vault)")
        dest = Path(os.path.abspath(os.path.expanduser(self.a.to)))
        if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
            raise Fail(f"{dest} exists and is not empty: --to must be an empty or new folder (nothing was written)")
        for what, root in (("the base", base), ("the vault", vault_root(base))):
            if root.exists() and inside(dest, root):
                raise Fail(f"{dest} is inside {what} ({root}): unpack somewhere else and move what you need")
        if not key.is_file():
            raise Fail(f"the passphrase file {key} does not exist: pass --passphrase-file FILE (your copy of it)")
        cipher = "age" if arc.name.endswith(".age") else "openssl"
        cipher_pick(key, cipher)
        side = arc.with_name(arc.name + ".sha256")
        if side.is_file():
            h = hashlib.sha256()
            with open(arc, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            want = ((read(side) or "").split() or [""])[0]
            if want and h.hexdigest() != want:
                raise Fail(f"{arc} does not match {side.name}: the file is damaged; take another archive")
        made = not dest.exists()
        try:
            n = offsite_extract(cipher, key, arc, dest)
        except Fail:
            if made and dest.is_dir():
                shutil.rmtree(dest)
            elif dest.is_dir():                         # it was empty: leave it empty (another key may try next)
                for x in list(dest.iterdir()):
                    shutil.rmtree(x) if x.is_dir() and not x.is_symlink() else x.unlink()
            raise
        self.say(f"restored {n} files from {arc.name} into {dest} (mode 700)")
        self.say(f"  {dest / 'MANIFEST.txt'}: what the archive holds")
        if (dest / "vault").is_dir():
            v = vault_root(base)
            self.say(f"  the vault: {dest / 'vault'}  ->  put it back with: mv {shq(dest / 'vault')} {shq(v)} && chmod 700 "
                     f"{shq(v)}   (only when no vault is there)")
        self.say(f"  next steps: {base / RESTORE_PAGE} or docs/RESTORE.md")
        return 0

    # ---- check after boot
    def boot_check(self):
        import socket
        import time
        base = self.resolve_base(False)
        net = wait_network(self.a.wait)
        if self.a.settle > 0:
            time.sleep(self.a.settle)                  # give the other units time to start, or to fail
        lines, probs = [], 0
        if not net:
            lines.append(f"network: no default route after {self.a.wait} s")
            probs += 1
        brain = base / "tools" / "brain.py"
        if brain.is_file():
            rc, out = self.py(brain, "doctor", "--base", base, cwd=base, check=False)
            rows = [l.strip() for l in out.splitlines() if l.startswith(("ERROR", "WARN"))]
            summ = [l for l in out.splitlines() if l.startswith("doctor:")]
            lines.append(summ[-1] if summ else f"doctor: exit {rc}")
            lines += rows[:8] + ([f"... and {len(rows) - 8} more (python3 tools/brain.py doctor)"] if len(rows) > 8 else [])
            probs += len(rows) or (1 if rc else 0)
        else:
            lines.append(f"doctor: {brain} is missing")
            probs += 1
        if systemctl_ok():
            rc, out = systemctl("--failed", "--no-legend", "--plain")
            failed = [l.split()[0] for l in out.splitlines() if l.split() and "." in l.split()[0]]
            lines.append("failed user units: " + (", ".join(failed) if failed else "none"))
            probs += len(failed)
        else:
            lines.append("failed user units: systemctl --user is not reachable")
        ow = offsite_warning()
        if ow:
            lines.append("off-site copy: " + ow)
            probs += 1
        title = f"After boot ({socket.gethostname()}): " + ("OK" if not probs else f"{probs} problem(s)")
        self.say(title)
        for l in lines:
            self.say("  " + l)
        if self.a.no_notify:
            return 0
        r = notify(base, title, "\n".join(lines))
        if r is None:
            self.say(f"notify: none set ({base / '.brain' / 'notify.json'} with {{\"command\": [...]}} sends this result)")
            return 0
        self.say(f"notify: {'sent' if r[0] else 'FAILED'} ({r[1]})")
        return 0 if r[0] else 1

    def finish(self):
        st = dict(self.st)
        for k in ("done", "dirs_before", "backups_before"):
            st.pop(k, None)
        st["components"] = lock_summary(self.payload)
        write_if_changed(self.base / STATE, dump(st))
        write_if_changed(mothership_home() / "installed.json", dump({"base": str(self.base)}))
        j = mothership_home() / "journal.json"
        if j.exists():
            j.unlink()
        # 1.2.37: the products page is built from this record, so build it after the record is written (the watch
        # may have built it during the steps from the previous record, and kept it until its next daily run)
        # (only the page: `brain.py products` also rebuilds wiki/index.md, which the watch does on its next pass, and an
        # index changed by the installer would be kept by the uninstall as if it were yours)
        brain = self.base / "tools" / "brain.py"
        if brain.is_file():
            rc, out = self.py("-c", PRODUCTS_PAGE_PY, brain, self.base, check=False)
            if rc:
                self.say("- products page: not rebuilt (" + (out.strip().splitlines() or ["?"])[-1] + "); "
                         "run `python3 tools/brain.py products` in the base")
            else:                                       # the map shows the page too (a re-run draws the same map)
                self.py(brain, "map", "--root", self.base, check=False)

    def summary(self, base, report, old):
        new = lock_summary(self.payload)
        self.say("")
        for n, e in new.items():
            o = (old.get(n) or {}).get("commit")
            ch = f" (was {o[:12]})" if o and o != e["commit"] else ""
            self.say(f"{n} {e.get('release') or e.get('version')} @ {str(e.get('commit'))[:12]}{ch}")
        keep = self.st.get("base_kept")
        if keep:
            self.say(f"note: the base keeps its newer Skeleton Base {keep['release']} (brain.py sha256 "
                     f"{str(keep['brain_sha256'])[:12]}); the vendored {keep['vendored']} was not installed over it "
                     "(--force does)")
        for line in self.tool_lines(base):
            self.say(line)
        self.say("checks: " + ("all OK" if not report else f"{len(report)} problem(s)"))
        for r in report:
            self.say("  FAIL " + r)
        self.show_warnings()
        self.say(f"\nYour knowledge base: {base}\n  open {base / 'hot.md'} (what matters now)\n"
                 f"  open {base / 'maps' / 'brain.html'} in a browser (mind map, offline)\n"
                 "  then ask any AI tool: \"interview me and fill wiki/me/, one question at a time\"\n"
                 f"  check: python3 {self.payload / 'install.py'} check   uninstall: python3 "
                 f"{self.payload / 'install.py'} uninstall")

    def tool_lines(self, base):
        """Which AI tools each product set up (from their own records)."""
        out = []
        conn = (kits(base).get("base-folder") or {}).get("connect") or {}
        if conn.get("blocks"):
            out.append("Skeleton Base connected: " + ", ".join(f"~/{r}" for r in sorted(conn["blocks"]))
                       + (" (+ MCP server)" if conn.get("mcp") or getattr(self, "connect_extra", None) else ""))
        reg = frugal_reg()
        if reg is not None:
            tools = sorted((reg.get("tools") or {}))
            if tools:
                out.append("Frugal-Bridge for: " + ", ".join(tools))
            nu = reg.get("needs_user") or {}
            if nu:
                out.append("Frugal-Bridge needs you for: " + ", ".join(sorted(nu)) + " (see its install output)")
        return out

    # ---- rollback / uninstall
    def rollback(self):
        st = dict(self.st)
        st["own"] = {k: v for k, v in st["own"].items() if v == "installed"}
        self.undo(st, keep_backups=False, rollback=True, archive=getattr(self, "pre_archive", None))

    def uninstall(self):
        base = self.resolve_base(False)
        st = load_json(mothership_home() / "journal.json")
        if not st or Path(st.get("base", "")) != base:
            st = load_json(base / STATE)
        if not st:
            raise Fail(f"no install record in {base / STATE}; nothing to remove")
        self.base = base
        name = base.name
        if self.a.purge:
            if st["own"].get("base") != "installed":
                raise Fail(f"{base} existed before The Mothership; --purge refuses to delete it. Remove it yourself.")
            if self.a.no_backup:
                raise Fail("--purge always writes a full backup first; it cannot be used with --no-backup")
            ok = self.a.yes_purge == name or bool(self.a.confirm_purge) and (
                Path(os.path.abspath(os.path.expanduser(self.a.confirm_purge))) == base or self.a.confirm_purge == name)
            if not ok and sys.stdin.isatty():
                ok = input(f"--purge deletes {base} with ALL your files (a full backup is written first).\n"
                           f"Type the folder name ({name}) to confirm: ").strip() == name
            if not ok:
                raise Fail(f"--purge needs confirmation: type the folder name ({name}) when asked, or pass "
                           f"--yes-purge-{name}. Nothing was changed.")
        sd = st.get("systemd") or {}
        if sd.get("enabled_by_us") and systemctl_ok():
            systemctl("stop", *sd["enabled_by_us"])      # the watcher must not write while the backup is taken
        archive = None
        if not base.is_dir():
            self.say(f"- backup: {base} does not exist; nothing to back up")
        elif self.a.no_backup:
            self.say("- backup: skipped (--no-backup)")
        else:
            try:
                archive, n = archive_base(base, self.a.backup_dir)
            except OSError as ex:
                raise Fail(f"backup failed, nothing was uninstalled: {ex}")
            self.say(f"- backup: {archive} ({n} files, mode 600, includes .git and dotfiles)\n"
                     f"    restore: {restore_line(archive, base)}")
        errors = self.undo(st, keep_backups=self.a.keep_backups, rollback=False, archive=archive)
        if self.a.purge and base.exists():
            shutil.rmtree(base)
            self.say(f"- purged {base}")
        elif base.is_dir():
            for line in kept_report(base):
                self.say(line)
            self.say(f"{base} is a plain folder of Markdown files: open it with any AI tool or editor as it is.\n"
                     f"To install again: python3 <the-mothership>/install.py --base {shq(base)}  (or "
                     f"python3 <skeleton-base>/tools/brain.py init {shq(base)}): your files are adopted, never "
                     "overwritten")
        elif not self.a.purge:
            self.say(f"- {base}: nothing of yours was left in it, so its empty folders were removed"
                     + (" (the full backup above has everything)" if archive else ""))
        if archive:
            self.say(f"Full backup from before the uninstall: {archive}\n  restore: {restore_line(archive, base)}")
        self.say("uninstalled" + (f" with {len(errors)} note(s)" if errors else ""))
        return 1 if errors else 0

    def undo(self, st, keep_backups, rollback, archive=None):
        base = Path(st["base"])
        own = st.get("own") or {}
        errors = []
        payload = Path(st.get("data") or mothership_home()) / "payload"
        sbk = payload / "components" / SB if (payload / "components" / SB).is_dir() else ROOT / "components" / SB
        fbk = payload / "components" / FB if (payload / "components" / FB).is_dir() else ROOT / "components" / FB
        bsnap = backup_snapshot(base)
        before = file_index(base)                       # what was in the base before the products' undo
        k0 = kits(base)
        known = kit_hashes(sbk, fbk) | {h for h in ((k0.get("base-folder") or {}).get("created") or {}).values()
                                        if isinstance(h, str) and len(h) == 64} \
            | {h for h in ((k0.get("frugal-bridge") or {}).get("template_hashes") or {}).values() if isinstance(h, str)}

        def step(label, fn):
            try:
                fn()
                self.say(f"- {label}")
            except (Fail, OSError, json.JSONDecodeError) as ex:
                errors.append(f"{label}: {ex}")
                self.say(f"- {label}: NOTE {ex}")

        sd = st.get("systemd") or {}
        if sd.get("enabled_by_us"):
            if systemctl_ok():
                step("systemd: disabled " + " ".join(sd["enabled_by_us"]),
                     lambda: systemctl("disable", "--now", *sd["enabled_by_us"]))
            else:
                self.say("- systemd: not reachable; if the units still run: systemctl --user disable --now "
                         + " ".join(sd["enabled_by_us"]))

        step("its own units and off-site settings", lambda: self.own_units_undo(st, rollback))
        step("Claude Code access", lambda: self.claude_access_undo(st))
        brain = base / "tools" / "brain.py"
        brain = brain if brain.is_file() else sbk / "tools" / "brain.py"
        env = {"FRUGAL_BRIDGE_KIT": str(own_frugal_kit() if own.get("frugal_global") == "adopted" and own_frugal_kit()
                                        and own_frugal_kit() != fbk else fbk)}

        if own.get("frugal_global") == "installed" and frugal_reg() is not None:
            step("Frugal-Bridge: uninstall --global", lambda: self.py(fbk / "kit" / "setup.py", "uninstall", "--global"))
        if own.get("connect") == "installed" and (kits(base).get("base-folder") or {}).get("connect"):
            step("Skeleton Base: disconnect", lambda: self.py(brain, "disconnect", "--base", base, env=env))
        if (st.get("kit_key") or {}).get("set") and own.get("frugal_global") != "installed":
            reg = frugal_reg()
            if reg is not None and reg.get("kit") == str(fbk):
                prevk = st["kit_key"].get("previous")
                if prevk is None:
                    reg.pop("kit", None)
                else:
                    reg["kit"] = prevk
                write_if_changed(frugal_home() / "global.json", json.dumps(reg, indent=2) + "\n")
                self.say("- Frugal-Bridge: kit path in global.json restored")
        if own.get("frugal_project") == "installed" and "frugal-bridge" in kits(base):
            mine = self.skill_edits(base, fbk)            # Frugal-Bridge removes its skill folders whole
            step("Frugal-Bridge: uninstall from the base",
                 lambda: self.py(fbk / "kit" / "setup.py", "uninstall", base))
            for f, data in mine.items():
                if not f.exists():
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_bytes(data)
                    self.say(f"- kept {f} (you changed this Frugal-Bridge skill file)")
        if own.get("base") == "installed" and "base-folder" in kits(base):
            # the full backup was just written (or you said --no-backup): no second one
            step("Skeleton Base: uninstall", lambda: self.py(sbk / "tools" / "brain.py", "uninstall", base,
                                                             "--no-backup"))

        for f in (base / STATE,):
            if f.exists():
                f.unlink()
        differs = self.restore_originals(st.get("originals"))
        for f in st.get("absent_before") or []:
            t = read(f)
            if t is not None and not t.strip():
                os.remove(f)
                self.say(f"- removed {f} (empty; it did not exist before)")
        mh0 = Path(st.get("data") or mothership_home())
        if (mh0 / "originals").is_dir():
            if differs:
                self.say(f"- kept {mh0 / 'originals'}: your settings files from before the install (some changed "
                         "since, so they were not put back)")
            else:
                shutil.rmtree(mh0 / "originals")
        dropped = set()
        if not keep_backups:
            made = set(st.get("backups") or []) | (backup_snapshot(base) - bsnap)
            roots = [str(r) for r in backup_roots(base)]
            made = sorted(b for b in made if any(b.startswith(r + os.sep) for r in roots) and os.path.exists(b))
            if made:
                try:
                    arc = archive_paths(made, f"{base.name}-product-backups", self.a.backup_dir)
                except (OSError, Fail) as ex:
                    self.say(f"- kept {len(made)} backup folder(s) the products made in place (could not archive "
                             f"them: {ex})")
                else:
                    for b in made:
                        dropped |= {str(f) for f in ([Path(b)] if os.path.isfile(b) else Path(b).rglob("*"))}
                        shutil.rmtree(b) if os.path.isdir(b) else os.remove(b)
                    self.say(f"- moved {len(made)} backup folder(s) the products made during these runs into {arc} "
                             "(mode 600; --keep-backups leaves them in place)")
        if not keep_backups:             # the backups left: Frugal's marker may be the last thing in its folder
            n_ = drop_frugal_mark(Path(st.get("frugal_home") or frugal_home()), st.get("created_dirs") or [])
            if n_:
                self.say(n_)
        mh = Path(st.get("data") or mothership_home())
        if payload.is_dir():
            shutil.rmtree(payload)       # also when running from it: Python already read this file
        for f in ("journal.json", "installed.json"):
            if (mh / f).exists() and (f != "installed.json" or Path((load_json(mh / f) or {}).get("base", ""))
                                      == base):
                (mh / f).unlink()
        keep_dirs = set(st.get("base_dirs_before") or [])
        if own.get("base") == "installed" and base.is_dir():
            for r, _, _ in sorted(os.walk(base), key=lambda t: -len(Path(t[0]).parts)):
                if ".git" in Path(r).relative_to(base).parts:
                    continue             # a git repository is never touched, not even its empty folders
                if Path(r) != base and str(Path(r)) not in keep_dirs:
                    try:
                        os.rmdir(r)      # only empty folders that were not there before the install
                    except OSError:
                        pass
        self.prune([d for d in (st.get("created_dirs") or []) if d not in keep_dirs])
        self.safety_net(base, before, known, dropped, archive)
        if rollback and base.is_dir():
            left = [p for p in base.rglob("*") if p.is_file()]
            if left:
                self.say(f"- kept {base}: {len(left)} file(s) in it (yours from before, or written by you since)")
        return errors

    def skill_edits(self, base, fbk):
        """Files under the base's .claude/skills/<Frugal-Bridge skill>/ that differ from the kit's: yours."""
        out = {}
        kit = fbk / "kit" / "skills"
        if not kit.is_dir():
            return out
        for sk in sorted(os.listdir(kit)):
            d = base / ".claude" / "skills" / sk
            if not d.is_dir():
                continue
            for f in d.rglob("*"):
                if f.is_file() and not f.is_symlink():
                    k = kit / sk / f.relative_to(d)
                    if not k.is_file() or k.read_bytes() != f.read_bytes():
                        out[f] = f.read_bytes()
        return out

    def safety_net(self, base, before, known, dropped, archive):
        """After the products' undo: a file that was in the base, is gone now and is not one of the products'
        own files is put back from the backup archive (a product must never take your data with it)."""
        now = file_index(base)
        skills = os.path.realpath(base / "skills")

        def skill_link(rel, h):
            # Skeleton Base 1.8.15+ connect links the base's skills into tool skill folders (some live in the base,
            # e.g. engines/agents-skills); disconnect removes only its own links, so such a link is the product's
            t = os.path.realpath(os.path.join(os.path.dirname(base / rel), h[5:])) if h.startswith("link:") else ""
            return t == skills or t.startswith(skills + os.sep)
        lost = [rel for rel, h in sorted(before.items())
                if rel not in now and rel not in OWNED and not rel.startswith(OWNED_PREFIXES) and h not in known
                and str(base / rel) not in dropped and not skill_link(rel, h)]
        if not lost:
            return
        if not archive:
            for rel in lost:
                self.say(f"- WARNING: {base / rel} was removed by a product's uninstall and there is no backup "
                         "archive to put it back from")
            return
        import tarfile
        with tarfile.open(archive, "r:gz") as tar:
            for rel in lost:
                try:
                    m = tar.getmember(f"{base.name}/{rel}")
                except KeyError:
                    continue
                dst = base / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                if m.issym():
                    os.symlink(m.linkname, dst)
                else:
                    dst.write_bytes(tar.extractfile(m).read())
                    os.chmod(dst, m.mode & 0o777)
                self.say(f"- put back {dst} from the backup (a product removed it; it is yours)")

    def prune(self, created):
        for d in sorted(created, key=lambda x: -len(Path(x).parts)):
            try:
                os.rmdir(d)           # only folders this install made, only when empty
            except OSError:
                pass

    # ---- check / status
    def checks(self, base, quiet=False):
        probs = []
        st = load_json(base / STATE) or getattr(self, "st", None) or {}
        for p in verify_lock(ROOT):
            probs.append(f"lock ({ROOT}): {p}")
        if self.payload.is_dir() and self.payload.resolve() != ROOT:
            for p in verify_lock(self.payload):
                probs.append(f"lock ({self.payload}): {p}")
        elif not self.payload.is_dir():
            probs.append(f"payload copy missing: {self.payload} (run install again)")
        if "base-folder" not in kits(base):
            return probs + [f"no Skeleton Base in {base}"]
        brain = base / "tools" / "brain.py"
        if not brain.is_file():
            return probs + [f"{brain} is missing (run install again)"]
        rc, out = self.py(brain, "check", cwd=base, check=False)
        if rc:
            probs.append("brain.py check: " + " | ".join(l for l in out.splitlines() if l and not l.startswith("OK")))
        rc, out = self.py(brain, "lint", cwd=base, check=False)
        self.warnings = []
        if rc:       # lint is about the pages you write: reported, never an install problem
            lines = lint_lines(out)
            summ = [l for l in out.splitlines() if l.startswith("lint (")]
            self.warnings = [f"lint: {l}" for l in lines] or [f"lint: {(summ or [out.strip() or 'failed'])[-1]}"]
        own = st.get("own") or {}
        frugal = (st.get("options") or {}).get("frugal", True)
        if frugal and "frugal-bridge" in kits(base):
            rc, out = self.py(self.fbk / "kit" / "setup.py", "check", base, check=False)
            if rc:
                probs.append("Frugal-Bridge check (base): " + " | ".join(out.splitlines()[1:4]))
        reg = frugal_reg()
        if frugal and reg is not None:
            rc, out = self.py(self.global_kit(own)[0] / "kit" / "setup.py", "check", "--global", check=False)
            if rc:
                probs.append("Frugal-Bridge check --global: " + " | ".join(out.splitlines()[1:4]))
            if not reg.get("base") or Path(reg["base"]).resolve() != base.resolve():
                probs.append(f"Frugal-Bridge does not use the base as its user file (global.json base = "
                             f"{reg.get('base')}): run install again")
        elif frugal and own.get("frugal_global"):
            probs.append("Frugal-Bridge for this user is missing (global.json not found): run install again")
        conn = (kits(base).get("base-folder") or {}).get("connect") or {}
        if own.get("connect") and not conn:
            probs.append("the base is not connected for this user: run install again")
        h = Path(conn.get("home") or home())
        frugal_files = {Path(i["file"]) for i in ((reg or {}).get("tools") or {}).values() if i.get("file")}   # absent tools have no file
        for rel in sorted((conn.get("blocks") or {})):
            f = h / rel
            t = read(f)
            if t is None:
                probs.append(f"{f}: missing (pointer block gone): run install again")
                continue
            n = t.count(BASE_START)
            if n != 1:
                probs.append(f"{f}: {n} base pointer blocks (want 1): run install again")
                continue
            m = FRUGAL_START_RE.search(t)
            if f in frugal_files:
                if not m:
                    probs.append(f"{f}: Frugal-Bridge block missing")
                elif m.start() < t.index(BASE_START):
                    probs.append(f"{f}: Frugal-Bridge block comes before the base block (want base first)")
                elif len(FRUGAL_START_RE.findall(t)) != 1:
                    probs.append(f"{f}: more than one Frugal-Bridge block")
        conn = (kits(base).get("base-folder") or {}).get("connect") or {}
        cs = Path(conn.get("home") or home()) / ".claude" / "settings.json"
        if ".claude/CLAUDE.md" in (conn.get("blocks") or {}) and cs.is_file():
            lst = ((load_json(cs, {}) or {}).get("permissions") or {}).get("additionalDirectories") or []
            if not any(isinstance(x, str) and Path(x).expanduser().resolve() == Path(base).resolve() for x in lst):
                probs.append(f"{cs}: the base is not in permissions.additionalDirectories (Claude Code "
                             "cannot read it from other folders): run install again")
        for r in sorted(conn.get("access") or {}):        # the other tools' allow lists (Codex, Gemini, ...)
            f = Path(conn.get("home") or home()) / r
            if f.is_file() and str(base) not in (read(f) or ""):
                probs.append(f"{f}: the base is not in this tool's allowed folders: run install again")
        sd = st.get("systemd") or {}
        if sd.get("enabled_by_us") and systemctl_ok():
            for u in sd["enabled_by_us"]:
                rc, out = systemctl("is-active", u)
                if out.strip() != "active":
                    probs.append(f"{u} is not running ({out.strip() or rc}): systemctl --user enable --now {u}")
        own_sd = (getattr(self, "st", None) or st).get("systemd") or {}     # this run's record, when it is an install
        for f in own_sd.get("own_units") or []:
            if not Path(f).is_file():
                probs.append(f"{f} is missing (its own unit): run install again")
        if not quiet:
            for p in probs:
                self.say("FAIL " + p)
        return probs

    def show_warnings(self, limit=20):
        w = getattr(self, "warnings", None) or []
        if not w:
            return
        self.say(f"warnings: {len(w)} lint issue(s) in your own pages (not an install problem; the install is "
                 "fine). Fix them when you like, then run: python3 tools/brain.py lint (in the base)")
        for x in w[:limit]:
            self.say("  WARN " + x)
        if len(w) > limit:
            self.say(f"  ... and {len(w) - limit} more")

    def report(self):
        """Frugal-Bridge's token-usage report (hooks, plugins and proxy logs of every tool) for the last DAYS."""
        kit = self.fbk if (self.fbk / "kit" / "setup.py").is_file() else ROOT / "components" / FB
        setup = kit / "kit" / "setup.py"
        if "report" not in (read(setup) or ""):
            raise Fail(f"this Frugal-Bridge ({setup}) has no usage report")
        cmd = [sys.executable, str(setup), "report"] + ([str(self.a.days)] if self.a.days else [])
        return subprocess.run(cmd, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1")).returncode

    def check(self):
        base = self.resolve_base(False)
        if not (base / STATE).exists():
            self.say(f"FAIL no install record in {base / STATE}")
            return 1
        probs = self.checks(base)
        self.show_warnings()
        w = len(getattr(self, "warnings", None) or [])
        ow = offsite_warning()
        if ow:                                         # a warning, never an install problem: check still exits 0
            self.say("WARN off-site copy: " + ow)
            w += 1
        self.say(f"check: {'OK' if not probs else str(len(probs)) + ' problem(s)'}"
                 + (f", {w} warning(s)" if w else "") + f" ({base})")
        return 1 if probs else 0

    def status(self):
        base = self.resolve_base(False)
        st = load_json(base / STATE)
        if not st:
            self.say(f"not installed in {base}")
            return 1
        self.say(f"The Mothership {st.get('mothership')}")
        self.say(f"base: {base}")
        for n, e in sorted((st.get("components") or {}).items()):
            self.say(f"component {n}: {e.get('version')} @ {e.get('commit')}")
        for part in ("base", "frugal_project", "connect", "frugal_global"):
            if part in st.get("own", {}):
                self.say(f"{part}: {st['own'][part]}")
        o = st.get("options") or {}
        self.say("options: " + ", ".join(f"{k}={'yes' if v else 'no'}" for k, v in sorted(o.items())))
        conn = (kits(base).get("base-folder") or {}).get("connect") or {}
        for rel in sorted(conn.get("blocks") or {}):
            self.say(f"connected: ~/{rel}")
        sd = st.get("systemd") or {}
        for u in sd.get("units") or []:
            state = "enabled by The Mothership" if u in (sd.get("enabled_by_us") or []) else "written, not enabled by it"
            self.say(f"unit {u}: {state}")
        for line in self.tool_lines(base):
            self.say(line)
        self.say(f"user file: {base / 'wiki' / 'me'}/ (one for every tool)")
        c = offsite_cfg()
        if c.get("dir"):
            arcs = offsite_archives(c["dir"])
            nvn = bool(arcs) and is_novault(arcs[-1].name)
            self.say(f"off-site copy: {c['dir']} ({len(arcs)} archive(s), "
                     f"{c.get('novault_cipher' if nvn else 'cipher') or c.get('cipher')}"
                     + (f", newest {arcs[-1].name}" if arcs else "") + "); passphrase file "
                     + str(c.get("novault_key" if nvn else "key") or c.get("key")) + "; daily timer "
                     + ("enabled" if OFFSITE_TIMER in (sd.get("own_enabled") or []) else "not enabled")
                     + (f"; last copy skipped {c['last']['skipped']} unreadable file(s)"
                        if isinstance(c.get("last"), dict) and c["last"].get("skipped") and
                        (Path(c["dir"]) / str(c["last"].get("archive") or "\0")).is_file() else ""))
        else:
            self.say("off-site copy: not set up (python3 install.py offsite)")
        return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="install.py", description="The Mothership: Skeleton Base + Frugal-Bridge, "
                                "one install.")
    p.add_argument("command", nargs="?", default="install",
                   choices=("install", "check", "status", "update", "uninstall", "report", "offsite", "boot-check"))
    p.add_argument("days", nargs="?", type=int, help="report: how many days back (default: Frugal-Bridge's)")
    p.add_argument("--base", help=f"the knowledge base folder (default {DEFAULT_BASE}, or the one already connected)")
    p.add_argument("--yes", "-y", action="store_true", help="no questions; run systemctl --user when available")
    p.add_argument("--no-frugal", action="store_true", help="only Skeleton Base")
    p.add_argument("--watch", dest="watch", action="store_true", default=None, help="watcher service (default on Linux)")
    p.add_argument("--no-watch", dest="watch", action="store_false")
    p.add_argument("--timer", action="store_true", help="daily collect timer (also comes with --watch); offsite: "
                   "enable its daily timer after this copy")
    p.add_argument("--tool-dir", action="append", metavar="TOOL=DIR",
                   help="one more config dir of a tool (e.g. claude-code=~/worker-claude), wired like its default "
                        "one by both products; repeatable, kept for re-runs")
    p.add_argument("--claude-config-dir", action="append", metavar="DIR", help="same as --tool-dir claude-code=DIR")
    p.add_argument("--mcp", action="store_true", help="also register the base's MCP server (brain.py mcp) in each "
                   "tool's MCP config (Skeleton Base connect --mcp; kept for later runs)")
    p.add_argument("--dry-run", action="store_true", help="print the plan, write nothing")
    p.add_argument("--force", action="store_true", help="install the vendored Skeleton Base even over a newer one")
    p.add_argument("--keep-backups", action="store_true",
                   help="uninstall: keep every backup folder the products made (by default only the ones whose "
                        "files are all back in place byte for byte are removed)")
    p.add_argument("--no-backup", action="store_true",
                   help="uninstall: do not write the full backup archive of the base first (not with --purge)")
    p.add_argument("--backup-dir", metavar="DIR", help=f"where the backup archive goes (default ~/{BACKUPS_DIR})")
    p.add_argument("--purge", action="store_true",
                   help="uninstall: also delete the base (asks for its folder name; backs it up first)")
    p.add_argument("--confirm-purge", metavar="NAME", help="non-interactive confirmation for --purge: the base's "
                   "folder name or full path (same as --yes-purge-NAME)")
    p.add_argument("--offsite-dir", metavar="DIR", help=f"offsite: the folder of its own for the archives (default "
                   f"{OFFSITE_DIR}; outside the base and the vault; kept for later runs)")
    p.add_argument("--passphrase-file", metavar="FILE", help=f"offsite: the file that opens the archives (default "
                   f"{OFFSITE_KEY}; made on the first run; never in the base, the vault or the off-site folder)")
    p.add_argument("--cipher", choices=("age", "openssl"), help="offsite: default age when installed, else openssl "
                   "AES-256 (PBKDF2)")
    p.add_argument("--max-mb", type=int, metavar="N", help=f"offsite: cap for the backup entries in one archive "
                   f"(default {OFFSITE_MAX_MB}; the vault, unless --no-vault, always goes in whole)")
    p.add_argument("--no-vault", action="store_true", help="offsite: leave the vault out of the archive and never read "
                   "it (the daily unit always passes this: the user that runs it must not be able to read the vault, "
                   "and the passphrase file is readable by that user, so a vault inside the archive would be a leak)")
    p.add_argument("--key-saved", action="store_true", help="offsite: you copied the new passphrase file to a safe "
                   "place (`check` stops reminding you)")
    p.add_argument("--keep", type=int, metavar="N", help=f"offsite: archives kept in the folder (default {OFFSITE_KEEP})")
    p.add_argument("--steps", action="store_true", help="offsite: only print the sharing and restore steps")
    p.add_argument("--restore", metavar="ARCHIVE", help="offsite: decrypt and unpack this archive into --to DIR")
    p.add_argument("--to", metavar="DIR", help="offsite --restore: an empty or new folder")
    p.add_argument("--wait", type=int, default=0, metavar="SECONDS", help="boot-check: wait this long for the network")
    p.add_argument("--settle", type=int, default=0, metavar="SECONDS", help="boot-check: then wait before looking")
    p.add_argument("--no-notify", action="store_true", help="boot-check: print the result only")
    p.add_argument("--verbose", "-v", action="store_true", help="show the products' own output")
    p.add_argument("--version", action="version", version=f"The Mothership {VERSION}")
    argv = list(sys.argv[1:] if argv is None else argv)
    yes_purge = [x for x in argv if x.startswith("--yes-purge-")]
    argv = [x for x in argv if not x.startswith("--yes-purge-")]
    a = p.parse_args(argv)
    a.yes_purge = yes_purge[-1][len("--yes-purge-"):] if yes_purge else None
    m = Mothership(a)
    try:
        if a.command in ("install", "update"):
            return m.install(update=a.command == "update")
        if a.command == "uninstall":
            return m.uninstall()
        if a.command == "check":
            return m.check()
        if a.command == "report":
            return m.report()
        if a.command == "offsite":
            return m.offsite()
        if a.command == "boot-check":
            return m.boot_check()
        return m.status()
    except Fail as ex:
        print(f"ERROR: {ex}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\ninterrupted; run the same command again to continue", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
