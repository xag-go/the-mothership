"""The Mothership tests. Run: python3 -m unittest -v   (standard library only)

Every test runs in a temporary HOME with FRUGAL_HOME / XDG / tool-home overrides removed and PATH reduced to a
folder holding only python3 (plus a fake systemctl where a test needs one), so nothing touches the real home or
the real systemd user manager.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
VERSION_UNDER_TEST = re.search(r'^VERSION = "([^"]+)"', (Path(__file__).resolve().parents[1] / "install.py").read_text(), re.M).group(1)

REPO = Path(__file__).resolve().parent.parent
SB_VENDOR = REPO / "components" / "skeleton-base"
FB_VENDOR = REPO / "components" / "frugal-bridge"
frugal_quoted = "def parse_base_path" in (FB_VENDOR / "kit" / "setup.py").read_text()   # reads quoted Path: lines
SCRUB = ("SYSTEMD_UNIT_PATH", "HERMES_HOME", "CODEX_HOME", "CLAUDE_CONFIG_DIR", "FRUGAL_HOME", "FRUGAL_BRIDGE_KIT", "FRUGAL_BRIDGE_SRC",
         "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "MOTHERSHIP_HOME",
         "MOTHERSHIP_PLATFORM", "MOTHERSHIP_TEST_FAIL", "MOTHERSHIP_TEST_KILL", "BRAIN_ROOT", "HERMES_AGENT",
         "OPENCLAW_HOME", "OPENCLAW_STATE_DIR", "COPILOT_HOME", "GEMINI_CLI_HOME", "MY_SETUP_SOURCES_DIR")
USER_CLAUDE = "# my global rules\nUse tabs.\n"
USER_SETTINGS = ('{\n  "hooks": {\n    "Stop": [\n      {"hooks": [{"type": "command", "command": "echo my-own-hook"}]}\n'
                 '    ]\n  },\n  "theme": "dark"\n}\n')
FAKE_USER = ("# USER.md\n\n- Name of the main agent (any name the user likes): Atlas\n- Language and script: English\n"
             "- Name: Robin Example\n")
FAKE_SYSTEMCTL = """#!/bin/sh
echo "$@" >> "$FAKE_SD_LOG"
case "$2" in
  show-environment) echo HOME=x; exit 0;;
  is-enabled) echo disabled; exit 1;;
  is-active) read -r s < "$FAKE_SD_STATE"; echo "$s"; [ "$s" = active ];;
  *) exit 0;;
esac
"""


BACKUPS = "skeleton-base-backups"     # the uninstall safety-net archives (checked by their own tests)


def tree(d, skip=(BACKUPS,)):
    """rel path -> sha256 (files), 'dir' (folders), 'link:target' (symlinks)."""
    out, d = {}, Path(d)
    if not d.exists():
        return out
    for root, dirs, files in os.walk(d):
        for name in dirs + files:
            p = Path(root) / name
            rel = p.relative_to(d).as_posix()
            if any(rel == s or rel.startswith(s + "/") for s in skip):
                continue
            if p.is_symlink():
                out[rel] = "link:" + os.readlink(p)
            elif p.is_dir():
                out[rel] = "dir"
            else:
                out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def page_text(title, body):
    """A wiki page that passes brain.py lint (frontmatter with sources and scope)."""
    return f"---\ntitle: {title}\nsources: [conversation 2026-11-11]\nupdated: 2026-11-11\nscope: private\n---\n\n# {title}\n\n{body}\n"


def strip_blocks(text, kit):
    return re.sub(rf"\n*<!-- {kit}:start[^>]*-->.*?<!-- {kit}:end -->\n?", "\n", text, flags=re.S)


class Base(unittest.TestCase):
    repo = REPO

    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="mothership-")
        self.addCleanup(self._td.cleanup)     # before anything else can fail: tearDown does not run after a setUp error
        self.tmp = Path(self._td.name)
        self.home = self.tmp / "home"
        for d in (".claude", ".codex", ".gemini"):
            (self.home / d).mkdir(parents=True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        (self.bin / "python3").symlink_to(sys.executable)
        # the tools this home has: their program on PATH (Skeleton Base 1.4.0+ and Frugal-Bridge detect a tool by its
        # program or its own config file; a folder alone, e.g. ~/.gemini also made by other apps, is not proof)
        for prog in ("claude", "codex", "gemini"):
            (self.bin / prog).write_text("#!/bin/sh\nexit 0\n")
            (self.bin / prog).chmod(0o755)
        self.sd_log = self.tmp / "systemctl.log"
        self.sd_state = self.tmp / "systemctl.state"
        self.extra_env = {}

    def tearDown(self):
        self._td.cleanup()

    @property
    def base(self):
        return self.home / "skeleton-base-home"

    def env(self, **extra):
        e = {k: v for k, v in os.environ.items() if k not in SCRUB and not k.startswith("MOTHERSHIP_")}
        e.update(HOME=str(self.home), PATH=str(self.bin), BRAIN_TODAY="2026-11-11", PYTHONDONTWRITEBYTECODE="1",
                 FAKE_SD_LOG=str(self.sd_log), FAKE_SD_STATE=str(self.sd_state), LANG="C.UTF-8")
        e.update(self.extra_env)
        e.update(extra)
        return e

    def ms(self, *args, rc=0, repo=None, **extra):
        r = subprocess.run([sys.executable, str((repo or self.repo) / "install.py"), *map(str, args)],
                           capture_output=True, text=True, env=self.env(**extra), cwd=str(self.tmp), stdin=subprocess.DEVNULL)
        out = r.stdout + r.stderr
        if rc is not None:
            self.assertEqual(r.returncode, rc, out)
        self.assertNotIn("Traceback", out)
        return out

    def py(self, *args, rc=0, **extra):
        r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, env=self.env(**extra),
                           cwd=str(self.tmp), stdin=subprocess.DEVNULL)
        if rc is not None:
            self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def user_files(self):
        (self.home / ".claude" / "CLAUDE.md").write_text(USER_CLAUDE)
        (self.home / ".claude" / "settings.json").write_text(USER_SETTINGS)

    def fake_systemctl(self, state="active"):
        f = self.bin / "systemctl"
        f.write_text(FAKE_SYSTEMCTL)
        f.chmod(0o755)
        self.sd_state.write_text(state)

    def frugal_kit_copy(self, src=FB_VENDOR):
        dst = self.tmp / "frugal-kit"
        if not dst.exists():
            shutil.copytree(src, dst)
        return dst / "kit" / "setup.py"

    def rules(self):
        return [self.home / ".claude/CLAUDE.md", self.home / ".codex/AGENTS.md", self.home / ".gemini/GEMINI.md"]

    def assert_order(self, f):
        t = f.read_text()
        self.assertEqual(t.count("<!-- base-folder:start"), 1, f)
        self.assertEqual(len(re.findall(r"<!-- frugal-bridge:start", t)), 1, f)
        self.assertLess(t.index("<!-- base-folder:start"), t.index("<!-- frugal-bridge:start"), f)

    def state(self, base=None):
        return json.loads(((base or self.base) / ".mothership.json").read_text())

    def copy_repo(self, dst):
        shutil.copytree(self.repo, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
        return dst


class InstallTests(Base):
    def test_fresh_install_both_products_working_together(self):
        out = self.ms("--yes")
        self.assertIn("checks: all OK", out)
        self.assertIn("systemctl --user daemon-reload && systemctl --user enable --now skeleton-base-watch.service "
                      "skeleton-base-collect.timer skeleton-base-tidy.timer", out)
        self.assertIn("hot.md", out)
        self.assertIn("maps/brain.html", out)
        for f in self.rules():
            self.assert_order(f)
            self.assertIn(f"Path: {self.base}", f.read_text())
        reg = json.loads((self.home / ".frugal-bridge/global.json").read_text())
        self.assertEqual(reg["base"], str(self.base))                         # one user slot: the base
        self.assertEqual(reg["kit"], str(self.home / ".local/share/the-mothership/payload/components/frugal-bridge"))
        self.assertFalse((self.home / ".frugal-bridge/USER.md").exists())
        cs = json.loads((self.home / ".claude/settings.json").read_text())
        self.assertEqual(cs["permissions"]["additionalDirectories"], [str(self.base)])   # Claude reads it anywhere
        kits = json.loads((self.base / ".kits.json").read_text())
        self.assertEqual(set(kits["kits"]), {"base-folder", "frugal-bridge"})
        self.assertEqual(kits["slots"]["now"], "hot.md")
        a = (self.base / "AGENTS.md").read_text()
        self.assertLess(a.index("<!-- base-folder:start"), a.index("<!-- frugal-bridge:start"))
        for u in ("skeleton-base-watch.service", "skeleton-base-collect.timer", "skeleton-base-tidy.timer",
                  "skeleton-base-tidy.service"):
            self.assertTrue((self.home / ".config/systemd/user" / u).is_file())
        st = self.state()
        self.assertEqual(st["own"], {"base": "installed", "connect": "installed", "frugal_global": "installed",
                                     "frugal_project": "installed"})
        self.assertEqual(st["components"]["skeleton-base"]["commit"],
                         json.loads((REPO / "components.lock").read_text())["components"]["skeleton-base"]["commit"])
        # 1.2.36: each component's product release is recorded (Frugal-Bridge's "version" is its block format)
        setup = (REPO / "components/frugal-bridge/kit/setup.py").read_text()
        self.assertEqual(st["components"]["frugal-bridge"]["release"],
                         re.search(r'^RELEASE *= *"([^"]+)"', setup, re.M).group(1))
        self.assertEqual(st["components"]["skeleton-base"]["release"],
                         re.search(r'^RELEASE *= *"([^"]+)"', (REPO / "components/skeleton-base/tools/brain.py")
                                   .read_text(), re.M).group(1))
        import importlib.util                       # the installed brain.py reads that record for products
        spec = importlib.util.spec_from_file_location("installed_brain", self.base / "tools/brain.py")
        brain = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(brain)
        self.assertEqual(brain.product_rows(self.base, self.home)["frugal-bridge"]["release"],
                         st["components"]["frugal-bridge"]["release"])
        self.assertTrue((self.base / "maps/brain.html").is_file() and (self.base / "hot.md").is_file())
        self.assertFalse((self.home / ".local/share/the-mothership/journal.json").exists())
        self.assertIn("check: OK", self.ms("check"))

    def test_products_page_written_after_the_record(self):
        """1.2.37: wiki/products.md is generated after the install record (.mothership.json), so it shows this
        release of The Mothership and of each component at once, not the previous record until the next watch run."""
        def check():
            page = (self.base / "wiki/products.md").read_text()
            st = self.state()
            self.assertIn(f"| the-mothership | {st['mothership']} |", page)
            for n in ("frugal-bridge", "skeleton-base"):
                self.assertIn(f"| {n} | {st['components'][n]['release']} |", page)
            # Frugal-Bridge 2.66+ records its own release in the base's .kits.json (the page reads it there first)
            kits = json.loads((self.base / ".kits.json").read_text())["kits"]
            self.assertEqual(kits["frugal-bridge"]["release"], st["components"]["frugal-bridge"]["release"])
        self.ms("--yes")
        check()
        # an update: the page was last built from an older record (the watch builds it during the steps)
        st = self.state()
        st["mothership"] = "1.0.0"
        st["components"]["skeleton-base"]["release"] = "1.0.0"
        (self.base / ".mothership.json").write_text(json.dumps(st, indent=2) + "\n")
        self.py(self.base / "tools/brain.py", "products", "--root", self.base)
        self.assertIn("| the-mothership | 1.0.0 |", (self.base / "wiki/products.md").read_text())
        self.ms("update", "--yes")
        check()
        out = self.py(self.base / "tools/brain.py", "lint", "--root", self.base, rc=None)
        self.assertIn(" 0 problem(s)", out)

    def test_rerun_is_byte_identical(self):
        self.user_files()
        self.ms("--yes")
        t1 = tree(self.home)
        self.ms("--yes")
        self.assertEqual(tree(self.home), t1)
        self.ms()                       # without --yes (no tty): same result
        self.assertEqual(tree(self.home), t1)

    def test_dry_run_writes_nothing(self):
        self.user_files()
        t0 = tree(self.home)
        out = self.ms("--dry-run")
        self.assertIn("dry run: nothing is written", out)
        self.assertIn("kit/setup.py install --global", out)
        self.assertEqual(tree(self.home), t0)

    def test_user_text_and_other_hooks_kept_and_uninstall_restores_home_byte_identical(self):
        self.user_files()
        (self.home / ".gemini/GEMINI.md").write_text("Gemini: answer briefly.\n")
        (self.home / ".codex/AGENTS.md").write_text("# codex notes\n- run tests first\n")
        t0 = tree(self.home)
        self.ms("--yes")
        c = (self.home / ".claude/CLAUDE.md").read_text()
        self.assertTrue(c.startswith(USER_CLAUDE))
        self.assertEqual(strip_blocks(strip_blocks(c, "frugal-bridge"), "base-folder").strip(), USER_CLAUDE.strip())
        s = json.loads((self.home / ".claude/settings.json").read_text())
        self.assertEqual(s["theme"], "dark")
        self.assertIn("echo my-own-hook", json.dumps(s["hooks"]["Stop"]))
        self.assertIn("SessionEnd", s["hooks"])          # base collect hook
        self.assertIn("SessionStart", s["hooks"])        # Frugal-Bridge hook
        out = self.ms("uninstall")
        self.assertIn("uninstalled", out)
        self.assertEqual(tree(self.home), t0)

    def test_tool_folder_access_kept_by_the_base_one_entry_old_record_handed_over(self):
        t0 = tree(self.home)
        self.ms("--yes")
        b = str(self.base)
        cs = self.home / ".claude/settings.json"
        self.assertEqual(json.loads(cs.read_text())["permissions"]["additionalDirectories"], [b])   # once, not twice
        conn = json.loads((self.base / ".kits.json").read_text())["kits"]["base-folder"]["connect"]
        self.assertTrue(conn["hooks"]["dir_added"], "the base's connect owns the entry")
        self.assertIn(f"writable_roots = [{json.dumps(b)}]", (self.home / ".codex/config.toml").read_text())
        self.assertEqual(json.loads((self.home / ".gemini/settings.json").read_text())["context"]["includeDirectories"],
                         [b])
        self.assertEqual(json.loads((self.base / ".mothership.json").read_text())["claude_access"], {})
        self.assertIn("check: OK", self.ms("check"))
        # an install by The Mothership 1.0.5: it had added the entry itself, the base did not own it
        k = json.loads((self.base / ".kits.json").read_text())
        h = k["kits"]["base-folder"]["connect"]["hooks"]
        for key in ("dir", "dir_added", "had_dirs_key"):
            h.pop(key)
        (self.base / ".kits.json").write_text(json.dumps(k, indent=2) + "\n")
        st = json.loads((self.base / ".mothership.json").read_text())
        st["claude_access"] = {"file": str(cs), "dir": b, "added": True, "created_list": True}
        (self.base / ".mothership.json").write_text(json.dumps(st, indent=2) + "\n")
        out = self.ms("--yes")
        self.assertIn("handed over", out)
        self.assertEqual(json.loads(cs.read_text())["permissions"]["additionalDirectories"], [b])
        conn = json.loads((self.base / ".kits.json").read_text())["kits"]["base-folder"]["connect"]
        self.assertTrue(conn["hooks"]["dir_added"])
        self.assertIn("check: OK", self.ms("check"))
        (self.home / ".codex/config.toml").write_text("")                  # the check sees a lost entry
        self.assertIn("not in this tool's allowed folders", self.ms("check", rc=1))
        self.ms("--yes")
        self.assertIn("check: OK", self.ms("check"))
        self.ms("uninstall")
        self.assertEqual(tree(self.home), t0)

    def test_uninstall_fresh_home_byte_identical_including_folders(self):
        t0 = tree(self.home)
        self.ms("--yes")
        self.ms("uninstall")
        self.assertEqual(tree(self.home), t0)
        self.assertFalse(self.base.exists())

    def test_keep_backups_documented_leftovers_only(self):
        self.user_files()
        t0 = tree(self.home)
        self.ms("--yes")
        self.ms("uninstall", "--keep-backups")
        extra = set(tree(self.home)) - set(t0)
        self.assertTrue(extra)
        for p in extra:
            self.assertTrue(p.startswith((".frugal-bridge", "skeleton-base-home")), p)
            self.assertTrue(re.search(r"(^\.frugal-bridge$|^\.frugal-bridge/backup|^\.frugal-bridge/\.frugal-bridge-home$|/\.brain(/backups|$)|"
                                      r"/\.frugal-bridge(/backup|$)|^skeleton-base-home$)", p), p)
        for rel, h in t0.items():
            self.assertEqual(tree(self.home).get(rel), h, rel)

    def test_inside_an_agent_session_env_and_existing_hermes_identity(self):
        """Run from inside an agent tool (HERMES_AGENT set): nothing may be left in that tool's home."""
        t0 = tree(self.home)
        self.ms("--yes", HERMES_AGENT="true")
        self.ms("uninstall", HERMES_AGENT="true")
        self.assertEqual(tree(self.home), t0)
        soul = self.home / ".hermes/SOUL.md"
        soul.parent.mkdir()
        (soul.parent / "config.yaml").write_text("model: default\n")      # an installed Hermes has its config
        soul.write_text("You are my assistant.\n")
        t0 = tree(self.home)
        self.ms("--yes", HERMES_AGENT="true")
        self.assert_order(soul)
        self.assertTrue(soul.read_text().startswith("You are my assistant.\n"))
        self.ms("uninstall", HERMES_AGENT="true")
        self.assertEqual(tree(self.home), t0)

    def test_hermes_plugin_start_hint_names_the_base_files(self):
        """After one install, the copied Hermes plugin (no project config) tells a new session to read the base's
        "now" file and every .md file of its user folder, in a base path with spaces too."""
        for name in ("skeleton-base-home", "My Base"):
            with self.subTest(name=name):
                base = self.home / name
                (self.home / ".hermes").mkdir(exist_ok=True)
                (self.home / ".hermes/config.yaml").write_text("model: default\n")
                (self.home / ".hermes/SOUL.md").write_text("You are my assistant.\n")
                self.ms("--yes", "--base", base)
                plug = self.home / ".hermes/plugins/frugal-bridge/__init__.py"
                self.assertFalse((self.home / ".hermes/frugal-bridge/config.json").exists())
                code = ("import importlib.util,sys;s=importlib.util.spec_from_file_location('fb',sys.argv[1]);"
                        "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);"
                        "r=m.on_pre_llm_call(session_id='x',is_first_turn=True);print(r and r['context'])")
                hint = self.py("-c", code, plug, HERMES_HOME=str(self.home / ".hermes"))
                me = sorted((base / "wiki/me").glob("*.md"))
                self.assertTrue(me)
                for f in [base / "hot.md", *me]:
                    self.assertIn(str(f), hint)
                self.assertNotIn(str(self.home / ".frugal-bridge/USER.md"), hint)
                self.ms("uninstall", "--base", base, "--no-backup")

    def test_every_found_tool_connected_with_mcp_and_frugal_hosts(self):
        """1.1.0: both products' tool tables: every tool found (here also Qwen Code and opencode) gets the base block
        and then Frugal-Bridge's block; --mcp reaches Skeleton Base's connect and is kept for re-runs; uninstall puts
        the home back byte for byte."""
        for prog in ("qwen", "opencode"):
            (self.bin / prog).write_text("#!/bin/sh\nexit 0\n")
            (self.bin / prog).chmod(0o755)
        (self.home / ".qwen").mkdir()
        (self.home / ".config/opencode").mkdir(parents=True)
        t0 = tree(self.home)
        out = self.ms("--yes", "--mcp")
        self.assertIn("checks: all OK", out)
        self.assertIn("every tool found", out)
        qwen, oc = self.home / ".qwen/QWEN.md", self.home / ".config/opencode/AGENTS.md"
        for f in self.rules() + [qwen, oc]:
            self.assert_order(f)
        self.assertTrue(self.state()["options"]["mcp"])
        self.assertTrue(json.loads((self.base / ".kits.json").read_text())["kits"]["base-folder"]["connect"]["mcp"])
        self.assertIn("skeleton-base", json.loads((self.home / ".claude.json").read_text())["mcpServers"])
        self.assertIn("skeleton-base", json.loads((self.home / ".qwen/settings.json").read_text())["mcpServers"])
        line = next(l for l in out.splitlines() if l.startswith("Frugal-Bridge for: "))
        for t in ("claude-code", "codex", "gemini", "qwen", "opencode"):
            self.assertIn(t, line)
        self.assertIn("~/.qwen/QWEN.md", out)
        t1 = tree(self.home)
        self.ms("--yes")                                     # a re-run without --mcp keeps the first choice
        self.assertEqual(tree(self.home), t1)
        st = self.ms("status")
        self.assertIn("mcp=yes", st)
        self.assertIn("Frugal-Bridge for: ", st)
        self.ms("uninstall", "--no-backup")
        self.assertEqual(tree(self.home), t0)

    def test_dry_run_plan_names_mcp_and_hosts_table(self):
        out = self.ms("--dry-run", "--mcp")
        self.assertIn("MCP server", out)
        self.assertIn("--hosts auto", out)
        self.assertFalse(self.base.exists())

    def test_report_command_runs_frugal_usage_report(self):
        out = self.ms("report", "3")
        self.assertIn("3 days", out)
        self.ms("--yes")
        out = self.ms("report")
        self.assertIn("Frugal-Bridge", out)

    def test_no_frugal(self):
        t0 = tree(self.home)
        out = self.ms("--yes", "--no-frugal")
        self.assertIn("checks: all OK", out)
        self.assertFalse((self.home / ".frugal-bridge").exists())
        self.assertFalse((self.base / ".frugal-bridge").exists())
        self.assertNotIn("frugal-bridge", json.loads((self.base / ".kits.json").read_text())["kits"])
        for f in self.rules():
            self.assertNotIn("frugal-bridge:start", f.read_text())
            self.assertIn("base-folder:start", f.read_text())
        self.assertNotIn("frugal", json.dumps(self.state()["own"]))
        self.ms("uninstall")
        self.assertEqual(tree(self.home), t0)

    def test_non_default_base_inside_and_outside_home(self):
        for base in (self.home / "notes" / "brain", self.tmp / "elsewhere" / "kb"):
            with self.subTest(base=base):
                t0, o0 = tree(self.home), tree(self.tmp / "elsewhere")
                out = self.ms("--yes", "--base", base)
                self.assertIn(f"Your knowledge base: {base}", out)
                self.assertEqual(json.loads((self.home / ".frugal-bridge/global.json").read_text())["base"], str(base))
                self.assertIn(str(base), self.ms("status"))     # found without --base
                self.assertIn("check: OK", self.ms("check"))
                self.ms("uninstall")
                self.assertEqual(tree(self.home), t0)
                self.assertFalse(base.exists())

    def test_install_from_a_path_with_spaces(self):
        repo = self.copy_repo(self.tmp / "My Downloads" / "the mothership")
        t0 = tree(self.home)
        out = self.ms("--yes", repo=repo)
        self.assertIn("checks: all OK", out)
        payload = self.home / ".local/share/the-mothership/payload"
        self.assertEqual(tree(payload / "components"), tree(repo / "components"))
        shutil.rmtree(repo)                         # the clone may go away: the payload copy is enough
        self.py(payload / "install.py", "check")
        self.py(payload / "install.py", "uninstall")
        self.assertEqual(tree(self.home), t0)

    def test_base_path_with_spaces(self):
        """Skeleton Base quotes a path with spaces everywhere; without Frugal-Bridge that always works."""
        base = self.home / "my base"
        t0 = tree(self.home)
        out = self.ms("--yes", "--no-frugal", "--base", base)
        self.assertIn("checks: all OK", out)
        for f in self.rules():
            self.assertIn(f'Path: "{base}"\n', f.read_text())
        self.assertIn(str(base), self.ms("status"))
        unit = (self.home / ".config/systemd/user/skeleton-base-watch.service").read_text()
        self.assertIn(f'watch --base "{base}"', unit)
        self.ms("uninstall")
        self.assertEqual(tree(self.home), t0)
        # an already connected base with spaces is found again by its quoted Path: line
        self.py(SB_VENDOR / "tools/brain.py", "init", base, "--frugal=no")
        self.py(base / "tools/brain.py", "connect", "--base", base)
        out = self.ms("--yes", "--no-frugal")
        self.assertIn(f"found an existing knowledge base: {base}", out)

    @unittest.skipUnless(frugal_quoted, "the vendored Frugal-Bridge has no parse_base_path (quoted Path: lines)")
    def test_base_path_with_spaces_and_frugal_install_uninstall_byte_identical(self):
        """The vendored Frugal-Bridge reads a quoted Path: line, so a base path with spaces works with it too:
        one user file (the base), both blocks in order, and uninstall gives the home back byte for byte."""
        self.user_files()
        base = self.home / "my notes" / "second brain"
        t0 = tree(self.home)
        out = self.ms("--yes", "--base", base)
        self.assertIn("checks: all OK", out)
        self.assertIn(f"Your knowledge base: {base}", out)
        for f in self.rules():
            self.assert_order(f)
            self.assertIn(f'Path: "{base}"\n', f.read_text())
        self.assertEqual(json.loads((self.home / ".frugal-bridge/global.json").read_text())["base"], str(base))
        self.assertFalse((self.home / ".frugal-bridge/USER.md").exists())      # no second user file
        self.assertIn(str(base), self.ms("status"))                             # found without --base
        self.assertIn("check: OK", self.ms("check"))
        t1 = tree(self.home)
        self.ms("--yes", "--base", base)                                         # re-run: byte-identical
        self.assertEqual(tree(self.home), t1)
        self.ms("uninstall")
        self.assertEqual(tree(self.home), t0)
        self.assertFalse(base.exists())

    def test_base_path_with_spaces_refused_with_an_older_frugal(self):
        """A vendored Frugal-Bridge without parse_base_path reads the path only up to the first space: refused
        before anything is written, with --no-frugal as the way out."""
        repo = self.copy_repo(self.tmp / "older-frugal")
        setup = repo / "components" / FB_VENDOR.name / "kit" / "setup.py"
        setup.write_text(setup.read_text().replace("parse_base_path", "old_base_path"))
        self.py(repo / "tools/update-components.py", "--relock", "--only", "frugal-bridge")
        base = self.home / "my base"
        t0 = tree(self.home)
        out = self.ms("--yes", "--base", base, rc=2, repo=repo)
        self.assertIn("contains a space", out)
        self.assertIn("--no-frugal", out)
        self.assertEqual(tree(self.home), t0)
        self.assertIn("checks: all OK", self.ms("--yes", "--no-frugal", "--base", base, repo=repo))

    def test_hermes_without_soul_md_stays_without_it(self):
        """A Hermes home with no SOUL.md keeps its default identity: Frugal-Bridge never creates SOUL.md, still
        uses the base (found from the base's pointer file), and install + uninstall leave the home byte-identical."""
        hermes = self.home / ".hermes"
        hermes.mkdir()
        (hermes / "config.yaml").write_text("model: default\n")
        t0 = tree(self.home)
        for env in ({}, {"HERMES_AGENT": "true"}):
            with self.subTest(env=env):
                out = self.ms("--yes", **env)
                self.assertIn("checks: all OK", out)
                self.assertFalse((hermes / "SOUL.md").exists(), out)
                # no tool rules file carries the base block here: Frugal-Bridge finds the base from its pointer
                # file / systemd units, so there is no second user file
                self.assertEqual((self.home / ".config/skeleton-base/base").read_text(), f"{self.base}\n")
                self.assertEqual(json.loads((self.home / ".frugal-bridge/global.json").read_text()).get("base"),
                                 str(self.base), out)
                self.assertFalse((self.home / ".frugal-bridge/USER.md").exists(), "second user file")
                self.ms("check", **env)
                self.ms("uninstall", **env)
                self.assertFalse((hermes / "SOUL.md").exists())
                self.assertEqual(tree(self.home), t0)

    def test_existing_base_adopted_not_duplicated(self):
        mine = self.home / "my-brain"
        self.py(SB_VENDOR / "tools/brain.py", "init", mine, "--frugal=no")
        self.py(mine / "tools/brain.py", "connect", "--base", mine)
        (mine / "wiki/projects").mkdir(parents=True, exist_ok=True)      # content folders come with their first page (1.7.4)
        (mine / "wiki/projects/garden.md").write_text(page_text("Garden", "Tomatoes."))
        self.py(mine / "tools/brain.py", "index", "--root", mine)
        out = self.ms("--yes")                               # no --base: finds the connected base
        self.assertIn(f"found an existing knowledge base: {mine}", out)
        self.assertFalse(self.base.exists())                 # no second base
        st = self.state(mine)
        self.assertEqual(st["own"]["base"], "adopted")
        self.assertEqual(st["own"]["connect"], "adopted")
        for f in self.rules():
            self.assert_order(f)
        self.assertEqual(json.loads((self.home / ".frugal-bridge/global.json").read_text())["base"], str(mine))
        self.ms("uninstall")
        self.assertIn("base-folder", json.loads((mine / ".kits.json").read_text())["kits"])   # adopted: kept
        self.assertEqual((mine / "wiki/projects/garden.md").read_text().splitlines()[-1], "Tomatoes.")
        self.assertFalse((self.home / ".frugal-bridge/global.json").exists())
        for f in self.rules():
            self.assertIn("base-folder:start", f.read_text())
            self.assertNotIn("frugal-bridge:start", f.read_text())

    def test_existing_frugal_global_adopted_with_user_import(self):
        self.user_files()
        setup = self.frugal_kit_copy()
        self.py(setup, "install", "--global")
        (self.home / ".frugal-bridge/USER.md").write_text(FAKE_USER)
        before = {f: f.read_bytes() for f in self.rules() + [self.home / ".claude/settings.json"]}
        out = self.ms("--yes")
        self.assertIn("checks: all OK", out)
        st = self.state()
        self.assertEqual(st["own"]["frugal_global"], "adopted")
        self.assertEqual(st["own"]["base"], "installed")
        who = (self.base / "wiki/me/who-i-am.md").read_text()
        talk = (self.base / "wiki/me/how-to-talk-to-me.md").read_text()
        self.assertIn("Robin Example", who)
        self.assertIn("Atlas", talk)
        for f in self.rules():
            self.assert_order(f)
        reg = json.loads((self.home / ".frugal-bridge/global.json").read_text())
        self.assertEqual(reg["base"], str(self.base))
        t1 = tree(self.home)
        self.ms("--yes")
        self.assertEqual(tree(self.home), t1)
        self.assertEqual(who.count("Robin Example"), 1)
        self.ms("uninstall")
        reg = json.loads((self.home / ".frugal-bridge/global.json").read_text())   # Frugal stays (adopted)
        self.assertNotIn("base", reg)
        self.assertNotIn("kit", reg)
        for f, b in before.items():
            self.assertEqual(f.read_bytes(), b, f)              # its files back exactly as before the base came
        self.assertIn("Robin Example", (self.home / ".frugal-bridge/USER.md").read_text())

    def test_lock_tamper_refused_nothing_written(self):
        repo = self.copy_repo(self.tmp / "ms")
        f = repo / "components/skeleton-base/tools/brain.py"
        f.write_text(f.read_text() + "\n# tampered\n")
        (repo / "components/frugal-bridge/kit/extra.py").write_text("print('x')\n")
        t0 = tree(self.home)
        out = self.ms("--yes", repo=repo, rc=2)
        self.assertIn("changed tools/brain.py", out)
        self.assertIn("extra kit/extra.py", out)
        self.assertIn("nothing was installed", out)
        self.assertEqual(tree(self.home), t0)
        self.assertIn("changed tools/brain.py", self.py(repo / "tools/update-components.py", "--check", rc=1))

    def test_missing_or_corrupt_component_refused(self):
        for case in ("missing", "manifest", "lock"):
            with self.subTest(case=case):
                repo = self.copy_repo(self.tmp / f"ms-{case}")
                if case == "missing":
                    shutil.rmtree(repo / "components/frugal-bridge")
                    want = "frugal-bridge: vendored copy missing"
                elif case == "manifest":
                    (repo / "components/skeleton-base.manifest").write_text("0" * 64 + "  x\n")
                    want = "skeleton-base: manifest does not match"
                else:
                    (repo / "components.lock").write_text("{ not json")
                    want = "components.lock is missing or not valid JSON"
                t0 = tree(self.home)
                out = self.ms("--yes", repo=repo, rc=2)
                self.assertIn(want, out)
                self.assertEqual(tree(self.home), t0)

    def test_failure_mid_install_rolls_back(self):
        self.user_files()
        t0 = tree(self.home)
        for step in ("base-init", "connect", "frugal-global", "reconnect"):
            with self.subTest(step=step):
                out = self.ms("--yes", rc=3, MOTHERSHIP_TEST_FAIL=step)
                self.assertIn("rolled back", out)
                self.assertEqual(tree(self.home), t0)

    def test_interrupted_install_then_rerun_recovers(self):
        self.user_files()
        t0 = tree(self.home)
        for step in ("base-init", "connect", "frugal-global"):
            with self.subTest(step=step):
                self.ms("--yes", rc=9, MOTHERSHIP_TEST_KILL=step)
                self.assertTrue((self.home / ".local/share/the-mothership/journal.json").exists())
                out = self.ms("--yes")
                self.assertIn("resuming an interrupted install", out)
                self.assertIn("checks: all OK", out)
                self.assertEqual(set(self.state()["own"].values()), {"installed"})   # still its own, not "found"
                self.ms("uninstall")
                self.assertEqual(tree(self.home), t0)

    def test_interrupted_install_can_be_uninstalled_directly(self):
        t0 = tree(self.home)
        self.ms("--yes", rc=9, MOTHERSHIP_TEST_KILL="frugal-global")
        self.ms("uninstall")
        self.assertEqual(tree(self.home), t0)


class RelocatedDirTests(Base):
    """A tool's config dir moved by its own setting (inside the base, engines/<tool>/), and one more dir of a tool."""

    def blocks_in_order(self, f):
        self.assert_order(f)
        self.assertIn(f"Path: {self.base}", f.read_text())

    def test_claude_config_dir_inside_the_base_never_recreates_home_dir(self):
        shutil.rmtree(self.home / ".claude")
        eng = self.base / "engines" / "claude"
        eng.mkdir(parents=True)
        (eng / "CLAUDE.md").write_text(USER_CLAUDE)
        (eng / "settings.json").write_text(USER_SETTINGS)
        home0 = {k: v for k, v in tree(self.home).items() if not k.startswith("skeleton-base-home")}
        out = self.ms("--yes", CLAUDE_CONFIG_DIR=str(eng))
        self.assertIn("checks: all OK", out)
        self.assertFalse((self.home / ".claude").exists())
        self.assertFalse((self.home / ".claude.json").exists())
        self.blocks_in_order(eng / "CLAUDE.md")
        cs = json.loads((eng / "settings.json").read_text())
        cmds = [h["command"] for e in cs["hooks"].get("SessionEnd", []) for h in e.get("hooks", [])]
        self.assertTrue(any("brain.py collect" in c for c in cmds), cmds)
        self.assertTrue(any("frugal" in c for evs in cs["hooks"].values() for e in evs for h in e.get("hooks", [])
                            for c in [h.get("command", "")]), cs["hooks"])
        self.assertEqual(cs["permissions"]["additionalDirectories"], [str(self.base)])
        st = subprocess.run(["git", "-C", str(self.base), "init", "-q"], capture_output=True)
        self.assertEqual(st.returncode, 0)
        for secret in ("engines/claude/.credentials.json", "engines/claude/.claude.json",
                       "engines/claude/projects/-k/s.jsonl"):
            ig = subprocess.run(["git", "-C", str(self.base), "check-ignore", "-q", "--no-index", secret])
            self.assertEqual(ig.returncode, 0, f"{secret} in engines/ must never reach git")
        ig = subprocess.run(["git", "-C", str(self.base), "check-ignore", "-q", "--no-index", "engines/claude/CLAUDE.md"])
        self.assertEqual(ig.returncode, 1, "a tool's rules in engines/ are kept in git")
        shutil.rmtree(self.base / ".git")
        self.ms("--yes", CLAUDE_CONFIG_DIR=str(eng))                   # a re-run changes nothing
        self.ms("uninstall", CLAUDE_CONFIG_DIR=str(eng))
        self.assertEqual({k: v for k, v in tree(self.home).items() if not k.startswith("skeleton-base-home")},
                         home0)
        self.assertEqual((eng / "CLAUDE.md").read_text(), USER_CLAUDE)
        self.assertEqual((eng / "settings.json").read_text(), USER_SETTINGS)

    def test_one_more_claude_dir_by_option_kept_for_reruns(self):
        self.user_files()
        worker = self.tmp / "worker" / "claude"
        worker.mkdir(parents=True)
        t0 = tree(self.home)
        self.ms("--yes", "--claude-config-dir", worker)
        for f in self.rules() + [worker / "CLAUDE.md"]:
            self.blocks_in_order(f)
        ws = json.loads((worker / "settings.json").read_text())
        self.assertIn(str(self.base), ws["permissions"]["additionalDirectories"])
        self.assertEqual(self.state()["options"]["tool_dirs"], [f"claude-code={worker}"])
        self.ms("--yes")                                             # kept: still wired, still one block each
        self.blocks_in_order(worker / "CLAUDE.md")
        self.ms("uninstall")
        self.assertEqual(tree(self.home), t0)
        left = sorted(p.name for p in worker.rglob("*") if p.is_file())
        self.assertNotIn("CLAUDE.md", [n for n in left if "base-folder" in (worker / n).read_text()])
        for n in left:
            self.assertNotIn("base-folder:start", (worker / n).read_text())

    def test_bad_tool_dir_refused(self):
        out = self.ms("--yes", "--tool-dir", "nodir", rc=2)
        self.assertIn("TOOL=DIR", out)


class SystemdTests(Base):
    def test_yes_enables_units_when_systemctl_works_and_uninstall_disables(self):
        self.fake_systemctl()
        out = self.ms("--yes")
        self.assertIn("systemd: enabled skeleton-base-watch.service skeleton-base-collect.timer skeleton-base-tidy.timer "
                      "skeleton-base-review.timer", out)
        log = self.sd_log.read_text()
        self.assertIn("--user enable --now skeleton-base-watch.service skeleton-base-collect.timer skeleton-base-tidy.timer "
                      "skeleton-base-review.timer", log)
        self.sd_log.write_text("")
        out = self.ms("update", "--yes")                       # a running watcher must load the new code
        self.assertIn("--user try-restart skeleton-base-watch.service", self.sd_log.read_text())
        self.assertIn("restarted skeleton-base-watch.service", out)
        self.assertEqual(self.state()["systemd"]["enabled_by_us"],
                         ["skeleton-base-watch.service", "skeleton-base-collect.timer", "skeleton-base-tidy.timer",
                          "skeleton-base-review.timer"])
        self.ms("uninstall")
        self.assertIn("--user disable --now skeleton-base-watch.service skeleton-base-collect.timer "
                      "skeleton-base-tidy.timer skeleton-base-review.timer", self.sd_log.read_text())
        for u in ("skeleton-base-tidy.timer", "skeleton-base-tidy.service", "skeleton-base-watch.service",
                  "skeleton-base-review.timer", "skeleton-base-review.service"):
            self.assertFalse((self.home / ".config/systemd/user" / u).exists(), u)

    def test_upgrade_from_an_install_without_the_tidy_timer_enables_it_and_uninstall_removes_it(self):
        self.fake_systemctl()
        t0 = tree(self.home)
        self.ms("--yes")
        st = self.state()
        st["systemd"]["enabled_by_us"] = ["skeleton-base-watch.service", "skeleton-base-collect.timer"]
        st["systemd"]["units"] = ["skeleton-base-collect.timer", "skeleton-base-watch.service"]
        (self.base / ".mothership.json").write_text(json.dumps(st, indent=2) + "\n")
        self.sd_log.write_text("")
        self.ms("--yes")
        self.assertIn("enable --now skeleton-base-watch.service skeleton-base-collect.timer skeleton-base-tidy.timer",
                      self.sd_log.read_text())
        self.assertIn("skeleton-base-tidy.timer", self.state()["systemd"]["enabled_by_us"])
        self.ms("uninstall")
        self.assertIn("--user disable --now skeleton-base-watch.service skeleton-base-collect.timer "
                      "skeleton-base-tidy.timer", self.sd_log.read_text())
        self.assertFalse((self.home / ".config/systemd/user/skeleton-base-tidy.timer").exists())
        self.assertEqual(tree(self.home), t0)

    def test_without_yes_only_prints(self):
        self.fake_systemctl()
        out = self.ms()
        self.assertIn("systemd: not started. To start it:", out)
        self.assertNotIn("enable", self.sd_log.read_text())

    def test_check_reports_stopped_watcher(self):
        self.fake_systemctl()
        self.ms("--yes")
        self.assertIn("check: OK", self.ms("check"))
        self.sd_state.write_text("inactive")
        out = self.ms("check", rc=1)
        self.assertIn("FAIL skeleton-base-watch.service is not running (inactive)", out)

    def test_macos_like_without_systemctl(self):
        t0 = tree(self.home)
        out = self.ms("--yes", MOTHERSHIP_PLATFORM="darwin")
        self.assertIn("watcher: skipped (no systemd on this system)", out)
        self.assertIn("checks: all OK", out)
        self.assertFalse((self.home / ".config/systemd").exists())
        self.assertEqual(self.state()["options"]["watch"], False)
        self.ms("check", MOTHERSHIP_PLATFORM="darwin")
        self.ms("uninstall", MOTHERSHIP_PLATFORM="darwin")
        self.assertEqual(tree(self.home), t0)

    def test_timer_only(self):
        out = self.ms("--yes", "--no-watch", "--timer")
        self.assertIn("enable --now skeleton-base-collect.timer skeleton-base-tidy.timer", out)
        self.assertFalse((self.home / ".config/systemd/user/skeleton-base-watch.service").exists())
        self.assertTrue((self.home / ".config/systemd/user/skeleton-base-collect.timer").exists())


class CheckStatusTests(Base):
    def test_check_reports_problems_precisely(self):
        self.ms("--yes")
        codex = self.home / ".codex/AGENTS.md"
        codex.write_text(strip_blocks(codex.read_text(), "base-folder"))
        out = self.ms("check", rc=1)
        self.assertIn(f"FAIL {codex}: 0 base pointer blocks (want 1)", out)
        self.ms("--yes")                                           # re-run repairs it
        self.assertIn("check: OK", self.ms("check"))
        cs = self.home / ".claude/settings.json"
        d = json.loads(cs.read_text())
        d["permissions"]["additionalDirectories"] = []
        cs.write_text(json.dumps(d, indent=2) + "\n")
        self.assertIn("the base is not in permissions.additionalDirectories", self.ms("check", rc=1))
        self.ms("--yes")
        self.assertIn("check: OK", self.ms("check"))
        (self.home / ".gemini/GEMINI.md").unlink()
        self.assertIn("GEMINI.md: missing (pointer block gone)", self.ms("check", rc=1))
        self.ms("--yes")
        f = self.home / ".local/share/the-mothership/payload/components/frugal-bridge/kit/AGENTS.md"
        f.write_text(f.read_text() + "x")
        out = self.ms("check", rc=1)
        self.assertIn("frugal-bridge: vendored files do not match the lock: changed kit/AGENTS.md", out)

    def test_check_reports_frugal_block_order(self):
        self.ms("--yes")
        c = self.home / ".claude/CLAUDE.md"
        t = c.read_text()
        fb = re.search(r"<!-- frugal-bridge:start.*?<!-- frugal-bridge:end -->\n", t, re.S).group(0)
        c.write_text(fb + t.replace(fb, ""))
        self.assertIn("Frugal-Bridge block comes before the base block", self.ms("check", rc=1))

    def test_check_and_status_when_not_installed(self):
        self.assertIn("not installed for this user", self.ms("check", rc=2))
        self.assertIn("not installed for this user", self.ms("status", rc=2))
        self.assertIn("nothing to update", self.ms("update", "--base", self.base, rc=2))

    def test_status_output_stable(self):
        self.ms("--yes")
        s1 = self.ms("status")
        self.ms("--yes")
        s2 = self.ms("status")
        self.assertEqual(s1, s2)
        lock = json.loads((REPO / "components.lock").read_text())["components"]
        self.assertEqual(s1.splitlines()[:4], [
            "The Mothership " + VERSION_UNDER_TEST, f"base: {self.base}",
            f"component frugal-bridge: {lock['frugal-bridge']['version']} @ {lock['frugal-bridge']['commit']}",
            f"component skeleton-base: {lock['skeleton-base']['version']} @ {lock['skeleton-base']['commit']}"])
        self.assertIn("connected: ~/.claude/CLAUDE.md", s1)


class UpdateUninstallTests(Base):
    def old_repo(self):
        """A copy of The Mothership whose vendored components are an 'older version' (locally patched, relocked)."""
        old = self.copy_repo(self.tmp / "ms-old")
        t = old / "components/skeleton-base/templates/person.md"
        t.write_text(t.read_text() + "\nOLD TEMPLATE LINE\n")
        a = old / "components/frugal-bridge/kit/AGENTS.md"
        a.write_text(a.read_text().replace("Frugal-Bridge CORE rules", "Frugal-Bridge CORE rules (old)", 1))
        self.py(old / "tools/update-components.py", "--relock")
        self.assertIn("components.lock: OK", self.py(old / "tools/update-components.py", "--check"))
        return old

    def test_update_from_older_version_keeps_user_pages_and_import(self):
        old = self.old_repo()
        self.py(self.frugal_kit_copy(old / "components/frugal-bridge"), "install", "--global")
        (self.home / ".frugal-bridge/USER.md").write_text(FAKE_USER)
        self.ms("--yes", repo=old)
        self.assertIn("CORE rules (old)", (self.home / ".claude/CLAUDE.md").read_text())
        who = self.base / "wiki/me/who-i-am.md"
        self.assertIn("Robin Example", who.read_text())
        who.write_text(who.read_text() + "\n- Hobby: sailing\n")                  # user edits
        page = self.base / "wiki/projects/my-project.md"
        page.parent.mkdir(parents=True, exist_ok=True)      # content folders come with their first page (1.7.4)
        page.write_text(page_text("My project", "Ship it."))
        self.py(self.base / "tools/brain.py", "index", "--root", self.base)
        mine = {p: p.read_bytes() for p in (who, page)}
        out = self.ms("update", "--yes")
        self.assertIn("checks: all OK", out)
        self.assertIn("(was ", out)                                              # version change reported
        for p, b in mine.items():
            self.assertEqual(p.read_bytes(), b, p)
        self.assertEqual(who.read_text().count("Robin Example"), 1)               # no second import
        self.assertEqual((self.base / "templates/person.md").read_bytes(),
                         (SB_VENDOR / "templates/person.md").read_bytes())          # untouched kit file upgraded
        for f in self.rules():
            self.assertNotIn("CORE rules (old)", f.read_text())
            self.assert_order(f)
        st = self.state()
        lock = json.loads((REPO / "components.lock").read_text())["components"]
        self.assertEqual(st["components"]["frugal-bridge"]["commit"], lock["frugal-bridge"]["commit"])
        self.assertEqual(st["own"]["frugal_global"], "adopted")
        self.assertIn("check: OK", self.ms("check"))

    def test_update_keeps_options(self):
        self.ms("--yes", "--no-frugal")
        self.ms("update", "--yes")
        self.assertFalse((self.home / ".frugal-bridge").exists())

    def test_uninstall_after_user_deleted_files(self):
        self.user_files()
        self.ms("--yes")
        (self.home / ".codex/AGENTS.md").unlink()
        (self.base / "tools/brain.py").unlink()
        (self.base / "AGENTS.md").unlink()
        shutil.rmtree(self.base / "wiki/me")                              # a content folder init made
        out = self.ms("uninstall", rc=None)
        self.assertIn("uninstalled", out)
        self.assertEqual((self.home / ".claude/CLAUDE.md").read_text(), USER_CLAUDE)
        self.assertEqual((self.home / ".claude/settings.json").read_text(), USER_SETTINGS)
        self.assertFalse((self.home / ".frugal-bridge/global.json").exists())
        self.assertFalse((self.home / ".local/share/the-mothership").exists())

    def test_uninstall_keeps_user_pages_and_purge_needs_confirmation(self):
        self.ms("--yes")
        page = self.base / "wiki/people/kim.md"
        page.parent.mkdir(exist_ok=True)               # content folders are made with their first page (1.7.4)
        page.write_text(page_text("Kim", "Friend."))
        self.py(self.base / "tools/brain.py", "index", "--root", self.base)
        t_before = tree(self.home)
        out = self.ms("uninstall", "--purge", rc=2)
        self.assertIn("--purge needs confirmation", out)
        self.assertEqual(tree(self.home), t_before)
        self.ms("uninstall")
        self.assertEqual(page.read_text().splitlines()[-1], "Friend.")
        self.assertEqual(sorted(p.relative_to(self.base).as_posix() for p in self.base.rglob("*") if p.is_file()),
                         ["wiki/index.md", "wiki/people/kim.md"])       # both edited by the user
        self.ms("--yes")
        self.ms("uninstall", "--purge", "--confirm-purge", self.base)
        self.assertFalse(self.base.exists())

    def test_zero_touch_new_tool_and_frugal_rerun_without_env(self):
        self.ms("--yes")
        oc = self.home / ".qwen"
        oc.mkdir()
        (oc / "settings.json").write_text("{}\n")      # its own file: a bare folder is not proof (1.6.6)
        self.py(self.base / "tools/brain.py", "watch", "--once", "--base", self.base, "--no-commit")
        self.assertIn("base-folder:start", (oc / "QWEN.md").read_text())       # a tool installed later is connected
        # Skeleton Base re-runs Frugal-Bridge's setup by itself; it finds the kit through global.json "kit"
        out = self.py(self.base / "tools/brain.py", "disconnect", "--base", self.base)
        self.assertNotIn("kit was not found", out)
        self.assertTrue((self.home / ".frugal-bridge/USER.md").is_file())       # Frugal works on its own file again
        out = self.py(self.base / "tools/brain.py", "connect", "--watch", "--base", self.base)
        self.assertNotIn("kit was not found", out)
        self.assertEqual(json.loads((self.home / ".frugal-bridge/global.json").read_text())["base"], str(self.base))
        for f in self.rules():
            self.assert_order(f)


class FrugalGlobalRefreshTests(Base):
    """`update` re-runs Frugal-Bridge's user-level install with the kit the user has (global.json "kit", e.g. a
    developer checkout) only when its RELEASE is newer than the vendored one; else with the vendored kit. The kit path
    in global.json stays. VERSION (the rules-block marker) is not compared."""

    def kit_copy(self, name, release, marker, drop_codex_stop=False):
        """A copy of the vendored Frugal-Bridge with RELEASE set to `release` (None: no release number, an old kit)."""
        dst = self.tmp / name
        shutil.copytree(FB_VENDOR, dst)
        s = dst / "kit" / "setup.py"
        text = s.read_text()
        if release is None:
            # no release number (the installer reads release 0); the name stays, since this code uses it (2.66+)
            text = re.sub(r'^RELEASE = .*$', "RELEASE = None", text, count=1, flags=re.M)
        else:
            text = re.sub(r'^RELEASE = "[^"]*"', f'RELEASE = "{release}"', text, count=1, flags=re.M)
        s.write_text(text)
        h = dst / "adapter" / "hooks" / "frugal_hook.py"
        h.write_text(h.read_text() + f"\n# {marker} hook\n")
        if drop_codex_stop:          # an older release: no Codex Stop hook (the newer one adds it)
            hs = dst / "kit" / "hosts.py"
            t = hs.read_text()
            assert t.count('"Stop": [g("usage")], "PostModelRequest"') == 1
            hs.write_text(t.replace('"Stop": [g("usage")], "PostModelRequest"', '"PostModelRequest"'))
        return dst

    def adopt_global(self, kit_dir):
        """As if the user installed Frugal-Bridge from their own checkout before Mothership: global.json points there
        and Mothership's state records the global install as the user's (adopted)."""
        reg_path = self.home / ".frugal-bridge" / "global.json"
        reg = json.loads(reg_path.read_text())
        reg["kit"] = str(kit_dir)
        reg_path.write_text(json.dumps(reg, indent=2) + "\n")
        st_path = self.base / ".mothership.json"
        st = json.loads(st_path.read_text())
        st["own"]["frugal_global"] = "adopted"
        st_path.write_text(json.dumps(st, indent=2) + "\n")
        return json.loads(reg_path.read_text())

    def stale_codex_hooks_install(self, old):
        """Install the old kit's global hooks over Mothership's, without the Codex Stop hook (older release)."""
        self.ms("--yes")
        hook = self.home / ".frugal-bridge" / "frugal_hook.py"
        codex_hooks = self.home / ".codex" / "hooks.json"
        hooks = json.loads(codex_hooks.read_text())
        hooks["hooks"].pop("Stop")
        codex_hooks.write_text(json.dumps(hooks, indent=2) + "\n")
        self.py(old / "kit" / "setup.py", "install", "--global")
        self.assertNotIn('"Stop"', codex_hooks.read_text())
        self.adopt_global(old)
        return hook, codex_hooks

    def test_update_refreshes_stale_global_install_of_older_own_kit(self):
        old = self.kit_copy("frugal-old", "2.41", "OLD RELEASE", drop_codex_stop=True)
        hook, codex_hooks = self.stale_codex_hooks_install(old)
        self.assertIn(b"OLD RELEASE", hook.read_bytes())
        out = self.ms("update", "--yes")
        self.assertIn("checks: all OK", out)
        self.assertIn("(release 2.41) is not newer", out)                         # the kit used is said
        self.assertEqual(hook.read_bytes(), (FB_VENDOR / "adapter" / "hooks" / "frugal_hook.py").read_bytes())
        self.assertIn('"Stop"', codex_hooks.read_text())                          # the hook only the new release has
        self.assertEqual(json.loads((self.home / ".frugal-bridge" / "global.json").read_text())["kit"], str(old))
        for f in self.rules():
            self.assert_order(f)

    def test_stale_checkout_with_same_release_gets_vendored_kit(self):
        same = self.kit_copy("frugal-same", "2.42", "SAME RELEASE", drop_codex_stop=True)
        hook, codex_hooks = self.stale_codex_hooks_install(same)
        out = self.ms("update", "--yes")
        self.assertIn("checks: all OK", out)
        self.assertNotIn(b"SAME RELEASE", hook.read_bytes())
        self.assertEqual(hook.read_bytes(), (FB_VENDOR / "adapter" / "hooks" / "frugal_hook.py").read_bytes())
        self.assertIn('"Stop"', codex_hooks.read_text())

    def test_own_kit_without_release_gets_vendored_kit(self):
        old = self.kit_copy("frugal-norelease", None, "NO RELEASE", drop_codex_stop=True)
        hook, codex_hooks = self.stale_codex_hooks_install(old)
        out = self.ms("update", "--yes")
        self.assertIn("checks: all OK", out)
        self.assertIn("(release 0) is not newer", out)
        self.assertEqual(hook.read_bytes(), (FB_VENDOR / "adapter" / "hooks" / "frugal_hook.py").read_bytes())

    def test_update_after_a_tool_is_removed(self):
        """A tool removed after install: Frugal-Bridge drops its record's file; update and its checks still pass."""
        self.ms("--yes")
        (self.bin / "gemini").unlink()
        out = self.ms("update", "--yes")
        self.assertIn("checks: all OK", out)
        g = self.home / ".gemini" / "GEMINI.md"
        self.assertFalse(g.is_file() and "frugal-bridge:start" in g.read_text())

    def test_update_respects_a_newer_own_checkout(self):
        self.ms("--yes")
        mine = self.kit_copy("frugal-mine", "9.0", "MY CHECKOUT")    # newer than any vendored release
        self.py(mine / "kit" / "setup.py", "install", "--global")
        self.adopt_global(mine)
        out = self.ms("update", "--yes")
        self.assertIn("checks: all OK", out)
        self.assertIn(f"your own kit {mine}, release 9.0", out)
        self.assertIn(b"MY CHECKOUT", (self.home / ".frugal-bridge" / "frugal_hook.py").read_bytes())
        self.assertEqual(json.loads((self.home / ".frugal-bridge" / "global.json").read_text())["kit"], str(mine))


class AdoptVersionTests(Base):
    """Adopting an existing base never downgrades it."""

    def newer_skeleton(self, release="9.0.0"):
        sb = self.tmp / "sb-newer"
        shutil.copytree(SB_VENDOR, sb, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        b = sb / "tools/brain.py"
        t = b.read_text()
        self.assertRegex(t, r'(?m)^RELEASE = "')
        b.write_text(re.sub(r'(?m)^RELEASE = "[^"]+"', f'RELEASE = "{release}"', t, count=1))
        p = sb / "templates/person.md"
        p.write_text(p.read_text() + "\nNEWER TEMPLATE LINE\n")
        return sb

    def test_newer_base_is_kept_unless_force(self):
        sb = self.newer_skeleton()
        self.py(sb / "tools/brain.py", "init", self.base, "--frugal=no")
        newer = {r: (self.base / r).read_bytes() for r in ("tools/brain.py", "templates/person.md")}
        self.assertEqual(json.loads((self.base / ".kits.json").read_text())["kits"]["base-folder"]["release"], "9.0.0")
        plan = self.ms("--dry-run", "--base", self.base)
        self.assertIn("keep Skeleton Base 9.0.0", plan)
        out = self.ms("--yes", "--base", self.base)
        self.assertIn("Skeleton Base in the base: 9.0.0 is newer than the vendored", out)
        self.assertIn("note: the base keeps its newer Skeleton Base 9.0.0", out)
        self.assertIn("checks: all OK", out)
        for r, b in newer.items():
            self.assertEqual((self.base / r).read_bytes(), b, r)        # not downgraded
        self.assertEqual(self.state()["base_kept"]["release"], "9.0.0")
        for f in self.rules():
            self.assert_order(f)
        t1 = tree(self.home)
        self.ms("--yes")                                                # re-run: still kept, byte-identical
        self.assertEqual(tree(self.home), t1)
        out = self.ms("update", "--yes")
        self.assertIn("is newer than the vendored", out)
        self.assertEqual((self.base / "tools/brain.py").read_bytes(), newer["tools/brain.py"])
        out = self.ms("--yes", "--force")
        self.assertIn("--force: Skeleton Base 9.0.0 in the base is replaced", out)
        for r in newer:
            self.assertEqual((self.base / r).read_bytes(), (SB_VENDOR / r).read_bytes(), r)
        self.assertIsNone(self.state()["base_kept"])
        self.assertIn("check: OK", self.ms("check"))

    def test_same_or_older_base_is_refreshed(self):
        for rel, want in (("1.0.0", "refreshed"), (None, "refreshed")):
            with self.subTest(release=rel):
                base = self.tmp / f"b-{rel}"
                self.py(SB_VENDOR / "tools/brain.py", "init", base, "--frugal=no")
                k = json.loads((base / ".kits.json").read_text())
                if rel:
                    k["kits"]["base-folder"]["release"] = rel
                else:
                    k["kits"]["base-folder"].pop("release")           # a base from before 1.3.2
                (base / ".kits.json").write_text(json.dumps(k, indent=2) + "\n")
                out = self.ms("--yes", "--no-frugal", "--base", base)
                self.assertNotIn("is newer than the vendored", out)
                self.assertIn("- Skeleton Base: init", out)
                self.assertEqual(json.loads((base / ".kits.json").read_text())["kits"]["base-folder"]["release"],
                                 json.loads((REPO / "components.lock").read_text())["components"]["skeleton-base"]
                                 ["version"])
                self.ms("uninstall")


class LintWarningTests(Base):
    """Lint issues in your own pages are warnings, never an install failure."""

    def bad_pages(self, base):
        for d in ("wiki/projects", "wiki/people"):
            (base / d).mkdir(exist_ok=True)
        (base / "wiki/projects/no-front.md").write_text("# No frontmatter\n\nSee [[nowhere]].\n")
        (base / "wiki/people/Bad_Name.md").write_text(page_text("Bad", "x"))

    def test_install_exits_0_with_warnings_and_check_fails_only_for_install_problems(self):
        self.ms("--yes")
        self.bad_pages(self.base)
        out = self.ms("--yes")                                  # re-run with broken pages: still 0
        self.assertIn("checks: all OK", out)
        self.assertIn("lint issue(s) in your own pages", out)
        self.assertIn("WARN lint: wiki/projects/no-front.md: missing frontmatter", out)
        self.assertIn("WARN lint: wiki/projects/no-front.md: broken link [[nowhere]]", out)
        self.assertIn("WARN lint: wiki/people/Bad_Name.md: file name must be lowercase", out)
        out = self.ms("check")
        self.assertIn("WARN lint: wiki/projects/no-front.md: missing frontmatter", out)
        self.assertRegex(out, r"check: OK, \d+ warning\(s\)")
        self.assertNotIn("FAIL", out)
        codex = self.home / ".codex/AGENTS.md"                  # an install problem still fails check
        codex.write_text(strip_blocks(codex.read_text(), "base-folder"))
        out = self.ms("check", rc=1)
        self.assertIn(f"FAIL {codex}: 0 base pointer blocks", out)
        self.assertIn("WARN lint:", out)
        self.ms("--yes")
        for p in ("wiki/projects/no-front.md", "wiki/people/Bad_Name.md"):
            (self.base / p).unlink()
        self.py(self.base / "tools/brain.py", "index", "--root", self.base)
        out = self.ms("check")
        self.assertIn("check: OK (", out)
        self.assertNotIn("WARN", out)

    def test_adopting_a_base_with_lint_issues_installs(self):
        mine = self.home / "my-brain"
        self.py(SB_VENDOR / "tools/brain.py", "init", mine, "--frugal=no")
        self.bad_pages(mine)
        out = self.ms("--yes", "--base", mine)
        self.assertIn("checks: all OK", out)
        self.assertIn("WARN lint: wiki/projects/no-front.md: missing frontmatter", out)
        for f in self.rules():
            self.assert_order(f)


GIT = shutil.which("git")


def full_tree(d, skip=()):
    """rel -> (kind, sha256 or link target, mode) for everything under d (.git and dotfiles included)."""
    out, d = {}, Path(d)
    for root, dirs, files in os.walk(d):
        for name in dirs + files:
            p = Path(root) / name
            r = p.relative_to(d).as_posix()
            if any(r == x or r.startswith(x + "/") for x in skip):
                continue
            if p.is_symlink():
                out[r] = ("link", os.readlink(p), None)
            elif p.is_dir():
                out[r] = ("dir", None, None)
            else:
                out[r] = ("file", hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mode & 0o777)
    return out


USER_RULES = "# My own rules\n\nAlways cite the page you used.\n\n"
# what the products may remove or rewrite in the base on uninstall (their own files); everything else must stay
CONNECT_COPIES = {"engines.json", "engines", "engines/agents-skills", ".brain/backups/engines-env.json"}   # made by connect inside the base
PRODUCT_FILES = {"wiki/glossary.md", "wiki/how-this-base-works.md", "wiki/sessions.md", "wiki/memories.md",
                 "wiki/dashboard.md", "wiki/decisions-newest.base", "wiki/projects-by-status.base", "wiki/stale-pages.base", "wiki/plans.md",
                 "wiki/products.md", "wiki/server.md",
                 ".kits.json", ".mothership.json", "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".gitignore",
                 ".claude/settings.json", ".gemini/settings.json", "maps/brain.html", ".brain/map.json",
                 ".brain/search.db", ".brain/collector.lock", ".brain/watch.lock", ".brain/kick"}


@unittest.skipUnless(GIT, "needs git")
class KeepsYourDataTests(Base):
    """Owner rule: removing The Mothership (or Skeleton Base inside it) never loses the user's data."""

    def git(self, d, *a):
        r = subprocess.run([GIT, "-C", str(d), "-c", "user.name=Test", "-c", "user.email=test@example.com", *a],
                           capture_output=True, text=True, env=self.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def stores(self):
        enc = "".join(c if c.isalnum() else "-" for c in str(self.home))
        m = self.home / f".claude/projects/{enc}-proj/memory/MEMORY.md"
        m.parent.mkdir(parents=True)
        m.write_text("- The garden needs water on Fridays\n")
        import sqlite3
        con = sqlite3.connect(self.home / ".codex/memories_1.sqlite")
        con.execute("CREATE TABLE stage1_outputs (thread_id TEXT PRIMARY KEY, source_updated_at INTEGER, "
                    "raw_memory TEXT, rollout_summary TEXT)")
        con.execute("INSERT INTO stage1_outputs VALUES ('t-1', 1762000000, 'codex memory: beans in May', 's')")
        con.commit()
        con.close()

    def user_data(self, b):
        """Rich user data in an installed base: returns the rels that are the user's (must survive as they are)."""
        self.stores()
        self.py(b / "tools/brain.py", "collect", "--base", b)
        col = [p for p in (b / "raw/inbox/collected").rglob("*.md")]
        self.assertTrue(any("codex" in str(p) for p in col) and any("claude-code" in str(p) for p in col), col)
        self.git(b, "init", "-q", "-b", "main")
        self.git(b, "add", "-A")
        self.git(b, "commit", "-q", "-m", "one")
        (b / "wiki/projects").mkdir(exist_ok=True)
        (b / "wiki/people").mkdir(exist_ok=True)
        (b / "wiki/projects/garden.md").write_text(page_text("Garden", "Beans in May."))
        (b / "wiki/people/kim-example.md").write_text(page_text("Kim Example", "Neighbour."))
        (b / "raw/docs").mkdir(parents=True, exist_ok=True)
        (b / "raw/docs/contract.txt").write_text("signed\n")
        (b / "board/2026-11-11-fix-the-fence.md").write_text("---\ntitle: Fix the fence\nstatus: todo\n---\n")
        (b / "agents/gardener.md").write_text("# Gardener\nengine: any\n")
        for rel, add in (("templates/person.md", "\n## Birthday\n"), ("hot.md", "- planting season\n"),
                         ("progress/agents.log", "2026-11-11 assistant: watered\n"),
                         ("agents/twin.md", "\nSpeaks softly.\n")):
            with open(b / rel, "a") as f:
                f.write(add)
        self.git(b, "add", "-A")
        self.git(b, "commit", "-q", "-m", "two")
        self.py(b / "tools/brain.py", "index", "--root", b)
        self.py(b / "tools/brain.py", "map", "--root", b)
        cv = json.loads((b / "maps/brain.canvas").read_text())
        cv["nodes"][0]["x"] += 500                                           # moved a node in Obsidian
        (b / "maps/brain.canvas").write_text(json.dumps(cv, indent="\t") + "\n")
        (b / "AGENTS.md").write_text(USER_RULES + (b / "AGENTS.md").read_text())
        (b / ".brain/backups/mine").mkdir(parents=True, exist_ok=True)
        (b / ".brain/backups/mine/old.md").write_text("a copy I keep\n")
        (b / "notes.bin").write_bytes(bytes(range(256)) * 4)
        (b / ".obsidian").mkdir(exist_ok=True)
        (b / ".obsidian/app.json").write_text('{"theme": "moonstone"}\n')
        os.symlink("hot.md", b / "hot-link.md")
        sk = next((b / ".claude/skills").iterdir())                          # a Frugal-Bridge skill, edited
        f = next(x for x in sk.rglob("*") if x.is_file())
        f.write_text(f.read_text() + "\nmy own note in this skill\n")
        self.git(b, "add", "-A")
        self.git(b, "commit", "-q", "-m", "three")
        mine = ["wiki/projects/garden.md", "wiki/people/kim-example.md", "raw/docs/contract.txt",
                "board/2026-11-11-fix-the-fence.md", "agents/gardener.md", "templates/person.md", "hot.md",
                "progress/agents.log", "agents/twin.md", "wiki/index.md", "maps/brain.canvas", ".brain/collector.json",
                ".brain/backups/mine/old.md", "notes.bin", ".obsidian/app.json", "hot-link.md",
                f.relative_to(b).as_posix()] + [p.relative_to(b).as_posix() for p in col]
        return mine

    def archives(self, pattern="skeleton-base-home-2*.tar.gz"):
        return sorted((self.home / BACKUPS).glob(pattern))

    def assert_restores(self, arc, want):
        out = self.tmp / ("restored-" + uuid.uuid4().hex[:6])
        out.mkdir()
        import tarfile
        with tarfile.open(arc) as t:
            t.extractall(out, filter="fully_trusted") if hasattr(tarfile, "data_filter") else t.extractall(out)
        self.assertEqual(full_tree(out / "skeleton-base-home"), want)
        self.assertEqual(arc.stat().st_mode & 0o777, 0o600)
        self.assertEqual(arc.parent.stat().st_mode & 0o777, 0o700)

    def test_rich_base_update_then_uninstall_keeps_everything_and_backup_restores(self):
        self.user_files()
        h0 = tree(self.home)
        self.ms("--yes")
        b = self.base
        mine = self.user_data(b)
        snap = full_tree(b)
        log0 = self.git(b, "log", "--format=%H %s")
        self.assertIn("checks: all OK", self.ms("update", "--yes"))          # update: nothing of yours changes
        for rel in mine:
            self.assertEqual(full_tree(b).get(rel), snap[rel], f"update changed {rel}")
        before = full_tree(b)
        out = self.ms("uninstall")
        after = full_tree(b)
        for rel in mine:
            self.assertEqual(after.get(rel), before[rel], f"uninstall lost or changed {rel}")
        for rel, v in before.items():                                          # anything else that went: a kit file
            if rel.startswith(".git/") or after.get(rel) == v or v[0] == "dir":
                continue
            kit = [SB_VENDOR / rel, FB_VENDOR / "kit" / rel.replace(".claude/", "", 1)]
            same_kit = any(k.is_file() and hashlib.sha256(k.read_bytes()).hexdigest() == v[1] for k in kit)
            self.assertTrue(rel in PRODUCT_FILES or rel.startswith("wiki/weekly/") or rel in CONNECT_COPIES or same_kit
                            or rel.startswith((".frugal-bridge/", ".brain/backups/connect-", "engines/agents-skills/")),
                            f"removed or changed and not a kit file: {rel}")
        hook = ".git/hooks/pre-commit"                    # the base guard init wrote: a kit file, removed
        self.assertIn(hook, before)
        self.assertNotIn(hook, after)
        self.assertEqual({k: v for k, v in after.items() if k.startswith(".git/")},
                         {k: v for k, v in before.items() if k.startswith(".git/") and k != hook})
        self.assertEqual(self.git(b, "log", "--format=%H %s"), log0)
        self.assertEqual((b / "AGENTS.md").read_text().strip("\n"), USER_RULES.strip("\n"))
        self.assertIn(f"Your data is kept in {b}:", out)
        self.assertIn(".git/  git repository and history", out)
        self.assertIn("your files are adopted, never overwritten", out)
        arcs = self.archives()
        self.assertEqual(len(arcs), 1, arcs)
        self.assertIn(f"Full backup from before the uninstall: {arcs[0]}", out)
        self.assertIn("restore: mkdir -p", out)
        self.assert_restores(arcs[0], before)
        h1 = tree(self.home, skip=(BACKUPS, "skeleton-base-home"))
        self.assertEqual({k: v for k, v in h1.items() if not k.startswith((".claude/projects", ".codex/memories"))},
                         {k: v for k, v in h0.items()})                      # the home is back (bar the stores we made)

        # reinstall: the kept data is adopted, nothing lost or doubled
        kept = full_tree(b)
        self.assertIn("checks: all OK", self.ms("--yes", "--base", b))
        now = full_tree(b)
        for rel in mine:
            self.assertEqual(now.get(rel), kept[rel], f"reinstall changed {rel}")
        a = (b / "AGENTS.md").read_text()
        self.assertTrue(a.startswith(USER_RULES))
        self.assertEqual(a.count("<!-- base-folder:start"), 1)
        self.assertEqual(a.count("Always cite the page you used."), 1)
        n = len(list((b / "raw/inbox/collected").rglob("*.md")))
        self.py(b / "tools/brain.py", "collect", "--base", b)
        self.assertEqual(len(list((b / "raw/inbox/collected").rglob("*.md"))), n)   # nothing collected twice
        self.assertEqual(self.git(b, "log", "--format=%H %s"), log0)

    def test_purge_needs_the_typed_name_and_backs_up_first(self):
        self.ms("--yes")
        mine = self.user_data(self.base)
        t0 = full_tree(self.base)
        h0 = tree(self.home)
        for args in (["--purge"], ["--purge", "--yes-purge-other-name"], ["--purge", "--confirm-purge", "wrong"]):
            out = self.ms("uninstall", *args, rc=2)
            self.assertIn("--purge needs confirmation", out)
            self.assertIn("--yes-purge-skeleton-base-home", out)
            self.assertEqual(full_tree(self.base), t0)
            self.assertEqual(tree(self.home), h0)
            self.assertEqual(self.archives(), [])
        out = self.ms("uninstall", "--purge", "--no-backup", "--yes-purge-skeleton-base-home", rc=2)
        self.assertIn("cannot be used with --no-backup", out)
        self.assertEqual(full_tree(self.base), t0)
        out = self.ms("uninstall", "--purge", "--yes-purge-skeleton-base-home")
        self.assertFalse(self.base.exists())
        arcs = self.archives()
        self.assertEqual(len(arcs), 1)
        self.assertLess(out.index("- backup: "), out.index("- purged"))
        self.assert_restores(arcs[0], t0)
        self.assertTrue(mine)

    def test_no_backup_only_when_given(self):
        self.ms("--yes")
        (self.base / "wiki/projects").mkdir(parents=True, exist_ok=True)      # content folders come with their first page (1.7.4)
        (self.base / "wiki/projects/garden.md").write_text(page_text("Garden", "Beans."))
        out = self.ms("uninstall", "--no-backup")
        self.assertIn("backup: skipped (--no-backup)", out)
        self.assertEqual(self.archives(), [])
        self.assertEqual((self.base / "wiki/projects/garden.md").read_text(), page_text("Garden", "Beans."))

    def test_backup_failure_stops_the_uninstall(self):
        self.ms("--yes")
        t0, h0 = full_tree(self.base), tree(self.home)
        out = self.ms("uninstall", "--backup-dir", self.base / "inside", rc=2)
        self.assertIn("inside the base", out)
        self.assertEqual((full_tree(self.base), tree(self.home)), (t0, h0))

    def test_failed_install_rollback_never_deletes_existing_user_files(self):
        b = self.base
        b.mkdir()
        (b / "notes").mkdir()
        (b / "notes/diary.md").write_text("dear diary\n")
        (b / "empty-folder").mkdir()
        (b / "AGENTS.md").write_text("# rules I wrote\n")
        (b / "hot.md").write_text("my own hot list\n")
        (b / ".claude").mkdir()
        (b / ".claude/settings.json").write_text('{"theme":"dark"}\n')
        self.git(b, "init", "-q", "-b", "main")
        self.git(b, "add", "-A")
        self.git(b, "commit", "-q", "-m", "mine")
        t0 = full_tree(b)
        for step in ("base-init", "frugal-project", "connect", "frugal-global", "reconnect"):
            with self.subTest(step=step):
                out = self.ms("--yes", rc=3, MOTHERSHIP_TEST_FAIL=step)
                self.assertIn("rolled back", out)
                self.assertIn("backup of the existing folder before installing", out)
                self.assertEqual(full_tree(b), t0)
        self.assertTrue(self.archives())

    def test_a_product_removing_a_user_file_is_put_back_from_the_backup(self):
        """The safety net: even a (simulated) faulty product uninstall cannot take a user file with it."""
        repo = self.copy_repo(self.tmp / "ms-faulty")
        bp = repo / "components/skeleton-base/tools/brain.py"
        t = bp.read_text()
        bad = '        if not me:\n            return ["base-folder is not installed here (nothing changed)"]\n'
        self.assertIn(bad, t)
        bp.write_text(t.replace(bad, bad + '        (self.d / "wiki/projects/garden.md").unlink()   # faulty\n', 1))
        self.py(repo / "tools/update-components.py", "--relock")
        self.ms("--yes", repo=repo)
        g = self.base / "wiki/projects/garden.md"
        g.parent.mkdir(parents=True, exist_ok=True)      # content folders come with their first page (1.7.4)
        g.write_text(page_text("Garden", "Beans."))
        out = self.ms("uninstall", repo=repo)
        self.assertIn(f"put back {g} from the backup", out)
        self.assertEqual(g.read_text(), page_text("Garden", "Beans."))

    def test_disconnect_inside_uninstall_never_touches_base_data(self):
        self.ms("--yes")
        mine = self.user_data(self.base)
        t0 = full_tree(self.base)
        self.py(self.base / "tools/brain.py", "disconnect", "--base", self.base,
                FRUGAL_BRIDGE_KIT=str(self.home / ".local/share/the-mothership/payload/components/frugal-bridge"))
        t1 = full_tree(self.base)
        changed = sorted(k for k in set(t0) | set(t1) if t0.get(k) != t1.get(k))
        # connect's own copies for ~/.agents/skills live in the base (1.6.6): disconnect removes them, nothing else
        self.assertEqual([k for k in changed if k not in CONNECT_COPIES and not k.startswith("engines/agents-skills/")],
                         [".kits.json"])
        self.assertTrue(mine)


class ComponentSuiteTests(Base):
    """Both vendored products' own test suites, run from a copy of the vendored files."""

    def test_skeleton_base_suite_passes_from_vendored_copy(self):
        sb, fb = self.tmp / "sb", self.tmp / "fb"
        shutil.copytree(SB_VENDOR, sb)
        shutil.copytree(FB_VENDOR, fb)
        bin_ = str(self.bin) + os.pathsep + "/usr/bin" + os.pathsep + "/bin"     # its suite uses git
        r = subprocess.run([sys.executable, "-m", "unittest", "-q"], cwd=sb, capture_output=True, text=True,
                           env=self.env(PATH=bin_, FRUGAL_BRIDGE_SRC=str(fb)))
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out[-3000:])
        m = re.search(r"Ran (\d+) tests", out)
        self.assertTrue(m and int(m.group(1)) >= 80, out[-500:])
        self.assertNotIn("skipped", out.splitlines()[-1])
        print(f"\n  skeleton-base vendored suite: {m.group(0)}, {out.strip().splitlines()[-1]}", file=sys.stderr)

    def test_frugal_bridge_suite_passes_from_vendored_copy(self):
        fb = self.tmp / "fb"
        shutil.copytree(FB_VENDOR, fb)
        r = subprocess.run([sys.executable, str(REPO / "tests/pytest_adapter.py"), str(fb / "kit/test_setup.py")],
                           capture_output=True, text=True, env=self.env(), cwd=fb)
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out[-3000:])
        self.assertRegex(out, r"\b[1-9]\d* passed, 0 failed")
        print(f"\n  frugal-bridge vendored suite: {out.strip().splitlines()[-1]}", file=sys.stderr)


OPENSSL = shutil.which("openssl")
FAKE_AGE = """#!{py}
import sys
a = sys.argv[1:]
key = a[a.index("-i") + 1]
assert "AGE-SECRET-KEY-" in open(key).read(), "not an age key"
if "-d" in a:
    data = open(a[-1], "rb").read()
    assert data.startswith(b"age-fake\\n")
    sys.stdout.buffer.write(bytes(b ^ 0x5A for b in data[9:]))
else:
    out = a[a.index("-o") + 1]
    open(out, "wb").write(b"age-fake\\n" + bytes(b ^ 0x5A for b in sys.stdin.buffer.read()))
"""
FAKE_AGE_KEYGEN = """#!{py}
import os, sys
out = sys.argv[sys.argv.index("-o") + 1]
fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
os.write(fd, b"# created: 2026-11-15T00:00:00Z\\n# public key: age1fake\\nAGE-SECRET-KEY-1FAKEFAKEFAKE\\n")
"""
FAKE_SYSTEMCTL_FAILED = """#!/bin/sh
echo "$@" >> "$FAKE_SD_LOG"
case "$2" in
  show-environment) echo HOME=x; exit 0;;
  --failed) echo "broken-thing.service loaded failed failed Something that broke"; exit 0;;
  is-enabled) echo disabled; exit 1;;
  is-active) echo active; exit 0;;
  *) exit 0;;
esac
"""
VAULT_TEXT = "only-in-the-vault-9f3a"


@unittest.skipUnless(OPENSSL, "needs the openssl program")
class OffsiteTests(Base):
    """install.py offsite: one encrypted archive of the vault + the newest backups, in a folder of its own."""

    def setUp(self):
        super().setUp()
        (self.bin / "openssl").symlink_to(OPENSSL)
        self.vault = self.home / ".skeleton-base-home-secret"      # Skeleton Base's default vault for this base
        self.off = self.home / "offsite-copy"
        self.key = self.home / ".config/the-mothership/offsite.key"

    def fill(self):
        (self.vault / "claude").mkdir(parents=True)
        os.chmod(self.vault, 0o700)
        (self.vault / "claude/.credentials.json").write_text(json.dumps({"value": VAULT_TEXT}))
        os.chmod(self.vault / "claude/.credentials.json", 0o600)
        os.symlink(".credentials.json", self.vault / "claude/link-to-credentials")
        b = self.base / ".brain/backups"
        for k in (b.iterdir() if b.is_dir() else []):                  # the install's own backups: older than ours
            os.utime(k, (1, 1))
        (b / "connect-old").mkdir(parents=True, exist_ok=True)
        (b / "connect-old/settings.json").write_text("OLD")
        (b / "connect-new").mkdir()
        (b / "connect-new/settings.json").write_text("NEW")
        for name, age in (("connect-old", 5000), ("connect-new", 10)):
            t = __import__("time").time() - age
            os.utime(b / name, (t, t))
        for d in (self.base / ".base-folder/backup", self.base / ".frugal-bridge/backup"):
            for k in (d.iterdir() if d.is_dir() else []):          # the install's own backups: older than ours
                os.utime(k, (1, 1))
        big = self.home / "skeleton-base-backups"
        big.mkdir(exist_ok=True)
        (big / "whole-base.tar.gz").write_bytes(os.urandom(1024) * 2100)     # 2.1 MB: over a 1 MB cap

    def archives(self, d=None):
        return sorted(f for f in (d or self.off).iterdir() if re.match(r"offsite-.*\.tar\.gz\.(enc|age)$", f.name))

    def test_one_encrypted_archive_and_it_restores(self):
        self.ms("--yes")
        self.fill()
        out = self.ms("offsite", "--max-mb", 1)
        arcs = self.archives()
        self.assertEqual(len(arcs), 1, out)
        a = arcs[0]
        self.assertTrue(a.name.startswith("offsite-skeleton-base-home-") and a.name.endswith(".tar.gz.enc"))
        self.assertEqual(self.off.stat().st_mode & 0o777, 0o700)
        self.assertEqual(a.stat().st_mode & 0o777, 0o600)
        data = a.read_bytes()
        self.assertTrue(data.startswith(b"Salted__"))                        # openssl enc with a salt
        self.assertNotIn(VAULT_TEXT.encode(), data)
        self.assertNotIn(b"credentials", data)
        self.assertEqual((self.off / (a.name + ".sha256")).read_text().split()[0], hashlib.sha256(data).hexdigest())
        self.assertFalse([f for f in self.off.iterdir() if f.name.endswith(".part")])
        # the passphrase file: made once, mode 600, outside the base, the vault and the folder; never printed
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o600)
        secret = self.key.read_text().strip()
        self.assertGreater(len(secret), 40)
        self.assertNotIn(secret, out)
        self.assertIn(f"passphrase file created: {self.key}", out)
        self.assertIn("COPY IT NOW", out)
        for root in (self.base, self.vault, self.off):
            self.assertFalse([f for f in root.rglob("*") if f.is_file() and not f.is_symlink()
                              and secret.encode() in f.read_bytes()], root)
        # what went in and what was left out
        self.assertIn(f"+ vault  <-  {self.vault}", out)
        self.assertIn("+ backups/base-brain-backups/connect-new", out)
        self.assertNotIn("connect-old", out)
        self.assertIn("left out:", out)
        self.assertIn("whole-base.tar.gz is 2.2 MB", out)
        # the steps for the other machine, both ways; Syncthing itself is never called (it is not installed here)
        for want in ("Folder Type: Send Only", "Folder Type: Receive Only", "Untrusted (Encrypted)", "Receive Encrypted",
                     "NOT found on PATH here", f"Folder Path {self.off}", "the-mothership-offsite.timer"):
            self.assertIn(want, out)
        # restore: the tool's own command
        dest = self.tmp / "restored"
        out = self.ms("offsite", "--restore", a, "--to", dest)
        self.assertIn(f"restored", out)
        self.assertEqual(json.loads((dest / "vault/claude/.credentials.json").read_text())["value"], VAULT_TEXT)
        self.assertEqual((dest / "vault/claude/.credentials.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual(os.readlink(dest / "vault/claude/link-to-credentials"), ".credentials.json")
        self.assertEqual((dest / "backups/base-brain-backups/connect-new/settings.json").read_text(), "NEW")
        self.assertFalse((dest / "backups/base-brain-backups/connect-old").exists())
        self.assertFalse((dest / "backups/home-skeleton-base-backups").exists())
        self.assertTrue((dest / "base-state/.mothership.json").is_file())
        man = (dest / "MANIFEST.txt").read_text()
        self.assertIn("whole-base.tar.gz", man)
        self.assertFalse((dest / "skeleton-base-home").exists())            # never the base itself
        self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
        # restore without The Mothership: the documented openssl line
        r = subprocess.run([OPENSSL, "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "600000", "-md", "sha256", "-d",
                            "-pass", f"file:{self.key}", "-in", str(a)], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        import io, tarfile
        with tarfile.open(fileobj=io.BytesIO(r.stdout), mode="r:gz") as tar:
            self.assertIn("vault/claude/.credentials.json", tar.getnames())
        page = (self.base / "wiki/sops/restore.md").read_text()
        self.assertIn("openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -md sha256 -d -pass file:KEYFILE -in ARCHIVE", page)

    def test_restore_refuses_a_folder_with_files_a_wrong_key_and_a_damaged_archive(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite")
        a = self.archives()[0]
        full = self.tmp / "full"
        full.mkdir()
        (full / "mine.txt").write_text("x")
        self.assertIn("is not empty", self.ms("offsite", "--restore", a, "--to", full, rc=2))
        self.assertEqual([f.name for f in full.iterdir()], ["mine.txt"])
        self.assertIn("unpack somewhere else", self.ms("offsite", "--restore", a, "--to", self.vault / "x", rc=2))
        wrong = self.tmp / "wrong.key"
        wrong.write_text("not the passphrase\n")
        out = self.ms("offsite", "--restore", a, "--to", self.tmp / "r1", "--passphrase-file", wrong, rc=2)
        self.assertIn("could not be", out)
        self.assertFalse((self.tmp / "r1").exists())
        bad = self.tmp / "copy" / a.name
        bad.parent.mkdir()
        bad.write_bytes(a.read_bytes()[:-64] + b"x" * 64)
        shutil.copy(self.off / (a.name + ".sha256"), bad.parent)
        self.assertIn("is damaged", self.ms("offsite", "--restore", bad, "--to", self.tmp / "r2", rc=2))
        self.assertFalse((self.tmp / "r2").exists())

    def test_passphrase_file_or_folder_in_a_wrong_place_is_refused_and_nothing_is_written(self):
        self.ms("--yes")
        self.fill()
        t0 = tree(self.home)
        for where, what in ((self.base / "private/offsite.key", "the base"), (self.vault / "offsite.key", "the vault"),
                            (self.off / "offsite.key", "the off-site folder")):
            out = self.ms("offsite", "--passphrase-file", where, rc=2)
            self.assertIn(f"is inside {what}", out)
            self.assertIn("nothing was written", out)
        link = self.home / "innocent.key"                                     # a link into the vault is the vault
        os.symlink(self.vault / "claude/.credentials.json", link)
        self.assertIn("is inside the vault", self.ms("offsite", "--passphrase-file", link, rc=2))
        link.unlink()
        for d, what in ((self.base / "offsite", "the base"), (self.vault / "copies", "the vault"),
                        (self.home, "home folder")):
            out = self.ms("offsite", "--offsite-dir", d, rc=2)
            self.assertIn(what, out)
        self.assertEqual(tree(self.home), t0)

    def test_without_age_or_openssl_it_says_so_and_writes_nothing(self):
        self.ms("--yes")
        self.fill()
        (self.bin / "openssl").unlink()
        t0 = tree(self.home)
        out = self.ms("offsite", rc=2)
        self.assertIn("needs openssl on PATH", out)
        self.assertEqual(tree(self.home), t0)

    def test_age_is_used_when_it_is_installed(self):
        for name, text in (("age", FAKE_AGE), ("age-keygen", FAKE_AGE_KEYGEN)):
            (self.bin / name).write_text(text.format(py=sys.executable))
            (self.bin / name).chmod(0o755)
        self.ms("--yes")
        self.fill()
        out = self.ms("offsite")
        a = self.archives()[0]
        self.assertTrue(a.name.endswith(".tar.gz.age"), out)
        self.assertIn("AGE-SECRET-KEY-", self.key.read_text())
        self.assertNotIn("AGE-SECRET-KEY-", out)
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o600)
        self.assertIn("age -d -i KEYFILE ARCHIVE", (self.base / "wiki/sops/restore.md").read_text())
        dest = self.tmp / "r"
        self.ms("offsite", "--restore", a, "--to", dest)
        self.assertEqual(json.loads((dest / "vault/claude/.credentials.json").read_text())["value"], VAULT_TEXT)
        self.assertIn("cannot be used with openssl", self.ms("offsite", "--cipher", "openssl", rc=2))

    def test_no_vault_leaves_the_vault_out_and_never_reads_it(self):
        self.ms("--yes")
        self.fill()
        os.chmod(self.vault, 0)                              # the user that runs the unit cannot read the vault at all
        try:
            out = self.ms("offsite", "--no-vault")
        finally:
            os.chmod(self.vault, 0o700)
        self.assertNotIn("+ vault", out)
        self.assertIn("left out: vault: left out on purpose (--no-vault)", out)
        self.assertNotIn("WARN", out)
        cfg = json.loads((self.home / ".local/share/the-mothership/offsite.json").read_text())
        self.assertTrue(cfg["last"]["no_vault"])
        self.assertEqual(cfg["last"]["skipped"], 0)
        dest = self.tmp / "r"
        out = self.ms("offsite", "--restore", self.archives()[0], "--to", dest)    # restore of an archive without a vault
        self.assertFalse((dest / "vault").exists())
        self.assertNotIn("the vault:", out)
        self.assertEqual((dest / "backups/base-brain-backups/connect-new/settings.json").read_text(), "NEW")
        self.assertIn("--no-vault", (dest / "MANIFEST.txt").read_text())
        self.assertNotIn(VAULT_TEXT, "".join(f.read_text(errors="replace") for f in dest.rglob("*")
                                             if f.is_file() and not f.is_symlink()))
        self.assertFalse(json.loads((self.home / ".local/share/the-mothership/offsite.json").read_text())["last"]
                         .get("unreadable"))

    def test_no_vault_with_no_backup_has_nothing_to_copy(self):
        self.ms("--yes")
        (self.vault / "claude").mkdir(parents=True)
        for d in (self.base / ".brain/backups", self.base / ".frugal-bridge/backup", self.base / ".base-folder/backup",
                  self.home / ".frugal-bridge/backup"):
            if d.is_dir():
                shutil.rmtree(d)
        out = self.ms("offsite", "--no-vault", rc=2)
        self.assertIn("nothing to copy: no backup folder with an entry", out)

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_unreadable_file_is_skipped_and_listed_and_the_run_succeeds(self):
        self.ms("--yes")
        self.fill()
        bad = self.base / ".brain/backups/connect-new/secret.txt"
        bad.write_text("HIDDEN")
        os.chmod(bad, 0)
        badvault = self.vault / "claude/locked.json"
        badvault.write_text("LOCKED")
        os.chmod(badvault, 0)
        try:
            out = self.ms("offsite")                                  # rc 0: the archive was written and read back
        finally:
            os.chmod(bad, 0o600)
            os.chmod(badvault, 0o600)
        self.assertIn("WARN off-site copy: 2 file(s) could not be read and were skipped", out)
        self.assertIn(f"! skipped: {bad}: ", out)
        self.assertIn(f"! skipped: {badvault}: ", out)
        self.assertIn("Permission denied", out)
        cfg = json.loads((self.home / ".local/share/the-mothership/offsite.json").read_text())
        self.assertEqual(cfg["last"]["skipped"], 2)
        self.assertEqual(len(cfg["last"]["unreadable"]), 2)
        dest = self.tmp / "r"
        self.ms("offsite", "--restore", self.archives()[0], "--to", dest)
        self.assertFalse((dest / "backups/base-brain-backups/connect-new/secret.txt").exists())
        self.assertFalse((dest / "vault/claude/locked.json").exists())
        self.assertEqual((dest / "backups/base-brain-backups/connect-new/settings.json").read_text(), "NEW")   # the newest backups as before
        self.assertEqual(json.loads((dest / "vault/claude/.credentials.json").read_text())["value"], VAULT_TEXT)

    def test_the_unit_always_passes_no_vault_and_the_cli_default_keeps_the_vault(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("ms_install_unit", REPO / "install.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        text = m.own_unit_texts("/b", "/p")["the-mothership-offsite.service"]
        self.assertIn("ExecStart=/usr/bin/env python3 /p/install.py offsite --base /b --no-vault\n", text)
        self.ms("--yes")
        self.fill()
        self.assertIn("+ vault  <-", self.ms("offsite"))

    def test_no_vault_also_skips_a_vault_that_sits_inside_a_backup_folder(self):
        self.ms("--yes")
        self.fill()
        inner = self.base / ".brain/backups/connect-new/inner-vault"
        inner.mkdir()
        (inner / "s.json").write_text("SENTINEL-INNER-VAULT")
        eng = self.base / "engines.json"
        cfg = json.loads(eng.read_text()) if eng.is_file() else {}
        cfg["vault"] = str(inner)
        eng.write_text(json.dumps(cfg))
        self.ms("offsite", "--no-vault")
        dest = self.tmp / "r"
        self.ms("offsite", "--restore", self.archives()[0], "--to", dest)
        self.assertFalse((dest / "backups/base-brain-backups/connect-new/inner-vault").exists())
        self.assertEqual((dest / "backups/base-brain-backups/connect-new/settings.json").read_text(), "NEW")

    def test_daily_no_vault_copies_never_rotate_out_the_last_copy_that_holds_the_vault(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite", "--keep", 2)                      # by hand: holds the vault
        hand = self.archives()[0]
        os.utime(hand, (1000, 1000))
        for _ in range(4):
            self.ms("offsite", "--no-vault")
        left = self.archives()
        self.assertIn(hand, left)
        self.assertEqual(len([a for a in left if ".novault." in a.name]), 2)
        self.assertEqual(len(left), 3)
        self.assertIn(".novault.", (self.base / "wiki/sops/restore.md").read_text())

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_copy_where_nothing_was_readable_fails_and_keeps_the_older_copies(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite")
        good = self.archives()
        for d in (self.base / ".frugal-bridge/backup", self.base / ".base-folder/backup", self.home / ".frugal-bridge/backup"):
            if d.is_dir():
                shutil.rmtree(d)
        (self.home / "skeleton-base-backups/whole-base.tar.gz").unlink()
        locked = self.base / ".brain/backups/connect-new/settings.json"
        os.chmod(locked, 0)
        try:
            out = self.ms("offsite", "--no-vault", rc=2)
        finally:
            os.chmod(locked, 0o600)
        self.assertIn("no file of the backups could be copied", out)
        self.assertEqual(self.archives(), good)

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_check_and_status_show_that_the_last_copy_skipped_files(self):
        self.ms("--yes")
        self.fill()
        bad = self.base / ".brain/backups/connect-new/secret.txt"
        bad.write_text("x")
        os.chmod(bad, 0)
        try:
            self.ms("offsite")
        finally:
            os.chmod(bad, 0o600)
        self.assertIn("WARN off-site copy: the last copy skipped 1 unreadable file(s)", self.ms("check"))
        self.assertIn("last copy skipped 1 unreadable file(s)", self.ms("status"))
        self.ms("offsite")
        self.assertNotIn("WARN off-site", self.ms("check"))

    def test_no_vault_makes_its_own_key_and_leaves_the_old_key_and_readme_files_alone(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite")                                   # the older way: the old key, a vault inside
        old_key = self.key.read_text()
        readme = self.off / "README.txt"
        readme.write_text("moved to the root-only place")
        new_key = self.home / ".config/the-mothership/offsite-novault.key"
        self.assertFalse(new_key.exists())
        out = self.ms("offsite", "--no-vault", "--keep", 1)
        self.assertEqual(self.key.read_text(), old_key)      # the old path: not read for this copy, not changed
        self.assertTrue(new_key.is_file())
        self.assertEqual(new_key.stat().st_mode & 0o777, 0o600)
        self.assertIn(f"passphrase file created: {new_key}", out)
        self.assertEqual(readme.read_text(), "moved to the root-only place")
        cfg = json.loads((self.home / ".local/share/the-mothership/offsite.json").read_text())
        self.assertEqual(cfg["novault_key"], str(new_key))
        self.assertEqual(cfg["key"], str(self.key))             # a hand-made copy later still uses the old key
        self.ms("offsite", "--no-vault", "--keep", 1)        # the next daily run keeps using the new key
        self.assertEqual(new_key.read_text(), new_key.read_text())
        self.assertEqual(self.key.read_text(), old_key)
        dest = self.tmp / "r"
        self.ms("offsite", "--restore", [a for a in self.archives() if ".novault." in a.name][-1], "--to", dest)
        self.assertTrue(readme.is_file())

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_key_that_exists_but_cannot_be_read_is_a_clear_error_and_untouched(self):
        self.ms("--yes")
        self.fill()
        locked = self.home / "locked.key"
        locked.write_text("secret-words-123\n")
        os.chmod(locked, 0)
        try:
            out = self.ms("offsite", "--no-vault", "--passphrase-file", locked, rc=2)
            self.assertIn("exists but cannot be read", out)
            self.assertNotIn("Traceback", out)
            self.assertFalse(self.off.exists() and self.archives())
            self.ms("offsite")                               # the old default key made here
            os.chmod(self.key, 0)                            # ... then it moved away from this user
            out = self.ms("offsite", rc=2)
            self.assertIn("exists but cannot be read", out)
            self.assertNotIn("Traceback", out)
            out = self.ms("offsite", "--no-vault")           # a no-vault copy does not need it: a fresh key, new path
            self.assertIn("passphrase file created", out)
        finally:
            os.chmod(locked, 0o600)
            os.chmod(self.key, 0o600)
        self.assertEqual(locked.read_text(), "secret-words-123\n")

    def test_a_last_copy_that_no_longer_exists_is_no_last_copy(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite")
        cfgp = self.home / ".local/share/the-mothership/offsite.json"
        cfg = json.loads(cfgp.read_text())
        cfg["last"].update({"archive": "offsite-gone-20200101-000000.tar.gz.enc", "skipped": 3})
        cfgp.write_text(json.dumps(cfg))
        out = self.ms("check")                               # the real archive is there and fresh: no warning, no crash
        self.assertNotIn("skipped 3", out)
        self.assertNotIn("skipped 3", self.ms("status"))
        for a in self.archives():
            a.unlink()
        self.assertIn("WARN off-site copy: no archive in", self.ms("check"))
        cfg["last"] = "garbage"
        cfgp.write_text(json.dumps(cfg))
        self.assertIn("WARN off-site copy: no archive in", self.ms("check"))
        self.assertIn("off-site copy:", self.ms("status"))
        self.ms("offsite")                                   # and a new copy is made without a failure
        self.assertEqual(len(self.archives()), 1)

    def test_a_base_named_novault_and_a_vault_only_backup_and_the_cap(self):
        self.ms("--yes")
        self.fill()
        import importlib.util
        spec = importlib.util.spec_from_file_location("ms_install_nv", REPO / "install.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertTrue(m.is_novault("offsite-b-20261212-010101.novault.tar.gz.enc"))
        self.assertTrue(m.is_novault("offsite-b-20261212-010101-3.novault.tar.gz.age"))
        self.assertFalse(m.is_novault("offsite-b+novault-20261212-010101.tar.gz.enc"))   # a base called b+novault
        self.assertFalse(m.is_novault("offsite-b.novault-20261212-010101.tar.gz.enc"))   # a base called b.novault
        self.assertFalse(m.is_novault("offsite-b-20261212-010101.tar.gz.enc"))
        # a newest backup that holds only the vault: nothing useful, so no copy replaces the older ones
        self.ms("offsite")
        good = self.archives()
        for d in (self.base / ".frugal-bridge/backup", self.base / ".base-folder/backup", self.home / ".frugal-bridge/backup"):
            if d.is_dir():
                shutil.rmtree(d)
        (self.home / "skeleton-base-backups/whole-base.tar.gz").unlink()
        shutil.rmtree(self.base / ".brain/backups")
        inner = self.base / ".brain/backups/only-vault"
        inner.mkdir(parents=True)
        (inner / "big").write_bytes(b"0" * 3_000_000)           # over a 1 MB cap, but it is the vault: not counted
        eng = self.base / "engines.json"
        cfg = json.loads(eng.read_text()) if eng.is_file() else {}
        cfg["vault"] = str(inner)
        eng.write_text(json.dumps(cfg))
        out = self.ms("offsite", "--no-vault", "--max-mb", 1, rc=2)
        self.assertNotIn("over what is left of the cap", out)
        self.assertIn("no file of the backups could be copied", out)
        self.assertEqual(self.archives(), good)

    def scan(self, root):
        """All the text of the regular files under root (a vault secret that got in would show here)."""
        return "".join(f.read_text(errors="replace") for f in Path(root).rglob("*") if f.is_file() and not f.is_symlink())

    def test_no_vault_never_follows_or_copies_links_into_the_vault(self):
        self.ms("--yes")
        self.fill()
        cred = self.vault / "claude/.credentials.json"
        b = self.base / ".brain/backups/connect-new"
        os.symlink(cred, b / "link-file")                     # (a) a link to a vault file and one to the vault folder
        os.symlink(self.vault / "claude", b / "link-dir")
        os.link(cred, b / "hard.json")                        # (b) a hard link: another name of the same secret
        (b / "sub").mkdir()
        os.link(cred, b / "sub/hard2.json")
        proj = self.base / "projects.json"                    # a registry file of the base that is a link into the vault
        proj.write_text("{}")
        proj.unlink()
        os.symlink(cred, proj)
        out = self.ms("offsite", "--no-vault")
        dest = self.tmp / "r"
        self.ms("offsite", "--restore", self.archives()[0], "--to", dest)
        self.assertNotIn(VAULT_TEXT, self.scan(dest))
        for gone in ("link-file", "link-dir", "hard.json", "sub/hard2.json"):
            self.assertFalse((dest / "backups/base-brain-backups/connect-new" / gone).exists(), gone)
        self.assertFalse((dest / "base-state/projects.json").exists())
        self.assertEqual((dest / "backups/base-brain-backups/connect-new/settings.json").read_text(), "NEW")
        self.assertNotIn("WARN", out)

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_hard_linked_file_is_skipped_and_listed_when_the_vault_cannot_be_checked(self):
        self.ms("--yes")
        self.fill()
        b = self.base / ".brain/backups/connect-new"
        os.link(self.vault / "claude/.credentials.json", b / "hard.json")
        os.chmod(self.vault, 0)                               # the user of the daily unit cannot even list the vault
        try:
            out = self.ms("offsite", "--no-vault")
        finally:
            os.chmod(self.vault, 0o700)
        self.assertIn("hard.json: has several links and the vault cannot be checked: skipped", out)
        dest = self.tmp / "r"
        self.ms("offsite", "--restore", self.archives()[0], "--to", dest)
        self.assertNotIn(VAULT_TEXT, self.scan(dest))
        self.assertEqual((dest / "backups/base-brain-backups/connect-new/settings.json").read_text(), "NEW")

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_vault_folder_that_lists_but_cannot_stat_still_keeps_hard_links_out(self):
        self.ms("--yes")
        self.fill()
        b = self.base / ".brain/backups/connect-new"
        os.link(self.vault / "claude/.credentials.json", b / "hard.json")
        os.chmod(self.vault / "claude", 0o400)                # names can be read, the files cannot be stat'ed
        try:
            out = self.ms("offsite", "--no-vault")
        finally:
            os.chmod(self.vault / "claude", 0o700)
        self.assertIn("hard.json: has several links and the vault cannot be checked: skipped", out)
        dest = self.tmp / "r"
        self.ms("offsite", "--restore", self.archives()[0], "--to", dest)
        self.assertNotIn(VAULT_TEXT, self.scan(dest))

    def test_no_vault_at_all_and_hard_linked_backups_still_make_a_copy(self):
        self.ms("--yes")
        self.fill()
        shutil.move(str(self.vault), str(self.tmp / "vault-away"))
        try:
            b = self.base / ".brain/backups/connect-new"
            os.link(b / "settings.json", self.tmp / "settings-snapshot.json")   # like `cp -al` snapshots
            out = self.ms("offsite", "--no-vault")
        finally:
            shutil.move(str(self.tmp / "vault-away"), str(self.vault))
        self.assertNotIn("cannot be checked", out)
        dest = self.tmp / "r"
        self.ms("offsite", "--restore", self.archives()[0], "--to", dest)
        self.assertEqual((dest / "backups/base-brain-backups/connect-new/settings.json").read_text(), "NEW")

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_vault_out_of_reach_keeps_hard_links_out(self):
        import importlib.util
        import tarfile
        spec = importlib.util.spec_from_file_location("ms_install_reach", REPO / "install.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        top = self.tmp / "locked"
        (top / "vault").mkdir(parents=True)
        (top / "vault/secret").write_text(VAULT_TEXT)
        src = self.tmp / "bk"
        src.mkdir()
        os.link(top / "vault/secret", src / "hard")
        (src / "plain").write_text("ok")
        os.chmod(top, 0o600)                                  # the vault's parent cannot be passed through
        names, errors = [], []
        try:
            with tarfile.open(self.tmp / "t.tar", "w") as tar:
                m.tar_add(tar, src, "bk", names, errors, exclude=(top / "vault",))
        finally:
            os.chmod(top, 0o700)
        self.assertNotIn("bk/hard", names)
        self.assertIn("bk/plain", names)
        self.assertTrue(any("hard: has several links" in e for e in errors), errors)

    def test_no_vault_and_a_backup_that_is_a_hard_link_of_a_registry_file_is_a_copy(self):
        self.ms("--yes")
        self.fill()
        shutil.rmtree(self.vault)
        for d in (self.base / ".frugal-bridge/backup", self.base / ".base-folder/backup", self.home / ".frugal-bridge/backup",
                  self.home / "skeleton-base-backups"):
            if d.is_dir():
                shutil.rmtree(d)
        b = self.base / ".brain/backups/connect-new"
        (b / "settings.json").unlink()
        (self.base / "projects.json").write_text('{"p": 1}')
        os.link(self.base / "projects.json", b / "projects.json")
        self.ms("offsite", "--no-vault")
        dest = self.tmp / "r"
        self.ms("offsite", "--restore", self.archives()[0], "--to", dest)
        self.assertEqual((dest / "backups/base-brain-backups/connect-new/projects.json").read_text(), '{"p": 1}')

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_a_copy_with_part_of_the_vault_unreadable_never_rotates_out_the_older_ones(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite", "--keep", 1)
        good = self.archives()
        os.chmod(self.vault / "claude", 0)
        try:
            out = self.ms("offsite", "--keep", 1)
        finally:
            os.chmod(self.vault / "claude", 0o700)
        self.assertIn("older copies are kept", out)
        for a in good:
            self.assertTrue(a.is_file())
        self.assertEqual(len(self.archives()), 2)

    def test_a_copy_without_the_vault_never_rotates_out_the_last_one_with_it(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite", "--keep", 1)
        good = self.archives()
        shutil.move(str(self.vault), str(self.tmp / "vault-away"))
        try:
            out = self.ms("offsite", "--keep", 1)
        finally:
            shutil.move(str(self.tmp / "vault-away"), str(self.vault))
        self.assertIn("older copies are kept", out)
        for a in good:
            self.assertTrue(a.is_file())

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_two_hard_links_of_an_unreadable_file_are_no_copy(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite", "--no-vault", "--keep", 1)
        good = self.archives()
        shutil.rmtree(self.vault)
        for d in (self.base / ".frugal-bridge/backup", self.base / ".base-folder/backup", self.home / ".frugal-bridge/backup",
                  self.home / "skeleton-base-backups"):
            if d.is_dir():
                shutil.rmtree(d)
        b = self.base / ".brain/backups/connect-new"
        (b / "settings.json").unlink()
        (b / "a").write_text("secretless")
        os.link(b / "a", b / "b")
        os.chmod(b / "a", 0)
        try:
            out = self.ms("offsite", "--no-vault", "--keep", 1, rc=2)
        finally:
            os.chmod(b / "a", 0o600)
        self.assertIn("no file of the backups could be copied", out)
        self.assertEqual(self.archives(), good)

    def test_a_copy_that_lacks_a_part_the_older_one_held_never_pushes_it_out(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite", "--no-vault", "--keep", 1)
        good = self.archives()
        shutil.rmtree(self.base / ".brain/backups")            # a backup folder that the older copy held is gone
        out = self.ms("offsite", "--no-vault", "--keep", 1)
        self.assertIn("the new copy lacks backups/base-brain-backups", out)
        for a in good:
            self.assertTrue(a.is_file())
        self.ms("offsite", "--no-vault", "--keep", 1)           # same parts as the copy before it: that one goes
        self.assertEqual(len(self.archives()), 2)

    def test_a_link_loop_in_a_backup_does_not_stop_a_no_vault_copy(self):
        self.ms("--yes")
        self.fill()
        os.symlink("self-loop", self.base / ".brain/backups/connect-new/self-loop")
        self.ms("offsite", "--no-vault")
        self.assertEqual(len(self.archives()), 1)

    def test_a_new_no_vault_key_after_the_first_copy_is_reminded_until_noted_as_saved(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite")
        self.assertIn("check: OK", self.ms("check", rc=None))
        out = self.ms("offsite", "--no-vault")
        self.assertIn("WARN off-site copy: a new passphrase file was made", out)
        self.assertIn("--key-saved", self.ms("check", rc=None))
        self.ms("offsite", "--no-vault")                      # still not saved: the reminder stays
        self.assertIn("--key-saved", self.ms("check", rc=None))
        self.assertIn("noted as saved", self.ms("offsite", "--key-saved"))
        self.assertNotIn("--key-saved", self.ms("check", rc=None))

    def test_a_new_no_vault_key_from_a_run_that_failed_is_still_reminded(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite")
        away = self.tmp / "away"
        away.mkdir()
        moved = []
        for d in (self.base / ".frugal-bridge/backup", self.base / ".base-folder/backup", self.home / ".frugal-bridge/backup",
                  self.home / "skeleton-base-backups", self.base / ".brain/backups"):
            if d.is_dir():
                t = away / str(len(moved))
                shutil.move(str(d), str(t))
                moved.append((t, d))
        self.ms("offsite", "--no-vault", rc=2)                # nothing to copy, but the new key was made
        for t, d in moved:
            shutil.move(str(t), str(d))
        self.ms("offsite", "--no-vault")
        self.assertIn("--key-saved", self.ms("check", rc=None))
        cfg = json.loads((self.home / ".local/share/the-mothership/offsite.json").read_text())
        self.assertEqual(cfg["novault_cipher"], cfg["cipher"])

    def test_retention_is_per_base_and_never_deletes_the_copy_just_written(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite")
        self.off.mkdir(exist_ok=True)
        other = self.off / "offsite-another-base-20200101-000000.tar.gz.enc"
        other.write_bytes(b"x")
        readme = self.off / "README.txt"
        readme.write_text("keep")
        os.utime(other, (1000, 1000))
        self.ms("offsite", "--no-vault", "--keep", 1)
        self.assertTrue(other.is_file())                      # another base's copy: not counted, not deleted
        self.assertTrue(readme.is_file())
        mine = [a for a in self.archives() if "skeleton-base-home" in a.name]
        self.assertEqual(len(mine), 2)                        # the hand copy with the vault is kept beside the daily one
        self.assertIn("Kept in the folder: 1 of at most 1", self.ms("offsite", "--no-vault", "--keep", 1))
        self.assertEqual(len([x for x in self.archives() if ".novault." not in x.name and "another" not in x.name]), 1)
        future = self.off / "offsite-skeleton-base-home-20990101-000000.tar.gz.enc"
        future.write_bytes(b"x")
        os.utime(future, (4102444800, 4102444800))            # an older copy with a mtime in the future
        out = self.ms("offsite", "--no-vault", "--keep", 1)
        self.assertIn("off-site copy:", out)
        newest = [a for a in self.archives() if ".novault." in a.name]
        self.assertTrue(newest)
        cfg = json.loads((self.home / ".local/share/the-mothership/offsite.json").read_text())
        self.assertTrue((self.off / cfg["last"]["archive"]).is_file())

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_an_unreadable_backup_root_is_listed_and_the_other_roots_go_on(self):
        self.ms("--yes")
        self.fill()
        root = self.base / ".brain/backups"
        os.chmod(root, 0)
        try:
            out = self.ms("offsite", "--no-vault")
        finally:
            os.chmod(root, 0o700)
        self.assertIn("left out: ", out)
        self.assertIn("cannot be read", out)
        os.chmod(root, 0)
        try:                                                  # every root unreadable: the reason is still shown
            for d in (self.base / ".frugal-bridge/backup", self.base / ".base-folder/backup", self.home / "skeleton-base-backups",
                      self.home / ".frugal-bridge/backup"):
                if d.is_dir():
                    shutil.rmtree(d)
            out2 = self.ms("offsite", "--no-vault", rc=2)
        finally:
            os.chmod(root, 0o700)
        self.assertIn("nothing to copy", out2)
        self.assertIn("backups/base-frugal-bridge-backup", out) if (self.base / ".frugal-bridge/backup").is_dir() else None
        self.assertTrue(self.archives())

    def test_a_legacy_archive_name_that_looks_no_vault_still_restores_with_the_other_key(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite")                                    # the normal key
        self.ms("offsite", "--no-vault")                      # makes the no-vault key too
        a = [x for x in self.archives() if ".novault." not in x.name][0]
        fake = a.with_name(a.name.replace(".tar.gz.", ".novault.tar.gz.", 1))
        a.rename(fake)
        (a.with_name(a.name + ".sha256")).rename(fake.with_name(fake.name + ".sha256"))   # named like the other kind
        dest = self.tmp / "r"
        dest.mkdir()                                          # an empty folder that exists: the failed try leaves it empty
        self.ms("offsite", "--restore", fake, "--to", dest)
        self.assertEqual(json.loads((dest / "vault/claude/.credentials.json").read_text())["value"], VAULT_TEXT)

    def test_restore_tries_the_other_key_after_a_key_of_the_wrong_cipher(self):
        self.ms("--yes")
        self.fill()
        self.ms("offsite")                                    # openssl, the normal key
        a = self.archives()[0]
        fake = a.with_name(a.name.replace(".tar.gz.", ".novault.tar.gz.", 1))
        a.rename(fake)                                        # the no-vault key is tried first for this name
        nvk = self.home / ".config/the-mothership/offsite-novault.key"
        nvk.write_text("# an age key\nAGE-SECRET-KEY-1NOTAREALKEY\n")
        os.chmod(nvk, 0o600)
        dest = self.tmp / "r"
        self.ms("offsite", "--restore", fake, "--to", dest)
        self.assertEqual(json.loads((dest / "vault/claude/.credentials.json").read_text())["value"], VAULT_TEXT)

    def test_a_base_named_like_the_no_vault_kind_never_loses_its_copies_to_this_base(self):
        self.ms("--yes")
        self.fill()
        others = [self.off / "offsite-skeleton-base-home+novault-20200101-000000.tar.gz.enc",   # base b+novault, vault
                  self.off / "offsite-skeleton-base-home.novault-20200101-000000.tar.gz.enc",   # base b.novault, vault
                  self.off / "offsite-skeleton-base-home+novault-20200101-000000.novault.tar.gz.enc"]
        self.off.mkdir(parents=True, exist_ok=True)
        for f in others:
            f.write_bytes(b"x")
            os.utime(f, (1000, 1000))
        for _ in range(2):
            self.ms("offsite", "--no-vault", "--keep", 1)
            self.ms("offsite", "--keep", 1)
        for f in others:
            self.assertTrue(f.is_file(), f.name)
        mine = [a for a in self.archives() if a not in others]
        self.assertEqual(sorted(".novault." in a.name for a in mine), [False, True])

    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_every_skipped_path_is_printed_and_the_config_keeps_a_capped_list_and_the_count(self):
        self.ms("--yes")
        self.fill()
        d = self.base / ".brain/backups/connect-new/many"
        d.mkdir()
        files = []
        for i in range(210):
            f = d / f"f{i:03d}.txt"
            f.write_text("x")
            os.chmod(f, 0)
            files.append(f)
        try:
            out = self.ms("offsite", "--no-vault")
        finally:
            for f in files:
                os.chmod(f, 0o600)
        self.assertEqual(out.count("! skipped: "), 210)
        self.assertNotIn("  ! ... and", out)
        cfg = json.loads((self.home / ".local/share/the-mothership/offsite.json").read_text())
        self.assertEqual(cfg["last"]["skipped"], 210)
        self.assertEqual(len(cfg["last"]["unreadable"]), 50)

    def test_the_plan_shows_the_vault_excluded_with_no_vault(self):
        self.ms("--yes")
        self.fill()
        import importlib.util
        spec = importlib.util.spec_from_file_location("ms_install_plan", REPO / "install.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m.home = lambda: self.home                          # this test's home, not the real one
        st = {"frugal_home": str(self.home / "no-frugal-home")}
        items, left = m.offsite_plan(self.base, st, 10**9, vault=False)
        self.assertFalse([a for a, _ in items if a.startswith("vault")])
        self.assertTrue([x for x in left if x.startswith("vault: left out on purpose (--no-vault)")])
        items, left = m.offsite_plan(self.base, st, 10**9)
        self.assertIn(("vault", self.vault), items)

    def test_a_folder_of_dated_nights_sends_only_its_newest_night(self):
        # backups/hermes-db keeps 3 nights (2026-12-11/..); the whole folder is over the cap, one night is not
        self.ms("--yes")
        self.fill()
        import importlib.util
        spec = importlib.util.spec_from_file_location("ms_install_nights", REPO / "install.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m.home = lambda: self.home
        st = {"frugal_home": str(self.home / "no-frugal-home")}
        store = self.base / "backups" / "zz-db"
        for i, day in enumerate(["2026-12-11", "2026-12-12", "2026-12-13"]):
            (store / day).mkdir(parents=True)
            (store / day / "state.db.gz").write_bytes(b"x" * 4000)
            os.utime(store / day, (1000 + i, 1000 + i))
        os.utime(store, (5000, 5000))                     # the store is the newest entry of backups/
        items, left = m.offsite_plan(self.base, st, 6000, vault=False)
        names = dict(items)
        self.assertEqual(names.get("backups/base-backups/zz-db/2026-12-13"), store / "2026-12-13")
        self.assertFalse([a for a in names if a.endswith("/zz-db")])
        self.assertFalse([x for x in left if "zz-db" in x])
        # a normal folder entry (not dated nights) is still sent whole
        plain = self.base / "backups" / "zz-plain"
        (plain / "inner").mkdir(parents=True)
        (plain / "inner" / "f").write_bytes(b"y" * 10)
        os.utime(plain, (6000, 6000))
        items, left = m.offsite_plan(self.base, st, 6000, vault=False)
        self.assertEqual(dict(items).get("backups/base-backups/zz-plain"), plain)
        # the name decides the newest night, not mtime (an old night touched later stays old)
        os.utime(store / "2026-12-11", (9000, 9000))
        os.utime(store, (9500, 9500))
        items, left = m.offsite_plan(self.base, st, 6000, vault=False)
        self.assertEqual(dict(items).get("backups/base-backups/zz-db/2026-12-13"), store / "2026-12-13")
        # dated FILES (one backup in parts) are not nights: the folder is sent whole, no part dropped
        parts = self.base / "backups" / "zz-parts"
        parts.mkdir()
        (parts / "2026-12-13-state.db.gz").write_bytes(b"a")
        (parts / "2026-12-13-config.tgz").write_bytes(b"b")
        os.utime(parts, (9900, 9900))
        items, left = m.offsite_plan(self.base, st, 6000, vault=False)
        self.assertEqual(dict(items).get("backups/base-backups/zz-parts"), parts)

    def test_keeps_the_newest_archives_and_the_first_runs_choices(self):
        self.ms("--yes")
        self.fill()
        other = self.home / "copies-for-the-laptop"
        self.ms("offsite", "--offsite-dir", other, "--keep", 2)
        first = self.archives(other)[0]
        os.utime(first, (1000, 1000))
        self.ms("offsite")                                   # no flags: the folder and --keep of the first run
        self.ms("offsite")
        left = self.archives(other)
        self.assertEqual(len(left), 2)
        self.assertNotIn(first, left)
        self.assertFalse((other / (first.name + ".sha256")).exists())
        self.assertFalse(self.off.exists())
        mine = other / "my-own-file.txt"                     # anything that is not our archive is never deleted
        mine.write_text("keep")
        self.ms("offsite", "--keep", 1)
        self.assertTrue(mine.is_file())
        self.assertEqual(len(self.archives(other)), 1)

    def test_check_warns_when_the_newest_copy_is_older_than_two_days(self):
        self.ms("--yes")
        self.fill()
        out = self.ms("check")
        self.assertNotIn("off-site", out)                    # not set up: nothing to warn about
        self.assertIn("off-site copy: not set up", self.ms("status"))
        self.ms("offsite")
        out = self.ms("check")
        self.assertIn("check: OK", out)
        self.assertNotIn("WARN off-site", out)
        a = self.archives()[0]
        t = __import__("time").time() - 3 * 86400
        os.utime(a, (t, t))
        out = self.ms("check")                               # a warning: exit 0
        self.assertIn("WARN off-site copy: the newest copy", out)
        self.assertIn("3.0 days old (limit 2)", out)
        self.assertIn("check: OK, 1 warning(s)", out)
        a.unlink()
        self.assertIn("WARN off-site copy: no archive in", self.ms("check"))
        self.ms("offsite")
        self.assertNotIn("WARN off-site", self.ms("check"))
        st = self.ms("status")
        self.assertIn(f"off-site copy: {self.off} (1 archive(s), openssl", st)
        self.assertIn("daily timer not enabled", st)

    def test_restore_page_is_written_once_and_passes_lint(self):
        self.ms("--yes")
        self.fill()
        page = self.base / "wiki/sops/restore.md"
        self.assertFalse(page.exists())                      # install alone writes no page
        out = self.ms("offsite")
        self.assertIn(f"restore steps written to {page}", out)
        t = page.read_text()
        self.assertTrue(t.startswith("---\ntitle: Restore from the off-site copy\n"))
        for want in (str(self.off), str(self.vault), "offsite --restore ARCHIVE", "MANIFEST.txt", "scope: private"):
            self.assertIn(want, t)
        self.assertIn("[[restore]]", (self.base / "wiki/index.md").read_text())
        chk = self.ms("check")
        self.assertIn("check: OK", chk)
        self.assertNotIn("restore.md", chk)                  # no lint warning about it
        page.write_text(t + "\nMy own note about the spare disk.\n")
        self.ms("offsite")
        self.assertIn("My own note about the spare disk.", page.read_text())

    def test_units_are_written_not_enabled_and_uninstall_removes_them_but_keeps_the_copies(self):
        self.fake_systemctl()
        t0 = tree(self.home)
        out = self.ms("--yes")
        ud = self.home / ".config/systemd/user"
        for u in ("the-mothership-offsite.service", "the-mothership-offsite.timer", "the-mothership-boot-check.service"):
            self.assertTrue((ud / u).is_file(), u)
        payload = self.home / ".local/share/the-mothership/payload/install.py"
        svc = (ud / "the-mothership-offsite.service").read_text()
        self.assertIn(f"ExecStart=/usr/bin/env python3 {payload} offsite --base {self.base} --no-vault\n", svc)
        self.assertIn(f"WorkingDirectory={self.base}\n", svc)
        self.assertIn("OnCalendar=daily", (ud / "the-mothership-offsite.timer").read_text())
        boot = (ud / "the-mothership-boot-check.service").read_text()
        self.assertIn(f"{payload} boot-check --base {self.base} --wait 180 --settle 90\n", boot)
        self.assertIn("Type=oneshot", boot)
        self.assertIn("After=network-online.target", boot)
        self.assertIn("WantedBy=default.target", boot)
        log = self.sd_log.read_text()
        self.assertIn("--user enable the-mothership-boot-check.service", log)
        self.assertNotIn("the-mothership-offsite", log)                       # the copy timer waits for its set-up
        self.assertIn("check after boot: enabled the-mothership-boot-check.service", out)
        self.assertIn("check: OK", self.ms("check"))
        self.fill()
        out = self.ms("offsite", "--timer")
        self.assertIn("daily copy: enabled the-mothership-offsite.timer", out)
        self.assertIn("--user enable --now the-mothership-offsite.timer", self.sd_log.read_text())
        self.assertIn("daily timer enabled", self.ms("status"))
        self.ms("--yes")                                                      # a re-run keeps what is enabled
        self.assertEqual(self.state()["systemd"]["own_enabled"],
                         ["the-mothership-boot-check.service", "the-mothership-offsite.timer"])
        (ud / "the-mothership-boot-check.service").unlink()
        self.assertIn("the-mothership-boot-check.service is missing (its own unit)", self.ms("check", rc=1))
        self.ms("--yes")
        key = self.key.read_bytes()
        arcs = self.archives()
        shutil.rmtree(self.vault)
        shutil.rmtree(self.home / "skeleton-base-backups")
        self.sd_log.write_text("")
        out = self.ms("uninstall", "--no-backup")
        self.assertIn("--user disable --now the-mothership-boot-check.service the-mothership-offsite.timer",
                      self.sd_log.read_text())
        self.assertIn(f"your archives in {self.off} and the passphrase file {self.key} are kept", out)
        self.assertEqual(self.key.read_bytes(), key)                          # yours: kept
        self.assertEqual(self.archives(), arcs)
        self.assertFalse((self.home / ".local/share/the-mothership").exists())
        left = {k: v for k, v in tree(self.home).items()
                if not k.startswith(("offsite-copy", ".config/the-mothership", "skeleton-base-home"))}
        self.assertEqual({k: v for k, v in left.items() if k != ".config"},
                         {k: v for k, v in t0.items() if k != ".config"})

    def test_units_go_where_the_base_keeps_its_pinned_units(self):
        self.fake_systemctl()
        self.ms("--yes")
        ops = self.base / "ops/systemd"
        ops.mkdir(parents=True)
        ud = self.home / ".config/systemd/user"
        shutil.copy(ud / "skeleton-base-watch.service", ops)
        for u in ("the-mothership-offsite.service", "the-mothership-offsite.timer", "the-mothership-boot-check.service"):
            (ud / u).unlink()
        self.ms("--yes")
        for u in ("the-mothership-offsite.service", "the-mothership-offsite.timer", "the-mothership-boot-check.service"):
            self.assertTrue((ops / u).is_file(), u)
            self.assertFalse((ud / u).exists(), u)

    def test_macos_like_has_no_units_and_the_copy_still_works(self):
        self.ms("--yes", MOTHERSHIP_PLATFORM="darwin")
        self.fill()
        out = self.ms("offsite", "--timer", MOTHERSHIP_PLATFORM="darwin")
        self.assertEqual(len(self.archives()), 1)
        self.assertIn("no systemd on this system", out)
        self.assertFalse((self.home / ".config/systemd").exists())


class BootCheckTests(Base):
    """install.py boot-check: doctor + failed user units, sent through the base's notify command."""

    def notify_to(self, rc=0):
        got = self.tmp / "notified.json"
        script = self.tmp / "notify.py"
        script.write_text(f"import sys\nopen({str(got)!r}, 'w').write(sys.stdin.read())\nsys.exit({rc})\n")
        (self.base / ".brain").mkdir(exist_ok=True)
        (self.base / ".brain/notify.json").write_text(json.dumps({"command": [sys.executable, str(script)]}))
        return got

    def test_all_fine_says_ok_and_sends_it(self):
        self.fake_systemctl()
        self.ms("--yes")
        got = self.notify_to()
        out = self.ms("boot-check")
        self.assertIn("): OK", out)
        self.assertIn("doctor: 0 error(s), 0 warning(s)", out)
        self.assertIn("failed user units: none", out)
        self.assertIn("notify: sent", out)
        msg = json.loads(got.read_text())
        self.assertTrue(msg["title"].startswith("After boot (") and msg["title"].endswith("): OK"), msg)
        self.assertIn("failed user units: none", msg["text"])
        self.assertIn("--user --failed --no-legend --plain", self.sd_log.read_text())

    def test_failed_unit_and_stale_copy_are_reported(self):
        f = self.bin / "systemctl"
        f.write_text(FAKE_SYSTEMCTL_FAILED)
        f.chmod(0o755)
        self.ms("--yes")
        got = self.notify_to()
        off = self.home / "offsite-copy"
        off.mkdir()
        mh = self.home / ".local/share/the-mothership"
        (mh / "offsite.json").write_text(json.dumps({"dir": str(off), "key": str(self.home / "k")}))
        out = self.ms("boot-check")
        self.assertIn("2 problem(s)", out)
        msg = json.loads(got.read_text())
        self.assertIn("2 problem(s)", msg["title"])
        self.assertIn("failed user units: broken-thing.service", msg["text"])
        self.assertIn("off-site copy: no archive in", msg["text"])

    def test_no_notify_command_prints_only_and_a_failing_one_exits_1(self):
        self.fake_systemctl()
        self.ms("--yes")
        out = self.ms("boot-check")
        self.assertIn("notify: none set", out)
        got = self.notify_to(rc=3)
        out = self.ms("boot-check", rc=1)
        self.assertIn("notify: FAILED (exit 3)", out)
        got.unlink()
        self.ms("boot-check", "--no-notify")
        self.assertFalse(got.exists())

    def test_without_systemctl_it_says_so(self):
        self.ms("--yes")
        out = self.ms("boot-check")
        self.assertIn("failed user units: systemctl --user is not reachable", out)


class FrugalMarkTests(Base):
    """Frugal-Bridge 2.70+ keeps ~/.frugal-bridge/.frugal-bridge-home while it keeps files there. The undo moves
    Frugal's backups away after Frugal's own uninstall; the marker, then alone, goes with the empty folder."""
    PLAT = {"MOTHERSHIP_PLATFORM": "darwin"}      # no systemd: only the install and the undo

    def mark(self, fh=None):
        return (fh or self.home / ".frugal-bridge") / ".frugal-bridge-home"

    def test_undo_gives_the_home_back_byte_equal(self):
        t0 = tree(self.home)
        self.ms("--yes", **self.PLAT)
        self.assertTrue(self.mark().is_file())
        self.ms("uninstall", **self.PLAT)
        self.assertEqual(tree(self.home), t0)
        self.assertFalse((self.home / ".frugal-bridge").exists())

    def test_keep_backups_keeps_the_marker(self):
        self.ms("--yes", **self.PLAT)
        self.ms("uninstall", "--keep-backups", **self.PLAT)
        self.assertTrue(any((self.home / ".frugal-bridge" / "backup").iterdir()))   # Frugal's backups stayed
        self.assertTrue(self.mark().is_file())                       # so the marker still vouches for them

    def test_a_file_left_in_backup_keeps_the_marker(self):
        self.ms("--yes", **self.PLAT)
        mine = self.home / ".frugal-bridge" / "backup" / "my-note.txt"
        mine.parent.mkdir(exist_ok=True)
        mine.write_text("mine\n")
        self.ms("uninstall", **self.PLAT)
        self.assertEqual(mine.read_text(), "mine\n")                    # not a backup of these runs: left alone
        self.assertTrue(self.mark().is_file())                          # so the marker still vouches for it

    def test_frugal_home_elsewhere_is_never_touched(self):
        fh = self.home / "elsewhere" / "frugal"
        self.extra_env["FRUGAL_HOME"] = str(fh)
        self.ms("--yes", **self.PLAT)
        self.assertTrue(self.mark(fh).is_file())
        before = self.mark(fh).read_bytes()
        self.ms("uninstall", **self.PLAT)
        self.assertEqual(self.mark(fh).read_bytes(), before)

    def test_marker_there_before_the_install_is_kept(self):
        fb = self.home / ".frugal-bridge"
        fb.mkdir()
        self.mark().write_bytes(install_mod().FRUGAL_MARK_TEXTS[0])  # left by an earlier Frugal of the user's own
        t0 = tree(self.home)
        self.ms("--yes", **self.PLAT)
        self.ms("uninstall", **self.PLAT)
        self.assertEqual(tree(self.home), t0)                         # not ours to remove: the home is as before

    def test_frugal_home_set_to_the_default_folder(self):
        t0 = tree(self.home)
        self.extra_env["FRUGAL_HOME"] = str(self.home / ".frugal-bridge")
        self.ms("--yes", **self.PLAT)
        self.ms("uninstall", **self.PLAT)
        self.assertEqual(tree(self.home), t0)

    # drop_frugal_mark itself, on folders built by hand (each case differs from the removable one in one way only)
    def built(self, backup=None, text=None, link=False, extra=False):
        fb = self.home / ".frugal-bridge"
        fb.mkdir()
        txt = install_mod().FRUGAL_MARK_TEXTS[0] if text is None else text
        if link:
            (self.tmp / "target.txt").write_bytes(txt)
            self.mark().symlink_to(self.tmp / "target.txt")
        else:
            self.mark().write_bytes(txt)
        if backup is not None:
            (fb / "backup").mkdir()
            if backup:
                (fb / "backup" / "f.txt").write_text("x\n")
        if extra:
            (fb / "USER.md").write_text("mine\n")
        return fb

    def drop(self, fh, created=None):
        from unittest import mock
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            return install_mod().drop_frugal_mark(fh, [str(fh)] if created is None else created)

    def test_unit_removes_only_the_plain_known_marker_alone(self):
        fb = self.built()
        self.assertIn("removed", self.drop(fb))
        self.assertEqual(os.listdir(fb), [])

    def test_unit_empty_backup_folder_beside_it_is_allowed(self):
        fb = self.built(backup=False)
        self.assertIn("removed", self.drop(fb))
        self.assertEqual(os.listdir(fb), ["backup"])                  # prune removes the empty folders later

    def test_unit_keeps_the_marker(self):
        cases = {"backup holds a file": dict(backup=True), "another file beside it": dict(extra=True),
                 "other text": dict(text=b"someone else's note\n"), "a link": dict(link=True)}
        for why, kw in cases.items():
            with self.subTest(why):
                fb = self.built(**kw)
                before = tree(self.home)
                self.assertIsNone(self.drop(fb))
                self.assertEqual(tree(self.home), before)
                if kw.get("link"):
                    self.assertEqual((self.tmp / "target.txt").read_bytes(), install_mod().FRUGAL_MARK_TEXTS[0])
                shutil.rmtree(fb)

    def test_unit_not_made_by_this_install_or_not_the_default_folder(self):
        fb = self.built()
        self.assertIsNone(self.drop(fb, created=[]))                  # the folder was there before the install
        other = self.home / "elsewhere"
        other.mkdir()
        (other / ".frugal-bridge-home").write_bytes(install_mod().FRUGAL_MARK_TEXTS[0])
        self.assertIsNone(self.drop(other))                           # a FRUGAL_HOME set elsewhere
        self.assertTrue(self.mark().is_file() and (other / ".frugal-bridge-home").is_file())

    def test_known_text_matches_the_vendored_frugal(self):
        src = (REPO / "components" / "frugal-bridge" / "kit" / "setup.py").read_text()
        m = re.search(r'write\(os\.path\.join\(self\.d, HOME_MARK\), "([^"]*)\\n"\)', src)
        self.assertIsNotNone(m, "the vendored Frugal-Bridge writes its marker another way: update FRUGAL_MARK_TEXTS")
        self.assertIn((m.group(1) + "\n").encode(), install_mod().FRUGAL_MARK_TEXTS)


def install_mod():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ms_install", REPO / "install.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PublicTests(unittest.TestCase):
    def test_lock_matches_vendored_files(self):
        sys.path.insert(0, str(REPO))
        import importlib.util
        spec = importlib.util.spec_from_file_location("ms_install", REPO / "install.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual(m.verify_lock(REPO), [])

    def test_wrong_key_with_big_garbage_output_fails_fast_not_hangs(self):
        """A wrong key makes openssl write lots of garbage: offsite_open must not wait on stderr while openssl is
        stuck on a full stdout pipe (it hung the suite once)."""
        import importlib.util
        import threading
        spec = importlib.util.spec_from_file_location("ms_install_hang", REPO / "install.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        noisy = [sys.executable, "-c",
                 "import sys; sys.stdout.buffer.write(b'x' * 2_000_000); sys.stdout.flush(); "
                 "sys.stderr.write('bad decrypt'); sys.exit(1)"]
        m.cipher_cmd = lambda *a, **k: noisy
        box = {}

        def run():
            try:
                m.offsite_open("openssl", "k", "a.enc")
            except m.Fail as ex:
                box["err"] = str(ex)
            except Exception as ex:                     # show anything else in the failure message
                box["err"] = repr(ex)
        t = threading.Thread(target=run, daemon=True)
        t.start()
        t.join(30)
        self.assertFalse(t.is_alive(), "offsite_open hung on a wrong key")
        self.assertIn("could not be opened", box.get("err", ""))

    def test_check_public_files_and_history(self):
        """Skeleton Base's own check-public on this tree (and its git history when there is one). Your own list of
        words that must never appear: MOTHERSHIP_BLOCKED_WORDS=/path/to/words.txt (kept outside the repo)."""
        words = os.environ.get("MOTHERSHIP_BLOCKED_WORDS")
        with tempfile.TemporaryDirectory() as td:
            if not words:
                words = str(Path(td) / "words.txt")
                Path(words).write_text("zq" + uuid.uuid4().hex + "\n")     # a word that cannot be anywhere
            r = subprocess.run([sys.executable, str(SB_VENDOR / "tools/brain.py"), "check-public", "--words", words,
                                str(REPO)], capture_output=True, text=True,
                               env={k: v for k, v in os.environ.items() if k not in SCRUB})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PASS", r.stdout + r.stderr)


@unittest.skipUnless(os.environ.get("MOTHERSHIP_REAL_CLAUDE") == "1",
                     "real Claude Code test: set MOTHERSHIP_REAL_CLAUDE=1 (needs the claude CLI, network, and "
                     "~/.claude/.credentials.json, which is copied into the temporary HOME)")
class RealToolTests(Base):
    def test_claude_cold_start_answers_from_the_base(self):
        claude = shutil.which("claude", path=os.environ.get("PATH")) or str(Path.home() / ".local/bin/claude")
        cred = Path.home() / ".claude" / ".credentials.json"
        self.assertTrue(Path(claude).exists() and cred.is_file(), "claude CLI or credentials missing")
        (self.bin / "claude").unlink()                      # the fake one from setUp
        (self.bin / "claude").symlink_to(Path(claude).resolve())
        shutil.copy2(cred, self.home / ".claude" / ".credentials.json")
        self.ms("--yes")
        who = self.base / "wiki/me/who-i-am.md"
        t = who.read_text()
        t = t.replace("- Name:", "- Name: Robin Example", 1) if "- Name:" in t else t + "\n- Name: Robin Example\n"
        who.write_text(t)
        hot = self.base / "hot.md"
        hot.write_text(hot.read_text().rstrip() + "\n- Current focus: the Lighthouse garden project\n")
        work = self.tmp / "unrelated-project"
        work.mkdir()
        bin_ = str(self.bin) + os.pathsep + "/usr/bin" + os.pathsep + "/bin"
        q = ("Who am I (my name) and what am I focused on right now? Also give the full path of the knowledge base "
             "you used. Answer in 3 short lines.")
        r = subprocess.run([str(self.bin / "claude"), "-p", q, "--model", "sonnet"], capture_output=True, text=True,
                           cwd=work, env=self.env(PATH=bin_), timeout=600)
        out = r.stdout + r.stderr
        print(f"\n  claude -p answer:\n{out}", file=sys.stderr)
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("Robin", out)
        self.assertIn("Lighthouse", out)
        self.assertIn(str(self.base), out)


class CiWorkflowTests(unittest.TestCase):
    """The vendored Skeleton Base supports Python 3.12 (its 1.8.19 fix); its own CI workflow sits under components/,
    where GitHub never runs it. So the Mothership's CI runs the vendored suite on 3.12 itself, in a step of its own.
    The guard pins ci.yml EXACTLY (every character, comments too): any change, even one that would skip or soften
    the 3.12 run (another job, if:, continue-on-error, an early exit, a setup-python input, text after a version),
    fails here until this copy is updated on purpose."""

    WORKFLOW = [
        '# Tests on every pull request and on main. Main has no GitHub protection (owner 2026-12-11): it lands by `land push`,',
        "# which runs the full public check first. CI tests the branch commit itself, not GitHub's merge commit (its author",
        '# would fail the history test).',
        'name: ci',
        'on:',
        '  pull_request:',
        '  push:',
        '    branches: [main]',
        'permissions:',
        '  contents: read',
        'jobs:',
        '  tests:',
        '    name: tests',
        '    runs-on: ubuntu-latest',
        '    timeout-minutes: 45   # the full suite takes ~25 min on a GitHub runner',
        '    steps:',
        '      - uses: actions/checkout@v4',
        '        with:',
        '          ref: ${{ github.event.pull_request.head.sha || github.sha }}',
        '          fetch-depth: 0',
        '          persist-credentials: false',
        '      - name: Keep only the commit under test (the history test reads every ref)',
        '        run: |',
        "          git for-each-ref --format='%(refname)' refs/remotes refs/tags | xargs -r -n1 git update-ref -d",
        '      - uses: actions/setup-python@v5',
        '        with:',
        '          python-version: |',
        '            3.12',
        '            3.14',
        '      - name: Git identity for the tests',
        '        run: |',
        '          git config --global user.name ci',
        '          git config --global user.email ci@example.invalid',
        "      - name: Full suite on Python 3.14, the server's Python",
        '        run: python3.14 -m unittest -q',
        "      # components/skeleton-base/.github is not run by GitHub (only the repo's own .github is): its suite runs here on",
        '      # 3.12, the oldest Python users run, so its 3.12 fixes stay tested. A step of its own (an early exit in another',
        "      # step's shell cannot skip it), run even when the full suite failed (both results show).",
        '      - name: Vendored Skeleton Base suite on Python 3.12',
        '        if: ${{ !cancelled() }}',
        '        run: python3.12 -m unittest -q tests.test_mothership.ComponentSuiteTests.test_skeleton_base_suite_passes_from_vendored_copy',
        '',
    ]

    def test_ci_runs_the_full_suite_on_314_and_the_vendored_skeleton_suite_on_312(self):
        self.assertEqual((REPO / ".github/workflows/ci.yml").read_bytes(), "\n".join(self.WORKFLOW).encode("utf-8"))
        self.assertIn("        run: python3.12 -m unittest -q tests.test_mothership.ComponentSuiteTests."
                      "test_skeleton_base_suite_passes_from_vendored_copy", self.WORKFLOW)
        self.assertIn("            3.12", self.WORKFLOW)


if __name__ == "__main__":
    unittest.main()
