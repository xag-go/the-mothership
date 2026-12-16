"""Frugal 2.70: unknown model is not an error; rule files that are one file behind a link are one target;
install checks everything that can fail before it writes. Run: pytest -q kit/test_links_tiers.py"""
import json, os, hashlib
import pytest
import test_setup as T

S = T.S
OTHER = "<!-- other-kit:start -->\nother kit rules\n<!-- other-kit:end -->\n"


def snap(root):
    """Files (content, mode), links (target), and every folder (mode): empty folders and mode changes show too."""
    out = {}
    for r, ds, fs in os.walk(str(root)):
        for n in ds + fs:
            p = os.path.join(r, n)
            rel = os.path.relpath(p, str(root))
            if os.path.islink(p):
                out[rel] = ("link", os.readlink(p))
            elif os.path.isdir(p):
                out[rel + "/"] = ("dir", oct(os.stat(p).st_mode & 0o7777))
            else:
                out[rel] = (hashlib.sha256(open(p, "rb").read()).hexdigest(), oct(os.stat(p).st_mode & 0o7777))
    return out


def run(capsys, *a):
    code = S.main(["setup.py", *a])
    return code, capsys.readouterr().out


def test_codex_unknown_model_skips_tiers_not_an_error(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model_provider = "vault-gate"\n\n[model_providers.vault-gate]\nbase_url = "http://x/v1"\n')
    ag = home / ".codex" / "agents"
    ag.mkdir()
    (ag / "frugal-top.toml").write_text("name = 'frugal-top'\n")
    for i in range(2):                                   # fresh install, then an update
        code, out = run(capsys, "install", "--global")
        assert code == 0, out
        assert "model unknown (custom provider): tier files skipped" in out
        assert "PROBLEMS" not in out and "missing:" not in out
    assert [p.name for p in ag.iterdir()] == ["frugal-top.toml"]      # nothing new written, the old one kept
    assert (ag / "frugal-top.toml").read_text() == "name = 'frugal-top'\n"
    code, out = run(capsys, "check", "--global")
    assert code == 0 and "PROBLEMS" not in out


def test_codex_tier_files_missing_after_skip_not_a_fault(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    code, out = run(capsys, "install", "--global")
    assert code == 0 and (home / ".codex" / "agents" / "frugal-top.toml").exists()
    (home / ".codex" / "config.toml").write_text('model_provider = "vault-gate"\n')
    for f in (home / ".codex" / "agents").glob("frugal-*.toml"):
        f.unlink()
    code, out = run(capsys, "install", "--global")
    assert code == 0 and "PROBLEMS" not in out, out


def _linked(tmp_path, monkeypatch, cfg_is_link):
    home = T._fake_home(tmp_path, monkeypatch)
    real = tmp_path / "home" / "base" / "engines" / "claude"
    link = home / ".local" / "state" / "claude-rc"
    real.mkdir(parents=True); link.mkdir(parents=True)
    (real / "CLAUDE.md").write_text("# mine\n" + OTHER)
    os.symlink(real / "CLAUDE.md", link / "CLAUDE.md")
    (home / ".claude").mkdir()
    return home, real, link


def test_symlinked_rules_file_is_one_target(tmp_path, monkeypatch, capsys):
    home, real, link = _linked(tmp_path, monkeypatch, True)
    seq = [link, link, real, real, link, real]
    for i, d in enumerate(seq):
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(d))
        code, out = run(capsys, "install", "--global")
        assert code == 0, out
        txt = (real / "CLAUDE.md").read_text()
        assert txt.count("frugal-bridge:start") == 1, (i, txt)
        assert OTHER in txt and txt.startswith("# mine\n")
        assert os.path.islink(link / "CLAUDE.md")
        assert "rules moved" not in out and "the rules moved" not in out, (i, out)
        code, chk = run(capsys, "check", "--global")
        assert code == 0 and "PROBLEMS" not in chk, chk
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(link))
    code, out = run(capsys, "uninstall", "--global")
    assert code == 0
    assert (real / "CLAUDE.md").read_text() == "# mine\n" + OTHER


def test_preflight_failure_changes_nothing(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir(); (home / ".hermes").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("# mine\n")
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    (home / ".hermes" / "SOUL.md").write_text("You are Kai.\n")
    (home / ".codex" / "AGENTS.md").write_bytes(b"\xff\xfe not utf-8 \x80")      # the installer must read it
    before = snap(home)
    try:
        code = S.main(["setup.py", "install", "--global"])
    except SystemExit as e:
        code = e.code if e.code not in (None, 0) else 0
    out = capsys.readouterr()
    assert code not in (0, None)
    assert snap(home) == before
    assert not (home / ".frugal-bridge").exists()


# ---------------------------------------------------------------- 2.70 review round 2
import shutil, stat, subprocess, sys
import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_269 = "f7bc9a8"          # the 2.69 release commit: its installer writes the ledger shape older installs have


def _old_installer(tmp_path):
    """f7bc9a8's kit + adapter unpacked into a temp folder (None when the commit is not in this clone)."""
    dst = tmp_path / "old269"
    dst.mkdir()
    try:
        tar = subprocess.run(["git", "-C", REPO, "archive", BASE_269, "kit", "adapter"], capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", str(dst)], input=tar, check=True)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip(f"{BASE_269} not available")
    return dst


def _old_run(old, home, cfg, *args):
    fake = home.parent / "fakebin"
    fake.mkdir(exist_ok=True)
    (fake / "claude").write_text("#!/bin/sh\nexit 0\n")
    (fake / "claude").chmod(0o755)
    env = {"PATH": f"{fake}:/usr/bin:/bin", "HOME": str(home), "LANG": "C.UTF-8", "CLAUDE_CONFIG_DIR": str(cfg),
           "FRUGAL_HOME": str(home / ".frugal-bridge")}
    r = subprocess.run([sys.executable, "-I", str(old / "kit" / "setup.py"), *args], capture_output=True, env=env, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def _ledger(home):
    return json.load(open(home / ".frugal-bridge" / "global.json"))


@pytest.mark.parametrize("before", [b"", b"# mine\n"])
def test_update_over_a_269_ledger_then_uninstall_restores_the_file_from_before(tmp_path, monkeypatch, capsys, before):
    old = _old_installer(tmp_path)
    home = T._fake_home(tmp_path, monkeypatch)
    real = tmp_path / "home" / "base" / "engines" / "claude"
    link = home / ".local" / "state" / "claude-rc"
    real.mkdir(parents=True); link.mkdir(parents=True); (home / ".claude").mkdir()
    (real / "CLAUDE.md").write_bytes(before)
    os.symlink(real / "CLAUDE.md", link / "CLAUDE.md")
    _old_run(old, home, link, "install", "--global")                 # 2.69: records the original under the link path
    assert b"frugal-bridge:start" in (real / "CLAUDE.md").read_bytes()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(real))               # 2.70: the same file reached by its real path
    code, out = run(capsys, "install", "--global")
    assert code == 0, out
    orig = _ledger(home)["orig"]
    assert not any("frugal-bridge:start" in (v or "") for v in orig.values()), orig   # no "original" holds our block
    code, out = run(capsys, "uninstall", "--global")
    assert code == 0, out
    assert (real / "CLAUDE.md").is_file() and (real / "CLAUDE.md").read_bytes() == before
    assert os.path.islink(link / "CLAUDE.md")


def test_original_that_already_holds_our_block_is_stripped_on_uninstall(tmp_path, monkeypatch, capsys):
    """A ledger written by an update that recorded Frugal's own text as the original: the file still comes back."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_bytes(b"")
    assert run(capsys, "install", "--global")[0] == 0
    f = home / ".claude" / "CLAUDE.md"
    led = _ledger(home)
    led["orig"][str(f)] = f.read_text()                               # the polluted record
    open(home / ".frugal-bridge" / "global.json", "w").write(json.dumps(led))
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert f.is_file() and f.read_text().strip() == ""


def _fails_clean(tmp_path, home, capsys):
    before = snap(home)
    try:
        code = S.main(["setup.py", "install", "--global"])
    except SystemExit as e:
        code = e.code if e.code not in (None, 0) else 0
    out = capsys.readouterr().out
    assert code not in (0, None)
    assert snap(home) == before and not (home / ".frugal-bridge").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_read_only_target_file_changes_nothing(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("# mine\n")
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    ro = home / ".codex" / "AGENTS.md"
    ro.write_text("# codex rules\n"); ro.chmod(0o444)
    try:
        _fails_clean(tmp_path, home, capsys)
    finally:
        ro.chmod(0o644)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_read_only_dir_changes_nothing(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("# mine\n")
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    (home / ".codex").chmod(0o555)                                  # AGENTS.md / agents/ cannot be created
    try:
        _fails_clean(tmp_path, home, capsys)
    finally:
        (home / ".codex").chmod(0o755)


def test_preflight_unreadable_file_of_an_absent_tool_changes_nothing(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".gemini").mkdir()                                       # gemini is not installed (no binary): still read
    (home / ".gemini" / "GEMINI.md").write_bytes(b"\xff\xfe bad \x80")
    _fails_clean(tmp_path, home, capsys)


def _skill_copies(home, name):
    return sorted(p for p in home.rglob(f"{name}/SKILL.md") if "frugal-bridge/kit" not in str(p))


def test_edited_skill_copy_is_kept_unedited_one_updated(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".hermes").mkdir()
    (home / ".hermes" / "SOUL.md").write_text("You are Kai.\n")
    assert run(capsys, "install", "--global")[0] == 0
    new_sess = _skill_copies(home, "frugal-new-session")
    handoff = _skill_copies(home, "frugal-handoff")
    assert len(new_sess) >= 2 and len(handoff) >= 2, (new_sess, handoff)
    kit = open(os.path.join(S.KIT, "skills", "frugal-new-session", "SKILL.md")).read()
    mine = kit + "\n## User override first: never offer compact / new session\n"
    for p in new_sess:
        p.write_text(mine)
    led = _ledger(home)
    stale = open(os.path.join(S.KIT, "skills", "frugal-handoff", "SKILL.md")).read() + "\nold line\n"
    for p in handoff:                                                # an older Frugal text, recorded as ours
        p.write_text(stale)
        led["written"][str(p)] = S.sha(stale.encode())
    open(home / ".frugal-bridge" / "global.json", "w").write(json.dumps(led))
    code, out = run(capsys, "install", "--global")
    assert code == 0
    for p in new_sess:
        assert p.read_text() == mine and f"kept {p}: you changed it" in out
    new = open(os.path.join(S.KIT, "skills", "frugal-handoff", "SKILL.md")).read()
    assert all(p.read_text() == new for p in handoff)
    # no hash recorded (old ledger): text of no known release is the owner's and is kept too
    led = _ledger(home)
    for p in new_sess:
        led["written"].pop(str(p), None)
    open(home / ".frugal-bridge" / "global.json", "w").write(json.dumps(led))
    code, out = run(capsys, "install", "--global")
    assert code == 0 and all(p.read_text() == mine for p in new_sess)


def test_skill_release_list_holds_the_current_kit_text():
    """Every kit skill text must be listed in kit/skill_releases.json when it changes (a release step), else an
    unrecorded copy of that release would count as the owner's edit."""
    rel = json.load(open(os.path.join(S.KIT, "skill_releases.json")))
    for sk in os.listdir(os.path.join(S.KIT, "skills")):
        cur = S.sha(open(os.path.join(S.KIT, "skills", sk, "SKILL.md"), "rb").read())
        assert cur in rel[sk], f"add the hash of kit/skills/{sk}/SKILL.md to kit/skill_releases.json"


def test_check_fails_for_missing_tier_files_when_the_model_is_known(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".codex").mkdir()
    cfg = home / ".codex" / "config.toml"
    cfg.write_text('model = "gpt-6-luna"\n')
    assert run(capsys, "install", "--global")[0] == 0
    cfg.write_text('model = "zzz-typo-model"\n')                     # a model nobody maps: a note, not "unknown model"
    assert run(capsys, "install", "--global")[0] == 0
    for f in (home / ".codex" / "agents").glob("frugal-*.toml"):
        f.unlink()
    code, out = run(capsys, "check", "--global")
    assert code != 0 and "PROBLEMS" in out and "missing:" in out, out


def test_check_prints_the_unknown_model_note(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model_provider = "vault-gate"\n')
    assert run(capsys, "install", "--global")[0] == 0
    code, out = run(capsys, "check", "--global")
    assert code == 0 and "model unknown" in out


def test_frugal_home_outside_home_is_refused_unless_allowed(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("# mine\n")
    other = tmp_path / "elsewhere" / "fb"
    monkeypatch.setenv("FRUGAL_HOME", str(other))
    before = snap(tmp_path)
    for a in ("install", "uninstall"):
        code, out = run(capsys, a, "--global")
        assert code == 2 and "outside your home folder" in out
    assert snap(tmp_path) == before
    code, out = run(capsys, "install", "--global", "--allow-frugal-home-outside-home")
    assert code == 0 and (other / "global.json").exists()
    monkeypatch.setenv("FRUGAL_HOME", str(home / ".frugal-bridge"))   # inside home: no flag needed
    assert run(capsys, "check", "--global")[0] in (0, 1)


def test_whole_config_dir_symlink_is_wired_once(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    real = tmp_path / "home" / "base" / "engines" / "claude"
    real.mkdir(parents=True)
    link = home / ".local" / "state" / "claude-rc"
    link.parent.mkdir(parents=True)
    os.symlink(real, link)                                            # the whole dir is a link
    (home / ".claude").mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(link))
    for _ in range(2):
        code, out = run(capsys, "install", "--global", "--claude-config-dir", str(real))
        assert code == 0, out
    led = _ledger(home)
    assert "config_dirs" not in led, led.get("config_dirs")
    assert [k for k in led["tools"]] == ["claude-code"]
    assert (real / "settings.json").read_text().count("frugal_hook.py") == 4
    assert run(capsys, "uninstall", "--global")[0] == 0


# ------------------------------------------------------------------ round 3

def _ro(p):
    os.chmod(p, 0o444)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_readonly_plugin_file_refused_before_any_write(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("# mine\n")
    (home / ".hermes").mkdir()
    (home / ".hermes" / "SOUL.md").write_text("You are Kai.\n")
    assert run(capsys, "install", "--global")[0] == 0
    pl = home / ".hermes" / "plugins" / "frugal-bridge"
    (pl / "__init__.py").write_text("# an old copy\n")             # Frugal's recorded copy, older text: to be updated
    led = home / ".frugal-bridge" / "global.json"
    d = json.load(open(led))
    d["written"][str(pl / "__init__.py")] = S.sha("# an old copy\n")
    led.write_text(json.dumps(d))
    _ro(pl / "__init__.py")
    before = snap(home)
    with pytest.raises(SystemExit) as e:
        S.main(["setup.py", "install", "--global"])
    assert "0 files changed" in str(e.value) and "__init__.py" in str(e.value)
    assert snap(home) == before


def test_failed_install_still_writes_the_ledger_so_uninstall_undoes(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("# mine\n")
    (home / ".claude" / "settings.json").write_text('{"model": "opus"}\n')
    before = snap(home)
    def boom(*a, **k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(S.GlobalSetup, "copy_skills_for", boom)
    with pytest.raises(RuntimeError):
        S.main(["setup.py", "install", "--global"])
    assert "frugal-bridge:start" in (home / ".claude" / "CLAUDE.md").read_text()      # it did write
    assert (home / ".frugal-bridge" / "global.json").exists()
    monkeypatch.undo()
    T._fake_home_at(tmp_path, monkeypatch)
    assert S.main(["setup.py", "uninstall", "--global"]) == 0
    assert (home / ".claude" / "CLAUDE.md").read_text() == "# mine\n"
    assert (home / ".claude" / "settings.json").read_text() == '{"model": "opus"}\n'


def _codex_tagged(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".codex").mkdir()
    cfg = home / ".codex" / "config.toml"
    cfg.write_text('# mine\nmodel = "gpt-6-luna"\n')
    assert run(capsys, "install", "--global")[0] == 0
    assert "# frugal-bridge" in cfg.read_text()
    return home, cfg


def test_uninstall_strips_frugal_line_from_a_polluted_original(tmp_path, monkeypatch, capsys):
    home, cfg = _codex_tagged(tmp_path, monkeypatch, capsys)
    led = home / ".frugal-bridge" / "global.json"
    r = json.loads(led.read_text())
    key = [k for k in r["edits"] if k.endswith("config.toml")][0]
    r["edits"][key]["orig"] = cfg.read_text()                 # the 2.66 ledger: the "original" holds Frugal's lines
    led.write_text(json.dumps(r))
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert "frugal-bridge" not in cfg.read_text()
    assert cfg.read_text().startswith("# mine\n")


def test_lost_ledger_then_install_records_a_clean_original(tmp_path, monkeypatch, capsys):
    home, cfg = _codex_tagged(tmp_path, monkeypatch, capsys)
    (home / ".frugal-bridge" / "global.json").unlink()
    assert run(capsys, "install", "--global")[0] == 0
    r = json.loads((home / ".frugal-bridge" / "global.json").read_text())
    key = [k for k in r["edits"] if k.endswith("config.toml")][0]
    assert "frugal-bridge" not in r["edits"][key]["orig"]
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert "frugal-bridge" not in cfg.read_text()


def test_strip_own_every_format():
    g = S.GlobalSetup()
    assert g.strip_own("toml", 'a = 1\nb = "x"  # frugal-bridge\n') == "a = 1\n"
    assert g.strip_own("lines", "read x  # frugal-bridge\nkeep\n") == "keep\n"
    assert g.strip_own("yaml-list", "x: 1\n") == "x: 1\n"
    j = json.dumps({"model": "m", "hooks": {"Stop": [
        {"hooks": [{"type": "command", "command": 'python3 "/f/frugal_hook.py" # frugal-bridge-hook'}]},
        {"hooks": [{"type": "command", "command": "mine"}]}], "Start": [
        {"hooks": [{"type": "command", "command": 'python3 "/f/frugal_hook.py" # frugal-bridge-hook'}]}]}})
    out = json.loads(g.strip_own("json", j))
    assert out == {"model": "m", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}}
    blk = S.GlobalSetup.core(g, "x")
    assert g.strip_own("block", "# mine\n\n" + blk + "\n").strip() == "# mine"


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_readonly_up_to_date_files_do_not_stop_install(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("# mine\n")
    (home / ".hermes").mkdir()
    assert run(capsys, "install", "--global")[0] == 0
    ro = [home / ".claude" / "CLAUDE.md"] + [p for p in (home / ".hermes" / "plugins").rglob("*") if p.is_file()]
    assert len(ro) > 3
    for p in ro:
        _ro(p)
    before = snap(home)
    led0 = json.loads((home / ".frugal-bridge" / "global.json").read_text())
    code, out = run(capsys, "install", "--global")
    assert code == 0, out
    after = snap(home)
    led1 = json.loads((home / ".frugal-bridge" / "global.json").read_text())
    assert led1 == led0                      # same content (only the key order may differ)
    assert {k for k in after if after[k] != before.get(k)} <= {".frugal-bridge/global.json"}
    for p in ro:
        os.chmod(p, 0o644)


def test_tool_dir_outside_home_installs_fine(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    out_dir = tmp_path / "srv-hermes"
    out_dir.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(out_dir))
    code, o = run(capsys, "install", "--global")
    assert code == 0, o
    assert any(out_dir.rglob("*"))
    assert "outside your home folder" not in o
    assert run(capsys, "uninstall", "--global")[0] == 0


def test_strip_own_json_only_looks_at_hooks_and_keeps_bytes():
    g = S.GlobalSetup()
    ours = {"hooks": [{"type": "command", "command": 'python3 "/f/frugal_hook.py" # frugal-bridge-hook'}]}
    j = json.dumps({"other": [{"command": "frugal_hook.py serve"}], "hooks": {"Stop": [ours]}})
    out = json.loads(g.strip_own("json", j))
    assert out == {"other": [{"command": "frugal_hook.py serve"}]}
    mine = '{\n    "a": 1e3,\n    "other": [{"command": "frugal_hook.py serve"}]\n}\n'
    assert g.strip_own("json", mine) == mine
    mine2 = '{\n    "a": 1e3,\n    "hooks": {"Stop": [{"hooks": [{"command": "mine"}]}]}\n}\n'
    assert g.strip_own("json", mine2) == mine2


# ---------------------------------------------------------------- Codex review round 5 (2.70)
OLD_HANDOFF = """---
name: frugal-handoff
description: "Use when a task ends or a new session is due. Writes the short handoff."
---

# Handoff (before a new session)

File names below are Frugal's defaults. If `.kits.json` exists, use its `slots` paths instead (now, user,
decisions, map, sources) — a base folder may own them.

1. Save any pasted raw material (transcripts, docs, data) verbatim to `sources/<date>-<topic>.<ext>` if not saved yet.
2. Make sure every decision of this session is a line in `DECISIONS.md` (decision | why | rejected).
3. Put new preferences in `USER.md`, new project facts in `PROJECT.md`.
4. Rewrite `PROGRESS.md` (max ~10 lines):
   ```
   ## Current task
   <one line>
   ## Handoff
   - Done so far: <paths>
   - Not in other files: <reasons the user gave, open threads>
   - Sources: sources/...
   - Next step: <exactly one>
   - Open questions: <for the user>
   ```
5. Tell the user in one line: "Saved. Start a new session; it will read USER.md + PROGRESS.md."

Do not copy the chat. Do not repeat what is already in DECISIONS/USER/PROJECT.
"""


def test_old_release_skill_without_a_record_is_upgraded(tmp_path, monkeypatch, capsys):
    """SHOULD-10: real older release bytes (frugal-handoff, kit commit 75dd85f), no ledger entry: upgraded."""
    import hashlib
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    sk = home / ".claude" / "skills" / "frugal-handoff" / "SKILL.md"
    sk.parent.mkdir(parents=True)
    sk.write_text(OLD_HANDOFF)
    cur = open(os.path.join(S.KIT, "skills", "frugal-handoff", "SKILL.md")).read()
    assert OLD_HANDOFF != cur
    assert hashlib.sha256(OLD_HANDOFF.encode()).hexdigest() in json.load(open(os.path.join(S.KIT, "skill_releases.json")))["frugal-handoff"]
    assert run(capsys, "install", "--global")[0] == 0
    assert sk.read_text() == cur


def _hermes_home(tmp_path, monkeypatch):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".hermes").mkdir()
    (home / ".hermes" / "SOUL.md").write_text("You are Kai.\n")
    return home


def test_plugin_file_that_is_a_link_is_never_written_through(tmp_path, monkeypatch, capsys):
    """MUST-1: a link in a plugin folder is the owner's: skipped, logged, its target untouched."""
    home = _hermes_home(tmp_path, monkeypatch)
    shared = tmp_path / "shared-src.py"
    shared.write_text("# the owner's shared file\n")
    pdir = home / ".hermes" / "plugins" / "frugal-bridge"
    pdir.mkdir(parents=True)
    os.symlink(shared, pdir / "__init__.py")
    code, out = run(capsys, "install", "--global")
    assert code == 0, out
    assert shared.read_text() == "# the owner's shared file\n" and os.path.islink(pdir / "__init__.py")
    assert "never written through" in out
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert shared.read_text() == "# the owner's shared file\n"


def test_failed_plugin_copy_is_still_in_the_ledger(tmp_path, monkeypatch, capsys):
    """MUST-4: a copy that fails halfway leaves the plugin path and every file already written in the ledger."""
    home = _hermes_home(tmp_path, monkeypatch)
    real, calls = S.shutil.copy2, []
    def boom(s_, d_, *a, **k):
        if "/plugins/frugal-bridge/" in str(d_):
            calls.append(d_)
            if len(calls) == 2:
                raise OSError("disk full")
        return real(s_, d_, *a, **k)
    monkeypatch.setattr(S.shutil, "copy2", boom)
    with pytest.raises(BaseException):
        S.main(["setup.py", "install", "--global"])
    capsys.readouterr()
    led = json.load(open(home / ".frugal-bridge" / "global.json"))
    tmp = os.path.basename(str(calls[0]))                       # .<name>.frugal-<random>
    first = os.path.join(os.path.dirname(str(calls[0])), tmp[1:tmp.rindex(".frugal-")])
    assert first in led["written"], led["written"].keys()
    assert any("plugins/frugal-bridge" in (v.get("plugin") or "") for v in
               list((led.get("tools") or {}).values()) + list((led.get("copied") or {}).values())), led.keys()
    monkeypatch.setattr(S.shutil, "copy2", real)
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert not os.path.exists(first)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_absent_tool_rules_file_read_only_changes_nothing(tmp_path, monkeypatch, capsys):
    """MUST-2: an absent tool's rules file that holds our block (and is read-only) stops the install before any write."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".qwen").mkdir()            # qwen: not installed (no binary, no config)
    g = home / ".qwen" / "QWEN.md"
    g.write_text("# mine\n\n" + S.START.format(v="2.0") + "\nold rules\n" + S.END + "\n")
    g.chmod(0o444)
    try:
        _fails_clean(tmp_path, home, capsys)
    finally:
        g.chmod(0o644)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_skill_destination_that_will_be_created_changes_nothing(tmp_path, monkeypatch, capsys):
    """MUST-3: a read-only shared skills folder (~/.agents/skills, read by gemini) where Frugal would create a
    skill is caught before any write."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".gemini").mkdir()
    (home / ".agents" / "skills").mkdir(parents=True)
    (home / ".agents" / "skills").chmod(0o555)
    try:
        _fails_clean(tmp_path, home, capsys)
    finally:
        (home / ".agents" / "skills").chmod(0o755)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_leaves_unchanged_read_only_files_alone(tmp_path, monkeypatch, capsys):
    """MUST-5: files the install leaves as they are may be read-only: USER.md, an owner-edited skill, hook script,
    an up-to-date config. A second install still works."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    assert run(capsys, "install", "--global")[0] == 0
    sk = home / ".claude" / "skills" / "frugal-handoff" / "SKILL.md"
    sk.write_text(sk.read_text() + "\nmy own rule\n")
    ro = [sk, home / ".frugal-bridge" / "USER.md", home / ".frugal-bridge" / "frugal_hook.py",
          home / ".claude" / "settings.json", home / ".codex" / "config.toml"]
    ro += list((home / ".codex" / "agents").glob("*.toml"))
    for p in ro:
        assert p.exists(), p
        p.chmod(0o444)
    try:
        code, out = run(capsys, "install", "--global")
        assert code == 0, out
        assert "my own rule" in sk.read_text()
    finally:
        for p in ro:
            p.chmod(0o644)


def test_preflight_directory_where_a_file_is_needed_changes_nothing(tmp_path, monkeypatch, capsys):
    """MUST-6: the ledger path, or a plugin file, occupied by a folder is a clear preflight failure."""
    home = _hermes_home(tmp_path, monkeypatch)
    (home / ".frugal-bridge" / "global.json").mkdir(parents=True)
    before = snap(home)
    assert run(capsys, "install", "--global")[0] == 2           # the folder does not look like Frugal's own
    assert snap(home) == before
    (home / ".frugal-bridge" / "global.json").rmdir()
    (home / ".hermes" / "plugins" / "frugal-bridge" / "plugin.yaml").mkdir(parents=True)
    before = snap(home)
    with pytest.raises(BaseException) as e:
        S.main(["setup.py", "install", "--global"])
    assert "folder where a file is needed" in str(e.value)
    assert snap(home) == before


def test_preflight_uses_the_same_claude_flag_as_install(tmp_path, monkeypatch):
    """SHOULD-7: preflight asks hook_spec with has_cc of the install, not always True."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".codex").mkdir()
    seen = []
    real = S.HOSTS.hook_spec
    monkeypatch.setattr(S.HOSTS, "hook_spec", lambda t, h, cc: (seen.append((t, cc)), real(t, h, cc))[1])
    assert S.main(["setup.py", "install", "--global"]) == 0
    assert seen and all(cc is False for _, cc in seen), seen


def test_strip_own_block_keeps_a_nested_base_block():
    """SHOULD-8: a recorded original holding our block with a base block inside keeps the base block."""
    st = S.Setup(".")
    base = "<!-- base-folder:start v1 -->\nbase rules\n<!-- base-folder:end -->\n"
    text = "# mine\n\n" + S.START.format(v="2.0") + "\nours\n" + base + S.END + "\n"
    assert "base rules" in st.strip_own("block", text) and "ours" not in st.strip_own("block", text)


def test_default_frugal_home_link_outside_home_is_refused(tmp_path, monkeypatch, capsys):
    """SHOULD-11: ~/.frugal-bridge itself a link to a folder outside HOME needs the override flag."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    out_dir = tmp_path / "elsewhere" / "fb"
    out_dir.mkdir(parents=True)
    os.symlink(out_dir, home / ".frugal-bridge")
    before = snap(tmp_path)
    for a in ("install", "uninstall"):
        code, out = run(capsys, a, "--global")
        assert code == 2 and "outside your home" in out, out
    assert snap(tmp_path) == before


def test_unknown_model_skip_belongs_to_the_deepest_config_dir():
    """SHOULD-9: a second Codex dir inside a model-less default dir is judged by its own model, not the parent's."""
    insts = [("codex", "/h/.codex", True), ("codex", "/h/.codex/second", False)]
    own = S.GlobalSetup.owner_unknown_model
    assert own("/h/.codex/agents/frugal-top.toml", "codex", insts) is True
    assert own("/h/.codex/second/agents/frugal-top.toml", "codex", insts) is False


# ---------------------------------------------------------------- Codex review round 6 (2.70)
def test_new_plugin_file_under_a_linked_folder_is_not_written_through(tmp_path, monkeypatch, capsys):
    """R6 MUST-1: plugins/frugal-bridge/lib links to the owner's folder; a new kit file lib/helper.py is not created there."""
    import shutil
    src = tmp_path / "src"
    shutil.copytree(os.path.dirname(S.KIT) + "/adapter", src / "adapter", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    (src / "adapter" / "plugin" / "frugal-bridge" / "lib").mkdir()
    (src / "adapter" / "plugin" / "frugal-bridge" / "lib" / "helper.py").write_text("# new\n")
    monkeypatch.setattr(S, "ROOT", str(src))
    home = _hermes_home(tmp_path, monkeypatch)
    shared = tmp_path / "shared-lib"
    shared.mkdir()
    pdir = home / ".hermes" / "plugins" / "frugal-bridge"
    pdir.mkdir(parents=True)
    os.symlink(shared, pdir / "lib")
    code, out = run(capsys, "install", "--global")
    assert code == 0, out
    assert list(shared.iterdir()) == [] and os.path.islink(pdir / "lib") and "never written through" in out
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert list(shared.iterdir()) == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_owner_tier_file_and_current_plugin_dir_may_be_read_only(tmp_path, monkeypatch, capsys):
    """R6 MUST-5: an owner's read-only tier file (kept by own_file) and a read-only, current plugin folder do not
    stop the install."""
    home = _hermes_home(tmp_path, monkeypatch)
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    (home / ".codex" / "agents").mkdir()
    mine = home / ".codex" / "agents" / "frugal-top.toml"
    mine.write_text("name = 'frugal-top'\ndeveloper_instructions = 'mine'\n")
    mine.chmod(0o444)
    pl = home / ".hermes" / "plugins" / "frugal-bridge"
    assert run(capsys, "install", "--global")[0] == 0
    assert mine.read_text().endswith("'mine'\n")
    paths = [pl, pl.parent / "frugal-tiers"]
    for p in paths:
        p.chmod(0o555)
    try:
        code, out = run(capsys, "install", "--global")
        assert code == 0, out
        assert mine.read_text().endswith("'mine'\n")
    finally:
        for p in paths:
            p.chmod(0o755)


def test_nested_base_block_survives_reinstall_and_uninstall(tmp_path, monkeypatch, capsys):
    """R6 MUST-7: a base block inside our block is the base's: kept by a reinstall and by uninstall."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    base = "<!-- base-folder:start v1 -->\nOwner's base instructions\n<!-- base-folder:end -->\n"
    f = home / ".claude" / "CLAUDE.md"
    f.write_text("# mine\n\n" + S.START.format(v="2.0") + "\nold frugal rules\n" + base + S.END + "\n")
    assert run(capsys, "install", "--global")[0] == 0
    assert "Owner's base instructions" in f.read_text() and "old frugal rules" not in f.read_text()
    assert run(capsys, "install", "--global")[0] == 0
    assert f.read_text().count("Owner's base instructions") == 1
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert "Owner's base instructions" in f.read_text() and "frugal-bridge:start" not in f.read_text()


def test_owner_edited_plugin_file_is_kept_and_survives_uninstall(tmp_path, monkeypatch, capsys):
    """R6 MUST-9: a plugin file the owner changed (no Frugal record) is not overwritten and not deleted."""
    home = _hermes_home(tmp_path, monkeypatch)
    f = home / ".hermes" / "plugins" / "frugal-bridge" / "__init__.py"
    f.parent.mkdir(parents=True)
    f.write_text("# the owner's own plugin\n")
    code, out = run(capsys, "install", "--global")
    assert code == 0 and f.read_text() == "# the owner's own plugin\n" and f"kept {f}" in out, out
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert f.read_text() == "# the owner's own plugin\n"


def test_failed_copy_inside_a_file_leaves_no_partial_file(tmp_path, monkeypatch, capsys):
    """R6 SHOULD-12: the disk fills while a plugin file is being copied: no partial file, no temp file."""
    home = _hermes_home(tmp_path, monkeypatch)
    real, n = S.shutil.copy2, []
    def half(s_, d_, *a, **k):
        if "/plugins/frugal-bridge/" in str(d_):
            n.append(d_)
            if len(n) == 2:
                open(d_, "w").write("par")                    # destination created and cut short
                raise OSError("disk full")
        return real(s_, d_, *a, **k)
    monkeypatch.setattr(S.shutil, "copy2", half)
    with pytest.raises(BaseException):
        S.main(["setup.py", "install", "--global"])
    capsys.readouterr()
    pdir = home / ".hermes" / "plugins" / "frugal-bridge"
    assert all(p.read_text() != "par" for p in pdir.rglob("*") if p.is_file())
    assert not list(pdir.rglob(".*.frugal-*"))


# ---------------------------------------------------------------- Codex review round 7 (2.70)
def test_temp_file_name_never_hits_an_owners_file_or_link(tmp_path, monkeypatch, capsys):
    """R7 MUST-1: an owner's file or link named like the old fixed temp name is never overwritten or followed."""
    home = _hermes_home(tmp_path, monkeypatch)
    pdir = home / ".hermes" / "plugins" / "frugal-bridge"
    pdir.mkdir(parents=True)
    (pdir / "__init__.py.frugal-tmp").write_text("owner's file\n")
    ext = tmp_path / "external.txt"
    ext.write_text("owner's shared file\n")
    os.symlink(ext, pdir / "plugin.yaml.frugal-tmp")
    assert run(capsys, "install", "--global")[0] == 0
    assert (pdir / "__init__.py.frugal-tmp").read_text() == "owner's file\n"
    assert ext.read_text() == "owner's shared file\n" and os.path.islink(pdir / "plugin.yaml.frugal-tmp")
    assert (pdir / "__init__.py").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_checks_the_folder_of_a_plugin_file_it_replaces(tmp_path, monkeypatch, capsys):
    """R7 MUST-2: an outdated, recorded plugin file in a read-only folder stops the install before any write."""
    home = _hermes_home(tmp_path, monkeypatch)
    assert run(capsys, "install", "--global")[0] == 0
    pl = home / ".hermes" / "plugins" / "frugal-bridge"
    (pl / "__init__.py").write_text("# an old copy\n")
    led = home / ".frugal-bridge" / "global.json"
    d = json.load(open(led))
    d["written"][str(pl / "__init__.py")] = S.sha("# an old copy\n")
    led.write_text(json.dumps(d))
    pl.chmod(0o555)
    before = snap(home)
    try:
        with pytest.raises(SystemExit) as e:
            S.main(["setup.py", "install", "--global"])
        assert "0 files changed" in str(e.value)
        assert snap(home) == before
    finally:
        pl.chmod(0o755)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_absent_hermes_soul_is_not_a_write_target(tmp_path, monkeypatch, capsys):
    """R7 MUST-4: with no SOUL.md install leaves it absent, so a read-only Hermes home with writable plugin and
    skill folders still installs."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    h = home / ".hermes"
    (h / "plugins").mkdir(parents=True)
    (h / "skills" / "frugal-bridge").mkdir(parents=True)
    h.chmod(0o555)
    try:
        code, out = run(capsys, "install", "--global")
        assert code == 0, out
        assert not (h / "SOUL.md").exists() and (h / "plugins" / "frugal-bridge" / "__init__.py").exists()
    finally:
        h.chmod(0o755)


@pytest.mark.parametrize("state", ["created", "updated", "identical"])
def test_skill_cleanup_that_cannot_remove_is_best_effort(tmp_path, monkeypatch, capsys, state):
    """R10: codex's own skill copies go once gemini fills ~/.agents/skills. A copy that cannot be removed stays,
    is logged and stays in the ledger; the install still succeeds."""
    import shutil
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir(); (home / ".gemini").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    (home / ".agents" / "skills").mkdir(parents=True)
    own = home / ".codex" / "skills"
    if state != "created":
        shutil.copytree(os.path.join(S.KIT, "skills"), own)
    if state == "updated":
        (own / "frugal-handoff" / "SKILL.md").write_text(OLD_HANDOFF)
    real = os.remove
    def deny(p, *a, **k):
        if str(p).startswith(str(own)):
            raise PermissionError(13, "Permission denied", str(p))
        return real(p, *a, **k)
    monkeypatch.setattr(S.os, "remove", deny)
    code, out = run(capsys, "install", "--global")
    assert code == 0, out
    f = own / "frugal-handoff" / "SKILL.md"
    assert f.exists() and f"kept {f}: could not remove" in out
    led = json.load(open(home / ".frugal-bridge" / "global.json"))
    assert str(f) in led["written"]
    monkeypatch.setattr(S.os, "remove", real)
    assert run(capsys, "uninstall", "--global")[0] == 0


# ---------------------------------------------------------------- Codex review round 11 (2.70)
@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_unreadable_recorded_copy_does_not_abort_the_cleanup(tmp_path, monkeypatch, capsys):
    """R11 MUST-1: reading/ownership checks in the skill clean-up are best effort too."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    assert run(capsys, "install", "--global")[0] == 0
    import shutil
    (home / ".gemini").mkdir()
    shutil.copytree(os.path.join(S.KIT, "skills"), home / ".agents" / "skills")
    f = home / ".codex" / "skills" / "frugal-handoff" / "SKILL.md"
    f.chmod(0)
    try:
        code, out = run(capsys, "install", "--global")
        assert code == 0, out
        assert f"kept {f}: could not remove" in out
    finally:
        f.chmod(0o644)


def test_shared_skills_that_are_the_same_folder_are_never_removed(tmp_path, monkeypatch, capsys):
    """R11 MUST-2: ~/.agents/skills linked to codex's own skills folder: the local copies are the shared ones."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    assert run(capsys, "install", "--global")[0] == 0
    own = home / ".codex" / "skills"
    (home / ".agents").mkdir()
    os.symlink(own, home / ".agents" / "skills")
    assert run(capsys, "install", "--global")[0] == 0
    assert (own / "frugal-handoff" / "SKILL.md").exists()
    assert (home / ".agents" / "skills" / "frugal-handoff" / "SKILL.md").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_unreadable_tier_file_changes_nothing(tmp_path, monkeypatch, capsys):
    """R11 MUST-3: a tier file the install must compare but cannot read is a preflight failure."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    (home / ".codex" / "agents").mkdir()
    f = home / ".codex" / "agents" / "frugal-top.toml"
    f.write_text("name = 'frugal-top'\n")
    f.chmod(0)
    try:
        with pytest.raises(SystemExit) as e:
            S.main(["setup.py", "install", "--global"])
        assert "0 files changed" in str(e.value) and "frugal-top.toml" in str(e.value)
        assert not (home / ".frugal-bridge").exists()
    finally:
        f.chmod(0o644)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_checks_the_backup_folder(tmp_path, monkeypatch, capsys):
    """R11 MUST-4: a read-only backup/ folder stops an install that must back up an existing file."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("# mine\n")
    bk = home / ".frugal-bridge" / "backup"
    bk.mkdir(parents=True)
    (home / ".frugal-bridge" / ".frugal-bridge-home").write_text("x\n")
    bk.chmod(0o555)
    before = snap(home)
    try:
        with pytest.raises(SystemExit) as e:
            S.main(["setup.py", "install", "--global"])
        assert "0 files changed" in str(e.value) and "backup" in str(e.value)
        assert snap(home) == before
    finally:
        bk.chmod(0o755)


# ---------------------------------------------------------------- Codex review round 12 (2.70)
@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_unreadable_hook_script_changes_nothing(tmp_path, monkeypatch, capsys):
    """R12 MUST-1: an existing hook script that cannot be read is a preflight failure."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".frugal-bridge").mkdir()
    (home / ".frugal-bridge" / "global.json").write_text('{"frugal_bridge": 1}\n')
    h = home / ".frugal-bridge" / "frugal_hook.py"
    h.write_text("# old\n")
    h.chmod(0o200)
    try:
        with pytest.raises(SystemExit) as e:
            S.main(["setup.py", "install", "--global"])
        assert "0 files changed" in str(e.value) and "cannot read" in str(e.value)
        assert not (home / ".frugal-bridge" / "USER.md").exists()
    finally:
        h.chmod(0o644)


def test_plugins_folder_that_is_a_link_is_never_written_through(tmp_path, monkeypatch, capsys):
    """R12 MUST-2: ~/.hermes/plugins linked to the owner's shared folder: nothing is created in it."""
    home = _hermes_home(tmp_path, monkeypatch)
    shared = tmp_path / "shared-plugins"
    shared.mkdir()
    os.symlink(shared, home / ".hermes" / "plugins")
    code, out = run(capsys, "install", "--global")
    assert code == 0, out
    assert list(shared.iterdir()) == [] and "never written or deleted through" in out
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert list(shared.iterdir()) == []


def test_cleanup_never_deletes_through_a_redirected_skills_folder(tmp_path, monkeypatch, capsys):
    """R12 MUST-3: ~/.codex/skills became a link to another collection with identical files: the clean-up that
    follows shared skills keeps them."""
    import shutil
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    assert run(capsys, "install", "--global")[0] == 0
    other = tmp_path / "other-skills"
    shutil.move(str(home / ".codex" / "skills"), other)
    os.symlink(other, home / ".codex" / "skills")
    (home / ".gemini").mkdir()
    shutil.copytree(os.path.join(S.KIT, "skills"), home / ".agents" / "skills")
    code, out = run(capsys, "install", "--global")
    assert code == 0, out
    assert (other / "frugal-handoff" / "SKILL.md").exists()


def test_preflight_dangling_backup_link_changes_nothing(tmp_path, monkeypatch, capsys):
    """R12 MUST-4: a dangling link at FRUGAL_HOME/backup is a preflight failure."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("# mine\n")
    (home / ".frugal-bridge").mkdir()
    (home / ".frugal-bridge" / ".frugal-bridge-home").write_text("x\n")
    os.symlink(tmp_path / "nowhere", home / ".frugal-bridge" / "backup")
    before = snap(home)
    with pytest.raises(SystemExit) as e:
        S.main(["setup.py", "install", "--global"])
    assert "0 files changed" in str(e.value)
    assert snap(home) == before


# ---------------------------------------------------------------- Codex review round 13 (2.70)
def test_any_link_at_the_backup_folder_stops_the_install(tmp_path, monkeypatch, capsys):
    """R13 MUST-1: even when no file needs a backup now, a link at FRUGAL_HOME/backup is refused (clean-up backups)."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".frugal-bridge").mkdir()
    (home / ".frugal-bridge" / ".frugal-bridge-home").write_text("x\n")
    ext = tmp_path / "ext"
    ext.mkdir()
    os.symlink(ext, home / ".frugal-bridge" / "backup")
    before = snap(home)
    with pytest.raises(SystemExit) as e:
        S.main(["setup.py", "install", "--global"])
    assert "0 files changed" in str(e.value) and snap(home) == before and list(ext.iterdir()) == []


def test_uninstall_through_a_linked_plugins_folder_keeps_everything(tmp_path, monkeypatch, capsys):
    """R13 MUST-3: a ~/.hermes/plugins that became a link to the owner's folder: uninstall deletes nothing there,
    not even compiled files."""
    home = _hermes_home(tmp_path, monkeypatch)
    assert run(capsys, "install", "--global")[0] == 0
    plug = home / ".hermes" / "plugins"
    other = tmp_path / "other-plugins"
    import shutil
    shutil.move(str(plug), other)
    os.symlink(other, plug)
    (other / "frugal-bridge" / "__pycache__").mkdir()
    (other / "frugal-bridge" / "__pycache__" / "mine.cpython-314.pyc").write_bytes(b"x")
    before = snap(other)
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert snap(other) == before


def test_pycache_is_removed_only_next_to_our_recorded_files(tmp_path, monkeypatch, capsys):
    """R13 MUST-3: a .pyc of the owner's own module in our plugin folder stays; ours goes with the plugin."""
    home = _hermes_home(tmp_path, monkeypatch)
    assert run(capsys, "install", "--global")[0] == 0
    pc = home / ".hermes" / "plugins" / "frugal-bridge" / "__pycache__"
    pc.mkdir()
    (pc / "__init__.cpython-314.pyc").write_bytes(b"ours")
    (pc / "mine.cpython-314.pyc").write_bytes(b"theirs")
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert (pc / "mine.cpython-314.pyc").exists() and not (pc / "__init__.cpython-314.pyc").exists()


def test_ledger_write_is_atomic(tmp_path, monkeypatch, capsys):
    """R13 MUST-4: a failure while writing the ledger leaves the old ledger and no temp file."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    assert run(capsys, "install", "--global")[0] == 0
    led = home / ".frugal-bridge" / "global.json"
    old = led.read_text()
    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(S.os, "replace", boom)
    with pytest.raises(BaseException):
        S.main(["setup.py", "install", "--global"])
    monkeypatch.undo()
    assert led.read_text() == old
    assert not [p for p in (home / ".frugal-bridge").iterdir() if p.name.startswith(".global.json.")]


def test_uninstall_without_a_ledger_refuses_or_deletes_nothing_unknown(tmp_path, monkeypatch, capsys):
    """R13/R15: a folder with files but no Frugal ledger is refused (exit 2, nothing changed), custom or default."""
    home = T._fake_home(tmp_path, monkeypatch)
    other = home / "work"
    other.mkdir()
    (other / "RULES.md").write_text("mine\n")
    monkeypatch.setenv("FRUGAL_HOME", str(other))
    assert run(capsys, "uninstall", "--global")[0] == 2 and (other / "RULES.md").read_text() == "mine\n"
    monkeypatch.delenv("FRUGAL_HOME")
    d = home / ".frugal-bridge"
    (d / "once").mkdir(parents=True)
    (d / "once" / "x").write_text("1")
    (d / "RULES.md").write_text("mine\n")
    assert run(capsys, "uninstall", "--global")[0] == 2
    assert (d / "RULES.md").exists() and (d / "once" / "x").exists()


# ---------------------------------------------------------------- Codex review round 15 (2.70)
def test_frugal_home_that_is_home_or_a_parent_is_refused_even_with_a_ledger(tmp_path, monkeypatch, capsys):
    """R15 MUST-2: FRUGAL_HOME = HOME (a stray global.json there proves nothing) or a parent of HOME is refused."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / "global.json").write_text("{}")
    (home / "once").mkdir()
    (home / "once" / "notes.txt").write_text("mine")
    before = snap(tmp_path)
    for fh in (home, tmp_path):
        monkeypatch.setenv("FRUGAL_HOME", str(fh))
        for a in ("install", "uninstall"):
            assert run(capsys, a, "--global", "--allow-frugal-home-outside-home")[0] == 2
    assert snap(tmp_path) == before


def test_uninstall_keeps_a_changed_rules_copy_a_changed_hook_and_foreign_once_files(tmp_path, monkeypatch, capsys):
    """R15 MUST-3: only what Frugal wrote and left unchanged goes."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    assert run(capsys, "install", "--global")[0] == 0
    d = home / ".frugal-bridge"
    (d / "RULES.md").write_text("my own rules\n")
    (d / "frugal_hook.py").write_text("# my own hook\n")
    (d / "once").mkdir(exist_ok=True)
    (d / "once" / "notes.txt").write_text("mine")
    (d / "once" / ("a" * 32)).write_text("")
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert (d / "RULES.md").read_text() == "my own rules\n" and (d / "frugal_hook.py").read_text() == "# my own hook\n"
    assert (d / "once" / "notes.txt").exists() and not (d / "once" / ("a" * 32)).exists()


def test_rules_copy_and_hook_that_are_not_ours_are_backed_up_before_overwrite(tmp_path, monkeypatch, capsys):
    """R15 MUST-5: an existing hook script or RULES.md that Frugal did not write is copied to backup/ first."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".frugal-bridge").mkdir()
    (home / ".frugal-bridge" / "global.json").write_text('{"frugal_bridge": 1}\n')
    (home / ".frugal-bridge" / "frugal_hook.py").write_text("# my own hook\n")
    assert run(capsys, "install", "--global")[0] == 0
    saved = [p for p in (home / ".frugal-bridge" / "backup").rglob("frugal_hook.py")]
    assert saved and saved[0].read_text() == "# my own hook\n"


def test_pycache_cleanup_matches_exact_compiled_names_only(tmp_path, monkeypatch, capsys):
    """R15 MUST-4: __init__.notes.txt next to our recorded __init__.py is not a compiled file of ours."""
    home = _hermes_home(tmp_path, monkeypatch)
    assert run(capsys, "install", "--global")[0] == 0
    pc = home / ".hermes" / "plugins" / "frugal-bridge" / "__pycache__"
    pc.mkdir()
    (pc / "__init__.notes.txt").write_text("mine")
    (pc / "__init__.cpython-314.pyc").write_bytes(b"ours")
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert (pc / "__init__.notes.txt").exists() and not (pc / "__init__.cpython-314.pyc").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_needs_the_ledger_folder_writable(tmp_path, monkeypatch, capsys):
    """R15 MUST-1: the ledger is replaced through a temp file beside it: a read-only folder stops the install."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    assert run(capsys, "install", "--global")[0] == 0
    d = home / ".frugal-bridge"
    d.chmod(0o555)
    before = snap(home)
    try:
        with pytest.raises(SystemExit) as e:
            S.main(["setup.py", "install", "--global"])
        assert "0 files changed" in str(e.value) and snap(home) == before
    finally:
        d.chmod(0o755)


# ---------------------------------------------------------------- Codex review round 16 (2.70)
LIVE_KEYS = ["base", "edits", "hermes_backend_prev", "made_dirs", "native_hooks", "orig", "skills_dirs", "tiers", "tools",
             "version", "written"]


def test_live_style_home_passes_gets_the_marker_and_keeps_its_folders(tmp_path, monkeypatch, capsys):
    """R16 MUST-1: a home with a legacy ledger (live keys), no marker, and other folders: install, uninstall and
    reinstall all work, the folders are untouched, the marker is added and never removed."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    fb = home / ".frugal-bridge"
    for d in ("chat-history", "user-messages", "scratch"):
        (fb / d).mkdir(parents=True)
        (fb / d / "keep.txt").write_text(d)
    (home / ".claude" / "agents").mkdir(parents=True)
    live_edits = {}
    for i in range(3):                                   # files that were there before Frugal (created False)
        f = home / ".claude" / "agents" / f"mine{i}.md"
        f.write_text(f"mine {i}\n")
        live_edits[str(f)] = {"fmt": "file", "tool": "claude-code", "sha": S.sha(f.read_text()), "created": False}
    for i in range(4):                                   # config edits of an older install, nothing left of Frugal in them
        f = home / ".claude" / f"cfg{i}.json"
        f.write_text("{}\n")
        live_edits[str(f)] = {"fmt": "json", "tool": "claude-code", "orig": "{}\n", "after": S.sha("{}\n"), "hooks": {},
                              "changes": [], "made": []}
    ledger = {k: {} for k in LIVE_KEYS}
    ledger.update({"version": "2.60", "base": "", "made_dirs": [], "native_hooks": [], "skills_dirs": [],
                   "written": {str(home / ".claude" / f"w{i}.md"): "a" * 64 for i in range(15)},
                   "edits": live_edits,
                   "tools": {"claude-code": {"file": str(home / ".claude" / "CLAUDE.md"), "mode": "append"}}})
    (fb / "global.json").write_text(json.dumps(ledger))
    snap_dirs = lambda: {d: (fb / d / "keep.txt").read_text() for d in ("chat-history", "user-messages", "scratch")}
    for step in ("install", "uninstall", "install"):
        code, out = run(capsys, step, "--global")
        assert code == 0, (step, out)
        assert snap_dirs() == {"chat-history": "chat-history", "user-messages": "user-messages", "scratch": "scratch"}
        assert (fb / ".frugal-bridge-home").is_file()


def test_bare_or_foreign_ledger_does_not_make_a_frugal_home(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    fb = home / "work"
    fb.mkdir()
    (fb / "global.json").write_text('{"tools": {}}')
    (fb / "data.txt").write_text("mine")
    monkeypatch.setenv("FRUGAL_HOME", str(fb))
    assert run(capsys, "install", "--global")[0] == 2 and not (fb / ".frugal-bridge-home").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_link_at_rules_copy_or_hook_is_refused_in_preflight(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    fb = home / ".frugal-bridge"
    fb.mkdir()
    (fb / ".frugal-bridge-home").write_text("x\n")
    ext = tmp_path / "ext.txt"
    ext.write_text("owner's\n")
    os.symlink(ext, fb / "frugal_hook.py")
    before = snap(home)
    with pytest.raises(SystemExit) as e:
        S.main(["setup.py", "install", "--global"])
    assert "is a link" in str(e.value) and ext.read_text() == "owner's\n" and snap(home) == before


def test_uninstall_keeps_hook_state_and_a_rules_copy_without_our_block(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    assert run(capsys, "install", "--global")[0] == 0
    fb = home / ".frugal-bridge"
    (fb / "hook-state.json").write_text("{}")
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert (fb / "hook-state.json").exists()
    d = S.Setup(str(tmp_path))
    assert not d.find_block("plain text, no block\n")


def test_edited_block_saves_never_overwrite_an_earlier_save(tmp_path):
    st = S.Setup(str(tmp_path))
    text = S.START.format(v="2.0") + "\nedited\n" + S.END + "\n"
    keep = str(tmp_path / "kept")
    a = st.keep_edited_block("/x/CLAUDE.md", text, ["other"], keep)
    b = st.keep_edited_block("/x/CLAUDE.md", text.replace("edited", "edited again"), ["other"], keep)
    assert a != b and "edited again" not in open(a).read() and "edited again" in open(b).read()


# ---------------------------------------------------------------- Codex review round 17 (2.70)
@pytest.mark.parametrize("mark", [True, 1.0, "1"])
def test_marker_in_the_ledger_must_be_the_int_one(tmp_path, monkeypatch, capsys, mark):
    home = T._fake_home(tmp_path, monkeypatch)
    fb = home / "work"
    fb.mkdir()
    (fb / "global.json").write_text(json.dumps({"frugal_bridge": mark}))
    (fb / "data.txt").write_text("mine")
    monkeypatch.setenv("FRUGAL_HOME", str(fb))
    assert run(capsys, "install", "--global")[0] == 2


def test_a_kit_identical_hook_alone_does_not_make_a_frugal_home(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    fb = home / "work"
    fb.mkdir()
    (fb / "frugal_hook.py").write_text(open(os.path.join(os.path.dirname(S.KIT), "adapter", "hooks", "frugal_hook.py")).read())
    (fb / "data.txt").write_text("mine")
    monkeypatch.setenv("FRUGAL_HOME", str(fb))
    assert run(capsys, "install", "--global")[0] == 2


def test_uninstall_keeps_a_once_file_with_content(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    assert run(capsys, "install", "--global")[0] == 0
    od = home / ".frugal-bridge" / "once"
    od.mkdir()
    (od / ("b" * 32)).write_text("")
    (od / ("c" * 32)).write_text("my notes")
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert not (od / ("b" * 32)).exists() and (od / ("c" * 32)).read_text() == "my notes"


def test_uninstall_keeps_files_in_a_redirected_skills_folder(tmp_path, monkeypatch, capsys):
    """R17 MUST-3: ~/.claude/skills moved and replaced by a link to another folder holding identical files: the
    recorded sha matches but the real place is not where Frugal wrote, so nothing is deleted there."""
    import shutil
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    assert run(capsys, "install", "--global")[0] == 0
    other = tmp_path / "other-skills"
    shutil.copytree(home / ".claude" / "skills", other)
    shutil.rmtree(home / ".claude" / "skills")
    os.symlink(other, home / ".claude" / "skills")
    before = snap(other)
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert snap(other) == before


def test_link_at_the_home_marker_is_refused_in_preflight(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    fb = home / ".frugal-bridge"
    fb.mkdir()
    ext = tmp_path / "ext.txt"
    ext.write_text("owner's\n")
    os.symlink(ext, fb / ".frugal-bridge-home")
    (fb / "global.json").write_text('{"frugal_bridge": 1}')
    before = snap(home)
    for a in ("install", "uninstall"):
        code, out = run(capsys, a, "--global")
        assert code == 2 and "is a link" in out
    assert ext.read_text() == "owner's\n" and snap(home) == before


# ---------------------------------------------------------------- Codex review round 18 (2.70)
def _legacy_home(tmp_path, monkeypatch, ledger):
    home = T._fake_home(tmp_path, monkeypatch)
    fb = home / "work"
    fb.mkdir()
    (fb / "global.json").write_text(json.dumps(ledger))
    (fb / "data.txt").write_text("mine")
    monkeypatch.setenv("FRUGAL_HOME", str(fb))
    return home, fb


def test_foreign_ledger_with_tool_entries_is_not_a_frugal_home(tmp_path, monkeypatch, capsys):
    _legacy_home(tmp_path, monkeypatch, {"version": "1", "tools": {"editor": {"tool": "editor"}}})
    assert run(capsys, "install", "--global")[0] == 2


def test_hermes_only_legacy_ledger_passes(tmp_path, monkeypatch, capsys):
    home, _ = _legacy_home(tmp_path, monkeypatch, {"tools": {}, "copied": {"hermes": {"home": "/h", "plugin": "/h/plugins/frugal-bridge"}}})
    (home / ".claude").mkdir()
    assert run(capsys, "install", "--global")[0] == 0


def test_marker_link_is_refused_for_uninstall_too(tmp_path, monkeypatch, capsys):
    home, fb = _legacy_home(tmp_path, monkeypatch, {"frugal_bridge": 1})
    os.symlink(tmp_path / "ext", fb / ".frugal-bridge-home")
    assert run(capsys, "uninstall", "--global")[0] == 2


def test_skill_behind_a_link_without_a_real_path_record_is_not_ours(tmp_path, monkeypatch, capsys):
    """R18 MUST-1: a recorded sha behind a link, no written_real: the file is not ours, so it is not overwritten
    and not recorded as ours again."""
    import shutil
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    assert run(capsys, "install", "--global")[0] == 0
    led = home / ".frugal-bridge" / "global.json"
    d = json.load(open(led))
    d.pop("written_real", None)
    led.write_text(json.dumps(d))
    other = tmp_path / "other-skills"
    sk = sorted(os.listdir(os.path.join(S.KIT, "skills")))[0]
    shutil.copytree(home / ".claude" / "skills", other)
    (other / sk / "SKILL.md").write_text(open(os.path.join(S.KIT, "skills", sk, "SKILL.md")).read() + "\n")
    d["written"][str(home / ".claude" / "skills" / sk / "SKILL.md")] = S.sha((other / sk / "SKILL.md").read_bytes())
    led.write_text(json.dumps(d))
    shutil.rmtree(home / ".claude" / "skills")
    os.symlink(other, home / ".claude" / "skills")
    mine = (other / sk / "SKILL.md").read_text()
    assert run(capsys, "install", "--global")[0] == 0
    assert (other / sk / "SKILL.md").read_text() == mine


def test_preflight_dangling_link_at_a_skills_folder_changes_nothing(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    os.symlink(tmp_path / "nowhere", home / ".claude" / "skills")
    before = snap(home)
    with pytest.raises(SystemExit) as e:
        S.main(["setup.py", "install", "--global"])
    assert "leads nowhere" in str(e.value) and snap(home) == before


def test_uninstall_keeps_an_unchanged_file_that_was_there_before_frugal(tmp_path, monkeypatch, capsys):
    """R18 MUST-5: a file we 'wrote' that already held the same bytes (created False) stays on uninstall."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    ag = home / ".codex" / "agents"
    ag.mkdir()
    probe = run(capsys, "install", "--global")
    assert probe[0] == 0
    assert run(capsys, "uninstall", "--global")[0] == 0
    f = ag / "frugal-top.toml"
    assert not f.exists()                         # created by us: removed
    assert run(capsys, "install", "--global")[0] == 0
    txt = f.read_text()
    assert run(capsys, "uninstall", "--global")[0] == 0
    f.write_text(txt)                             # the owner puts the identical file back before the next install
    assert run(capsys, "install", "--global")[0] == 0
    led = json.load(open(home / ".frugal-bridge" / "global.json"))
    assert led["edits"][str(f)]["created"] is False
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert f.exists()


# ---------------------------------------------------------------- Codex review round 19 (2.70)
def test_dangling_link_at_the_rules_file_is_refused(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    shared = tmp_path / "shared"
    shared.mkdir()
    os.symlink(shared / "missing.md", home / ".claude" / "CLAUDE.md")
    before = snap(home)
    with pytest.raises(SystemExit) as e:
        S.main(["setup.py", "install", "--global"])
    assert "leads nowhere" in str(e.value) and snap(home) == before and not (shared / "missing.md").exists()


def test_write_replaces_atomically_keeps_links_and_modes(tmp_path, monkeypatch):
    real = tmp_path / "real.json"
    real.write_text("old\n")
    real.chmod(0o640)
    link = tmp_path / "link.json"
    os.symlink(real, link)
    S.write(str(link), "new\n")
    assert os.path.islink(link) and real.read_text() == "new\n" and (real.stat().st_mode & 0o777) == 0o640
    monkeypatch.setattr(S.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        S.write(str(link), "newer\n")
    monkeypatch.undo()
    assert real.read_text() == "new\n" and sorted(p.name for p in tmp_path.iterdir()) == ["link.json", "real.json"]


def test_own_file_upgrades_a_recorded_unchanged_file_even_with_created_false(tmp_path, monkeypatch, capsys):
    """R20: bytes equal to the recorded sha are Frugal's text (created False after a lost ledger): updated on install,
    kept on uninstall (only created=True files are deleted); bytes that differ from the record are kept."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    assert run(capsys, "install", "--global")[0] == 0
    f = home / ".codex" / "agents" / "frugal-top.toml"
    new = f.read_text()
    led = home / ".frugal-bridge" / "global.json"
    d = json.load(open(led))
    f.write_text("an older tier text\n")
    d["edits"][str(f)].update({"sha": S.sha("an older tier text\n"), "created": False})
    led.write_text(json.dumps(d))
    assert run(capsys, "install", "--global")[0] == 0
    assert f.read_text() == new                                   # upgraded
    f.write_text("my own tier text\n")                            # differs from the record: the owner's
    assert run(capsys, "install", "--global")[0] == 0
    assert f.read_text() == "my own tier text\n"
    f.write_text(new)
    d = json.load(open(led))
    d["edits"][str(f)].update({"sha": S.sha(new), "created": False})
    led.write_text(json.dumps(d))
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert f.exists()


def test_uninstall_keeps_plugin_files_that_were_there_before_and_empty_folders_not_ours(tmp_path, monkeypatch, capsys):
    home = _hermes_home(tmp_path, monkeypatch)
    pdir = home / ".hermes" / "plugins" / "frugal-bridge"
    pdir.mkdir(parents=True)
    src = os.path.join(os.path.dirname(S.KIT), "adapter", "plugin", "frugal-bridge", "plugin.yaml")
    (pdir / "plugin.yaml").write_text(open(src).read())              # a manual install of the same release
    assert run(capsys, "install", "--global")[0] == 0
    (pdir / "local-overrides").mkdir()
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert (pdir / "plugin.yaml").exists() and (pdir / "local-overrides").is_dir()
    assert not (pdir / "__init__.py").exists()


def test_preflight_planning_error_is_a_clear_failure(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    real = S.HOSTS.tier_files
    def boom(t, table):
        if t == "codex":
            raise RuntimeError("odd config")
        return real(t, table)
    monkeypatch.setattr(S.HOSTS, "tier_files", boom)
    before = snap(home)
    with pytest.raises(SystemExit) as e:
        S.main(["setup.py", "install", "--global"])
    assert "cannot plan codex: odd config" in str(e.value) and snap(home) == before


def test_legacy_plugin_evidence_matches_path_components(tmp_path, monkeypatch, capsys):
    _legacy_home(tmp_path, monkeypatch, {"copied": {"x": {"plugin": "/work/not-frugal-bridge-backup"}}})
    assert run(capsys, "install", "--global")[0] == 2


# ---------------------------------------------------------------- Codex review round 21 (2.70)
@pytest.mark.parametrize("content", ["{}\n", '{"model": "x"}\n'])
def test_uninstall_never_touches_another_config_dir_than_the_recorded_one(tmp_path, monkeypatch, capsys, content):
    """R21 item 5: install with CLAUDE_CONFIG_DIR=A, uninstall with CLAUDE_CONFIG_DIR=B: B stays byte-identical."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    A, B = tmp_path / "A", tmp_path / "B"
    A.mkdir(); B.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(A))
    assert run(capsys, "install", "--global")[0] == 0
    (B / "settings.json").write_text(content)
    (B / "skills" / "frugal-handoff").mkdir(parents=True)
    (B / "skills" / "frugal-handoff" / "SKILL.md").write_text(open(os.path.join(S.KIT, "skills", "frugal-handoff", "SKILL.md")).read())
    (B / "CLAUDE.md").write_text("# mine\n")
    before = snap(B)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(B))
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert snap(B) == before
    assert not (A / "agents" / "frugal-top.md").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_preflight_needs_the_real_folder_of_a_linked_file_writable(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "real.md").write_text("# mine\n")
    os.symlink(shared / "real.md", home / ".claude" / "CLAUDE.md")
    shared.chmod(0o555)
    before = snap(home)
    try:
        with pytest.raises(SystemExit) as e:
            S.main(["setup.py", "install", "--global"])
        assert "0 files changed" in str(e.value) and snap(home) == before
    finally:
        shared.chmod(0o755)


def test_a_planning_error_in_a_config_edit_is_a_preflight_failure(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    (home / ".claude" / "settings.json").write_text("{}\n")
    monkeypatch.setattr(S.HOSTS, "json_apply", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("odd json")))
    before = snap(home)
    with pytest.raises(SystemExit) as e:
        S.main(["setup.py", "install", "--global"])
    assert "cannot plan the edit" in str(e.value) and snap(home) == before


def test_new_files_are_written_atomically(tmp_path, monkeypatch):
    monkeypatch.setattr(S.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        S.write(str(tmp_path / "new.txt"), "x\n")
    monkeypatch.undo()
    assert list(tmp_path.iterdir()) == []
    S.write(str(tmp_path / "new.txt"), "x\n")
    assert (tmp_path / "new.txt").read_text() == "x\n" and (tmp_path / "new.txt").stat().st_mode & 0o044


def test_a_failed_recovery_ledger_write_is_reported(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    monkeypatch.setattr(S, "write_atomic", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        S.main(["setup.py", "install", "--global"])
    assert "WARNING" in capsys.readouterr().err


def test_install_checkpoints_the_ledger_before_the_later_steps(tmp_path, monkeypatch, capsys):
    """R21 item 4: a crash in the rules step still leaves a ledger written after the first step (hook, tier files)."""
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir()
    calls = []
    real = S.write_atomic
    def counting(p, text):
        calls.append(p)
        if len(calls) > 1:
            raise OSError("disk full")                    # every later save fails, even the recovery one
        return real(p, text)
    monkeypatch.setattr(S, "write_atomic", counting)
    monkeypatch.setattr(S.GlobalSetup, "_wire_rules", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("crash")))
    with pytest.raises(RuntimeError):
        S.main(["setup.py", "install", "--global"])
    led = json.load(open(home / ".frugal-bridge" / "global.json"))
    assert led["frugal_bridge"] == 1 and led["written"]


def test_a_folder_that_was_there_before_is_not_removed_by_the_skill_cleanup(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    (home / ".claude").mkdir(); (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('model = "gpt-6-luna"\n')
    assert run(capsys, "install", "--global")[0] == 0
    own = home / ".codex" / "skills" / "frugal-handoff"
    led = home / ".frugal-bridge" / "global.json"
    d = json.load(open(led))
    d["made_dirs"] = [x for x in d.get("made_dirs", []) if x != str(own)]      # it was there before Frugal
    led.write_text(json.dumps(d))
    (home / ".gemini").mkdir()
    (home / ".agents" / "skills").mkdir(parents=True)
    assert run(capsys, "install", "--global")[0] == 0
    assert own.is_dir() and not (own / "SKILL.md").exists()


def test_a_missing_plugin_source_is_a_preflight_failure(tmp_path, monkeypatch, capsys):
    import shutil
    src = tmp_path / "src"
    shutil.copytree(os.path.dirname(S.KIT) + "/adapter", src / "adapter", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    shutil.rmtree(src / "adapter" / "plugin" / "frugal-tiers")
    monkeypatch.setattr(S, "ROOT", str(src))
    home = _hermes_home(tmp_path, monkeypatch)
    before = snap(home)
    with pytest.raises(SystemExit) as e:
        S.main(["setup.py", "install", "--global"])
    assert "cannot read the plugin source" in str(e.value) and snap(home) == before


# ---------------------------------------------------------------- round 21b
def _old_ledger_home(tmp_path, monkeypatch, tools, **extra):
    home = T._fake_home(tmp_path, monkeypatch)
    fb = home / ".frugal-bridge"
    fb.mkdir()
    (fb / "USER.md").write_text("x\n")
    (fb / "global.json").write_text(json.dumps({"version": "2.60", "tools": tools, **extra}))
    return home, fb


def test_uninstall_skips_a_base_folder_recorded_as_a_rules_file_home(tmp_path, monkeypatch, capsys):
    base = tmp_path / "base"
    (base / "skills" / "frugal-handoff").mkdir(parents=True)
    kit_text = open(os.path.join(S.KIT, "skills", "frugal-handoff", "SKILL.md")).read()
    (base / "skills" / "frugal-handoff" / "SKILL.md").write_text(kit_text)
    (base / "settings.json").write_text("{}\n")
    (base / "AGENTS.md").write_text("# base\n" + S.START.format(v="2.0") + "\nrules\n" + S.END + "\n")
    _old_ledger_home(tmp_path, monkeypatch, {"claude-code": {"file": str(base / "AGENTS.md"), "mode": "append", "block_sha": []}})
    before = snap(base)
    code, out = run(capsys, "uninstall", "--global")
    assert code == 0
    assert (base / "settings.json").exists() and (base / "skills" / "frugal-handoff" / "SKILL.md").read_text() == kit_text
    assert "no recorded folder for claude-code: skipped" in out


def test_live_shaped_old_ledger_resolves_each_home(tmp_path, monkeypatch, capsys):
    home = T._fake_home(tmp_path, monkeypatch)
    ccd, cxh, hmh = tmp_path / "cc", tmp_path / "cx", tmp_path / "hm"
    for d in (ccd, cxh, hmh):
        d.mkdir()
    (ccd / "settings.json").write_text("{}\n")
    (cxh / "config.toml").write_text("\n")
    (hmh / "config.yaml").write_text("\n")
    fb = home / ".frugal-bridge"
    fb.mkdir()
    (fb / "global.json").write_text(json.dumps({"version": "2.60", "tools": {
        "claude-code": {"file": str(ccd / "CLAUDE.md"), "mode": "append", "block_sha": []},
        "codex": {"file": str(cxh / "AGENTS.md"), "mode": "append", "block_sha": []},
        "hermes": {"file": str(hmh / "SOUL.md"), "mode": "append", "block_sha": [], "plugin": str(hmh / "plugins" / "frugal-bridge")}}}))
    st = S.GlobalSetup()
    st.r = st.reg()
    seen = {}
    real = S.GlobalSetup.remove_copy
    def spy(self, dst, src, written, home=None, plugin=False):
        seen.setdefault(str(home), 0)
        return real(self, dst, src, written, home, plugin)
    monkeypatch.setattr(S.GlobalSetup, "remove_copy", spy)
    assert run(capsys, "uninstall", "--global")[0] == 0
    assert {str(ccd), str(cxh), str(hmh)} <= set(seen), seen
