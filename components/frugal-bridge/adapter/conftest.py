"""Every test runs with its own HOME and FRUGAL_HOME, so a real install on this machine (e.g. ~/.frugal-bridge/
global.json, ~/.claude, ~/.hermes) can never change a result, and no test can touch the real home."""
import shutil

import pytest

ISOLATE_UNSET = ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "HERMES_HOME", "HERMES_AGENT", "FRUGAL_BASE", "FRUGAL_BRIDGE_KIT",
                 "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "GEMINI_CLI", "BRAIN_ROOT",
                 # every tool home the kit reads (kit/hosts.py root=): a real one on this machine must not leak in
                 "CONTINUE_GLOBAL_DIR", "COPILOT_HOME", "CURSOR_CONFIG_DIR", "GEMINI_CLI_HOME", "GROK_HOME",
                 "JUNIE_HOME", "OPENCLAW_STATE_DIR", "QWEN_HOME", "XDG_CONFIG_HOME")


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("FRUGAL_HOME", str(home / ".frugal-bridge"))
    for e in ISOLATE_UNSET:
        monkeypatch.delenv(e, raising=False)
    yield home


@pytest.fixture(scope="session", autouse=True)
def _remove_pytest_basetemp(request, tmp_path_factory):
    """pytest keeps the last three runs' basetemp dirs under $TMPDIR; remove this run's, its pytest-current link and
    the empty pytest-of-<user> parent at session end (a --basetemp given by the caller is left alone)."""
    yield
    if request.config.getoption("basetemp") is None:
        base = tmp_path_factory.getbasetemp()
        shutil.rmtree(base, ignore_errors=True)
        root = base.parent
        link = root / "pytest-current"
        if link.is_symlink():
            link.unlink()
        try:
            root.rmdir()
        except OSError:
            pass


# Leak guard (2026-12-09, owner: tests leave no trace in the live tool homes). The real tool homes are noted at import,
# before any fixture changes the environment; at the end of the session every file there changed during the run that
# names this run's pytest temp folder fails the run (a 2026-11-18 run left a Copilot hook pointing into /tmp/pytest-of-...).
import os as _os
import re as _re
import time as _time

_REAL_DIRS = sorted({_os.path.realpath(d) for d in
                     [_os.environ.get(v) for v in ISOLATE_UNSET + ("FRUGAL_HOME",) if _os.environ.get(v)]
                     + [_os.path.expanduser(x) for x in ("~/.claude", "~/.codex", "~/.hermes", "~/.gemini", "~/.copilot",
                                                         "~/.agents/skills", "~/.frugal-bridge", "~/.config/frugal-bridge")]
                     if _os.path.isdir(d)})
_START = _time.time()
_SKIP = {"projects", "sessions", "logs", "cache", "node_modules", ".git", "file-history", "shell-snapshots", "todos"}


def leaks(dirs=None, since=None, mark=_re.compile(r"pytest-of-[^/\s\"]+/pytest-\d+")):
    """Files under the real tool homes changed since the run started that name a pytest temp folder."""
    out = []
    for d in (_REAL_DIRS if dirs is None else dirs):
        for dp, dns, fns in _os.walk(d):
            dns[:] = [x for x in dns if x not in _SKIP]
            for fn in fns:
                f = _os.path.join(dp, fn)
                try:
                    st = _os.lstat(f)
                    if st.st_mtime < (_START if since is None else since) or st.st_size > 1_000_000:
                        continue
                    with open(f, encoding="utf-8", errors="ignore") as h:
                        if mark.search(h.read()):
                            out.append(f)
                except OSError:
                    pass
    return out


@pytest.fixture(scope="session", autouse=True)
def _no_leak_into_real_homes():
    yield
    found = leaks()
    assert not found, "tests wrote into the real tool homes: " + ", ".join(found[:10])
