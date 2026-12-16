"""Per-tool rows of the host table: fake HOME + fake binaries, every tool's own config format, install ->
check -> re-run (byte-identical) -> uninstall (byte-identical), the values written for helper tiers (model AND
effort), hooks per tool, and no double rules block when a base is present or tools share files."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fakehome as FH  # noqa: E402

spec = importlib.util.spec_from_file_location("fb_setup_hosts", os.path.join(HERE, "setup.py"))
S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
HOSTS = S.HOSTS
ALL = [t for t in HOSTS.H]


@pytest.fixture
def home(_isolated_home):
    return _isolated_home


def install(*hosts):
    args = ["setup.py", "install", "--global"] + (["--hosts", ",".join(hosts)] if hosts else [])
    return S.main(args)


def read(home, rel):
    p = os.path.join(str(home), rel)
    return open(p).read() if os.path.exists(p) else None


def fm(text):
    """Frontmatter of an agent file -> dict (values are JSON-quoted by setup)."""
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return {k: json.loads(v) for k, v in (ln.split(": ", 1) for ln in m.group(1).splitlines())}


# ------------------------------------------------------------------ every row: install -> check -> rerun -> uninstall
@pytest.mark.parametrize("tool", ALL)
def test_row_install_check_rerun_uninstall_byte_identical(tool, home, monkeypatch, capsys):
    FH.build(home, [tool], monkeypatch, S, HOSTS)
    before, before_dirs = FH.snapshot(home), FH.dirs(home)
    assert install(tool) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert f"skipped {tool}" not in out
    rep = S.GlobalSetup().check()
    assert rep.startswith("OK"), rep
    snap = FH.snapshot(home)
    assert install(tool) == 0
    assert FH.snapshot(home) == snap                                    # idempotent, byte for byte
    assert S.main(["setup.py", "uninstall", "--global"]) == 0
    assert FH.snapshot(home) == before                                  # every byte of the user's files back
    assert FH.dirs(home) == before_dirs                                 # and no folder left behind


@pytest.mark.parametrize("tool", ALL)
def test_row_rules_loaded_once(tool, home, monkeypatch):
    FH.build(home, [tool], monkeypatch, S, HOSTS)
    assert install(tool) == 0
    info = S.GlobalSetup().reg()["tools"].get(tool)
    if tool in ("hermes", "openclaw"):
        assert info and info["file"].endswith(("SOUL.md", "workspace/AGENTS.md"))
    if HOSTS.H[tool]["rules"] is None:                                  # Cursor: no rules file, the hook brings them
        assert info["rules_copy"].endswith("RULES.md")
        assert "frugal-bridge:start" in open(info["rules_copy"]).read()
        return
    if HOSTS.H[tool]["rules"] == "aider-read":
        y = read(home, ".aider.conf.yml")
        assert y.startswith("model: sonnet\nread:\n") and "RULES.md" in y and "CONVENTIONS.md" in y
        return
    txt = open(info["file"]).read()
    assert txt.count("frugal-bridge:start") == 1
    assert "## Helper tiers here" in txt


def test_shared_skill_that_is_a_link_is_never_followed(home, monkeypatch):
    """~/.agents/skills/<skill> can be a link into a knowledge base's own skills folder: that file is not ours to
    remove (2026-11-23: an install deleted the base's frugal-delegate/SKILL.md through the link, then crashed)."""
    real = home / "base" / "skills" / "frugal-delegate"
    real.mkdir(parents=True)
    text = open(os.path.join(KIT_SKILLS, "frugal-delegate", "SKILL.md")).read()
    real.joinpath("SKILL.md").write_text(text)
    shared = home / ".agents" / "skills"
    shared.mkdir(parents=True)
    (shared / "frugal-delegate").symlink_to(real)
    FH.build(home, ["codex"], monkeypatch, S, HOSTS)
    assert install("codex") == 0
    assert real.joinpath("SKILL.md").read_text() == text
    assert (shared / "frugal-delegate").is_symlink()


def test_detection_binary_or_own_config_not_shared_dirs(home, monkeypatch):
    monkeypatch.setattr(S.shutil, "which", lambda b: None)
    (home / ".gemini").mkdir()
    (home / ".gemini" / "settings.json").write_text("{}")             # Antigravity makes these too
    (home / ".config").mkdir(); (home / ".agents").mkdir()
    assert "gemini" not in S.GlobalSetup().detect()
    (home / ".gemini" / "antigravity-ide").mkdir()
    assert "antigravity" in S.GlobalSetup().detect() and "gemini" not in S.GlobalSetup().detect()
    monkeypatch.setattr(S.shutil, "which", lambda b: "/x/gemini" if b == "gemini" else None)
    assert "gemini" in S.GlobalSetup().detect()


def test_explicit_hosts_only_installed(home, monkeypatch, capsys):
    FH.build(home, ["claude-code"], monkeypatch, S, HOSTS)
    assert install("claude-code", "gemini", "zed") == 0
    out = capsys.readouterr().out
    assert "skipped gemini: not installed" in out and "skipped zed: not installed" in out
    assert not (home / ".gemini").exists() and not (home / ".config" / "zed").exists()


# ------------------------------------------------------------------ all tools at once
def test_all_tools_install_uninstall_byte_identical(home, monkeypatch, capsys):
    FH.build(home, ALL, monkeypatch, S, HOSTS)
    before, before_dirs = FH.snapshot(home), FH.dirs(home)
    assert install() == 0, capsys.readouterr().out
    rep = S.GlobalSetup().check()
    assert rep.startswith("OK"), rep
    snap = FH.snapshot(home)
    assert install() == 0
    assert FH.snapshot(home) == snap
    # every rules file holds exactly one Frugal block, and no tool loads two of them
    for rel, text in snap.items():
        assert text.count(b"frugal-bridge:start") <= 1, rel
    assert S.main(["setup.py", "uninstall", "--global"]) == 0
    assert FH.snapshot(home) == before
    assert FH.dirs(home) == before_dirs


def test_shared_files_load_once(home, monkeypatch):
    FH.build(home, ["claude-code", "kilo", "devin", "warp", "droid", "cline", "crush", "amp", "gemini", "antigravity"],
             monkeypatch, S, HOSTS)
    assert install() == 0
    tools = S.GlobalSetup().reg()["tools"]
    assert tools["kilo"]["via"] == "claude-code" and tools["devin"]["via"] == "claude-code"
    assert tools["droid"]["via"] == "warp" and tools["cline"]["via"] == "warp"
    assert tools["antigravity"]["same_as"] == "gemini"
    assert not (home / ".config" / "kilo" / "AGENTS.md").exists()
    assert not (home / ".factory" / "AGENTS.md").exists() and not (home / ".cline" / "rules").exists()
    assert not (home / ".config" / "AGENTS.md").exists()               # read by Crush AND Amp: never written
    assert read(home, ".agents/AGENTS.md").count("frugal-bridge:start") == 1
    # skills: once in the shared folder, Claude Code's own folder for Claude Code
    assert (home / ".agents" / "skills" / "frugal-delegate" / "SKILL.md").exists()
    assert (home / ".claude" / "skills" / "frugal-delegate" / "SKILL.md").exists()
    assert not (home / ".config" / "kilo" / "skills").exists()


def test_base_present_one_block_after_base(home, monkeypatch, tmp_path):
    b = tmp_path / "kb"; b.mkdir()
    (b / ".kits.json").write_text(json.dumps({"kits": {"base-folder": {"version": "1"}},
                                              "slots": {"user": "wiki/me/", "now": "hot.md"}}))
    blk = f"<!-- base-folder:start v2 -->\nPath: {b}\n<!-- base-folder:end -->"
    tools = ["claude-code", "codex", "qwen", "kiro", "grok", "zed", "junie"]
    FH.build(home, tools, monkeypatch, S, HOSTS)
    base_files = {"claude-code": ".claude/CLAUDE.md", "codex": ".codex/AGENTS.md", "qwen": ".qwen/QWEN.md",
                  "kiro": ".kiro/steering/skeleton-base.md", "grok": ".grok/AGENTS.md", "zed": ".config/zed/AGENTS.md",
                  "junie": ".junie/AGENTS.md"}
    for t, rel in base_files.items():
        p = home / rel; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text((p.read_text() if p.exists() else "") + blk + "\n")
    before = FH.snapshot(home)
    assert install(*tools) == 0
    reg = S.GlobalSetup().reg()
    for t, rel in base_files.items():
        txt = read(home, rel)
        assert reg["tools"][t]["file"] == str(home / rel), t              # the base's file, not a second one
        assert txt.count("frugal-bridge:start") == 1 and txt.index("base-folder:end") < txt.index("frugal-bridge:start")
    assert not (home / ".kiro" / "steering" / "frugal-bridge.md").exists()
    assert not (home / ".grok" / "rules").exists()
    assert S.GlobalSetup().check().startswith("OK")
    assert S.main(["setup.py", "uninstall", "--global"]) == 0
    assert FH.snapshot(home) == before


def test_caps(home, monkeypatch):
    FH.build(home, ["hermes"], monkeypatch, S, HOSTS)
    (home / ".hermes" / "SOUL.md").write_text("x" * 19000 + "\n")
    assert install("hermes") == 1
    rep = S.GlobalSetup().check()
    assert "over 20000 chars" in rep and rep.startswith("PROBLEMS")


def test_hermes_cap_from_its_config(home, monkeypatch):
    FH.build(home, ["hermes"], monkeypatch, S, HOSTS)
    (home / ".hermes" / "config.yaml").write_text("model: x\ncontext_file_max_chars: 48000  # set by the owner\n")
    (home / ".hermes" / "SOUL.md").write_text("x" * 21000 + "\n")
    install("hermes")
    rep = S.GlobalSetup().check()
    assert "over 20000 chars" not in rep and "over 48000" not in rep
    (home / ".hermes" / "SOUL.md").write_text("x" * 49000 + "\n")
    install("hermes")
    assert "over 48000 chars (context_file_max_chars in config.yaml)" in S.GlobalSetup().check()


def test_codex_override_file_wins(home, monkeypatch):
    FH.build(home, ["codex"], monkeypatch, S, HOSTS)
    (home / ".codex" / "AGENTS.override.md").write_text("override\n")
    assert install("codex") == 0
    assert read(home, ".codex/AGENTS.override.md").count("frugal-bridge:start") == 1
    assert not (home / ".codex" / "AGENTS.md").exists()


def test_never_creates_identity_files(home, monkeypatch):
    FH.build(home, ["hermes", "openclaw"], monkeypatch, S, HOSTS)
    os.remove(home / ".hermes" / "SOUL.md"); os.remove(home / ".openclaw" / "workspace" / "AGENTS.md")
    assert install("hermes", "openclaw") == 0
    assert not (home / ".hermes" / "SOUL.md").exists() and not (home / ".openclaw" / "workspace" / "AGENTS.md").exists()
    assert set(S.GlobalSetup().reg()["needs_user"]) == {"hermes", "openclaw"}


# ------------------------------------------------------------------ helper tiers: model AND effort per tool
TABLE = HOSTS.load_tiers(HERE)


def expect(tier, fam="anthropic"):
    e = TABLE[tier][fam]
    return e["id"], e.get("effort") or TABLE[tier]["effort"]


def test_tier_values_claude(home, monkeypatch):
    FH.build(home, ["claude-code"], monkeypatch, S, HOSTS)
    assert install("claude-code") == 0
    got = {n: fm(read(home, f".claude/agents/{n}.md")) for n in ("frugal-cheap", "frugal-mid", "frugal-mid-writing", "frugal-top")}
    assert {n: (v["model"], v["effort"]) for n, v in got.items()} == {
        "frugal-cheap": ("claude-haiku-5-5", "medium"), "frugal-mid": ("claude-sonnet-5-5", "medium"),
        "frugal-mid-writing": ("claude-sonnet-5-5", "high"), "frugal-top": ("claude-opus-5-5", "medium")}
    # the exact model of tiers.json (Anthropic id form), never the family alias: a real run showed Claude Code's
    # `haiku` alias running an older Haiku than the table's cheap model
    for n, v in got.items():
        assert v["model"] == expect(n.replace("frugal-", "").replace("mid-writing", "mid"))[0].replace(".", "-")
    txt = read(home, ".claude/CLAUDE.md")
    assert "`frugal-cheap` = claude-haiku-5-5, effort medium" in txt
    assert "`frugal-mid-writing` = claude-sonnet-5-5, effort high" in txt
    assert "older model" in txt                       # the alias fallback is named as second choice


def test_tier_values_codex(home, monkeypatch):
    FH.build(home, ["codex"], monkeypatch, S, HOSTS)
    assert install("codex") == 0
    for n, tier, eff in (("frugal-cheap", "cheap", None), ("frugal-mid", "mid", None),
                         ("frugal-mid-writing", "mid", "high"), ("frugal-top", "top", None)):
        t = read(home, f".codex/agents/{n}.toml")
        mid, e = expect(tier, "openai")
        assert f'model = "{mid}"' in t and f'model_reasoning_effort = "{eff or e}"' in t and f'name = "{n}"' in t
    assert 'model_reasoning_effort = "high"' in read(home, ".codex/agents/frugal-top.toml")   # tiers.json: openai top high


@pytest.mark.parametrize("tool,path,check", [
    ("cursor", ".cursor/agents/{n}.md", lambda f, m, e: f["model"] == f"{m}[effort={e}]"),
    ("droid", ".factory/droids/{n}.md", lambda f, m, e: f["model"] == m and f["reasoningEffort"] == e),
    ("junie", ".junie/agents/{n}.md", lambda f, m, e: f["model"] == HOSTS.claude_alias(m) and f["reasoningLevel"] == e),
    ("kilo", ".config/kilo/agents/{n}.md", lambda f, m, e: f["model"] == "anthropic/" + m.replace(".", "-")
     and f["reasoningEffort"] == e and f["mode"] == "subagent"),
    ("opencode", ".config/opencode/agents/{n}.md", lambda f, m, e: f["model"] == "anthropic/" + m.replace(".", "-")
     + ("" if e == "medium" else "#" + e) and f["mode"] == "subagent"),
    ("copilot", ".copilot/agents/{n}.agent.md", lambda f, m, e: f["model"] == m),
    ("devin", ".config/devin/agents/{n}.md", lambda f, m, e: f["model"] == m and "effort" not in f),
])
def test_tier_values_agent_files(tool, path, check, home, monkeypatch):
    FH.build(home, [tool], monkeypatch, S, HOSTS)
    assert install(tool) == 0
    for n, tier, eff in HOSTS.TIER_AGENTS:
        mid, e = expect(tier)
        if tool == "devin" and n == "mid-writing":                      # no effort field: no extra agent
            assert read(home, path.format(n="frugal-mid-writing")) is None
            continue
        f = fm(read(home, path.format(n=f"frugal-{n}")))
        assert check(f, mid, eff or e), (tool, n, f)


def test_tier_values_copilot_effort_setting(home, monkeypatch):
    FH.build(home, ["copilot"], monkeypatch, S, HOSTS)
    assert install("copilot") == 0
    st = json.loads(read(home, ".copilot/settings.json"))
    assert st["theme"] == "dim"
    assert st["subagents"]["agents"]["frugal-mid-writing"] == {"model": expect("mid")[0], "effortLevel": "high"}
    assert st["subagents"]["agents"]["frugal-cheap"]["effortLevel"] == "medium"


def test_tier_values_gemini_thinking_level(home, monkeypatch):
    FH.build(home, ["gemini"], monkeypatch, S, HOSTS)
    assert install("gemini") == 0
    st = read(home, ".gemini/settings.json")
    assert "// my comment" in st                                         # comments kept (text insert)
    d = json.loads(HOSTS.strip_jsonc(st))
    lv = {o["match"]["overrideScope"]: o["modelConfig"]["generateContentConfig"]["thinkingConfig"]["thinkingLevel"]
          for o in d["modelConfigs"]["overrides"]}
    assert lv == {"frugal-cheap": "MEDIUM", "frugal-top": "MEDIUM"}      # google has no mid row in ROUTING.md
    assert fm(read(home, ".gemini/agents/frugal-cheap.md"))["model"] == expect("cheap", "google")[0]
    assert not (home / ".gemini" / "agents" / "frugal-mid.md").exists()


def test_tier_values_qwen_grades_kiro_goose_grok(home, monkeypatch):
    FH.build(home, ["qwen", "kiro", "goose", "grok"], monkeypatch, S, HOSTS)
    assert install("qwen", "kiro", "goose", "grok") == 0
    g = json.loads(read(home, ".qwen/settings.json"))["agents"]["modelGrades"]
    assert g == {"frugal-cheap": expect("cheap")[0], "frugal-mid": expect("mid")[0], "frugal-top": expect("top")[0]}
    k = json.loads(read(home, ".kiro/agents/frugal-top.json"))
    assert k["model"] == expect("top")[0] and not any("effort" in key.lower() for key in k)
    r = read(home, ".config/goose/recipes/frugal-cheap.yaml")
    assert 'goose_model: "claude-haiku-5-5"' in r and 'goose_provider: "anthropic"' in r
    t = read(home, ".grok/config.toml")
    assert t.startswith('[models]\ndefault = "claude-sonnet-5.5"\n')
    assert f'explore = "{expect("cheap")[0]}"  # frugal-bridge' in t and f'plan = "{expect("top")[0]}"' in t


def test_tier_rules_openclaw_zed(home, monkeypatch):
    FH.build(home, ["openclaw", "zed"], monkeypatch, S, HOSTS)
    assert install("openclaw", "zed") == 0
    oc = read(home, ".openclaw/workspace/AGENTS.md")
    assert f"cheap = model `{expect('cheap')[0]}`, thinking `medium`" in oc
    assert f"top = model `{expect('top', 'openai')[0]}`, thinking `high`" in oc
    assert "mid-writing = model" in oc and "thinking `high`" in oc
    assert "effort is not per helper here" in read(home, ".config/zed/AGENTS.md")


def test_no_tier_for_unmapped_family(home, monkeypatch, capsys):
    FH.build(home, ["grok"], monkeypatch, S, HOSTS)
    (home / ".grok" / "config.toml").write_text('[models]\ndefault = "grok-5"\n')
    assert install("grok") == 0
    assert "not in ROUTING.md families" in capsys.readouterr().out
    assert read(home, ".grok/config.toml") == '[models]\ndefault = "grok-5"\n'
    assert "No per-helper model or effort" in read(home, ".grok/rules/frugal-bridge.md")


def test_effort_never_low_or_above_high(home, monkeypatch):
    FH.build(home, ALL, monkeypatch, S, HOSTS)
    assert install() == 0
    for rel, text in FH.snapshot(home).items():
        t = text.decode(errors="replace")
        if "frugal" in rel and ("agents" in rel or "droids" in rel or "recipes" in rel):
            assert not re.search(r"effort\W+\s*(low|xhigh|max)|reasoningLevel\W+(low)|thinkingLevel\W+LOW", t, re.I), rel
    for t, ti in S.GlobalSetup().reg()["tiers"].items():
        for _, _, e, _ in ti["rows"]:
            assert e in (None, "medium", "high"), (t, e)


# ------------------------------------------------------------------ hooks per tool
def hook_cmds(text):
    return re.findall(r'python3 \\?"[^"\\]*frugal_hook\.py\\?" --tool ([\w-]+) --event (\w+)', text)


@pytest.mark.parametrize("tool,rel,want", [
    ("claude-code", ".claude/settings.json", {("claude-code", "start"), ("claude-code", "prompt"),
                                              ("claude-code", "post_tool"), ("claude-code", "usage")}),
    ("codex", ".codex/hooks.json", {("codex", "start"), ("codex", "prompt"), ("codex", "post_tool"), ("codex", "usage")}),
    ("gemini", ".gemini/settings.json", {("gemini", "start"), ("gemini", "prompt"), ("gemini", "post_tool")}),
    ("qwen", ".qwen/settings.json", {("qwen", "start"), ("qwen", "prompt")}),
    ("junie", ".junie/config.json", {("junie", "start"), ("junie", "prompt"), ("junie", "post_tool")}),
    ("droid", ".factory/settings.json", {("droid", "start"), ("droid", "prompt"), ("droid", "usage")}),
    ("cursor", ".cursor/hooks.json", {("cursor", "start"), ("cursor", "precompact")}),
    ("copilot", ".copilot/hooks/frugal-bridge.json", {("copilot", "start"), ("copilot", "post_tool")}),
    ("kiro", ".kiro/hooks/frugal-bridge.json", {("kiro", "start"), ("kiro", "prompt")}),
    ("crush", ".config/crush/crushrc", {("crush", "post_tool")}),
    ("cline", ".cline/hooks/TaskStart", {("cline", "start")}),
    ("devin", ".config/devin/config.json", {("devin", "start"), ("devin", "prompt")}),
    ("continue", ".continue/settings.json", {("continue", "start"), ("continue", "prompt")}),
])
def test_hooks_written_per_tool(tool, rel, want, home, monkeypatch):
    FH.build(home, [tool], monkeypatch, S, HOSTS)
    assert install(tool) == 0
    assert set(hook_cmds(read(home, rel))) == want
    assert tool in S.GlobalSetup().reg()["native_hooks"]


def test_hooks_kept_user_entries_and_formats(home, monkeypatch):
    FH.build(home, ["claude-code", "crush", "cursor", "devin"], monkeypatch, S, HOSTS)
    assert install() == 0
    st = json.loads(read(home, ".claude/settings.json"))
    assert st["model"] == "opus" and st["hooks"]["Stop"][0]["hooks"][0]["command"] == "mine"
    assert any(g.get("matcher") == "Bash" for g in st["hooks"]["PostToolUse"])
    assert read(home, ".config/crush/crushrc").startswith("option theme dark\nhook add PostToolUse --matcher '^bash$'")
    cur = json.loads(read(home, ".cursor/hooks.json"))
    assert cur["version"] == 1 and "command" in cur["hooks"]["sessionStart"][0]
    # Devin runs Claude Code's hooks: no second copy in its own config
    assert "frugal_hook" not in read(home, ".config/devin/config.json")


def test_cline_hook_collision_left_alone(home, monkeypatch, capsys):
    FH.build(home, ["cline"], monkeypatch, S, HOSTS)
    (home / ".cline" / "hooks").mkdir(); (home / ".cline" / "hooks" / "TaskStart.sh").write_text("mine\n")
    assert install("cline") == 0
    assert "TaskStart hook of yours exists" in capsys.readouterr().out
    assert not (home / ".cline" / "hooks" / "TaskStart").exists()


def test_plugins_js_written_with_paths(home, monkeypatch):
    FH.build(home, ["opencode", "kilo", "amp"], monkeypatch, S, HOSTS)
    assert install("opencode", "kilo", "amp") == 0
    for rel in (".config/opencode/plugins/frugal-bridge.js", ".config/kilo/plugin/frugal-bridge.js",
                ".config/amp/plugins/frugal-bridge.js"):
        t = read(home, rel)
        assert "__FRUGAL_" not in t and str(home / ".frugal-bridge" / "frugal_hook.py") in t


def test_user_edits_to_our_files_are_kept(home, monkeypatch, capsys):
    FH.build(home, ["claude-code"], monkeypatch, S, HOSTS)
    assert install("claude-code") == 0
    p = home / ".claude" / "agents" / "frugal-top.md"
    p.write_text(p.read_text() + "my note\n")
    s = json.loads(read(home, ".claude/settings.json")); s["theme"] = "x"
    (home / ".claude" / "settings.json").write_text(json.dumps(s))
    assert S.main(["setup.py", "uninstall", "--global"]) == 0
    assert p.exists() and "my note" in p.read_text()
    s2 = json.loads(read(home, ".claude/settings.json"))
    assert s2["theme"] == "x" and s2["model"] == "opus" and "frugal_hook" not in json.dumps(s2)
    assert s2["hooks"] == {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}


# ------------------------------------------------------------------ usage report
def test_report_merges_every_log(home, monkeypatch):
    import time
    fb = home / ".frugal-bridge"; fb.mkdir()
    (fb / "usage.jsonl").write_text(json.dumps(dict(ts=time.time(), session="s", model="claude-haiku-5-5", context=200000,
                                                    input=10, output=1000, cache_read=5000, cache_write=0, tool="codex")) + "\n")
    hh = home / ".hermes" / "frugal-bridge"; hh.mkdir(parents=True)
    (hh / "usage.jsonl").write_text(json.dumps(dict(ts=time.time(), session="h", model="claude-opus-5-5", context=10,
                                                    input=1000, output=1000, cache_read=0, cache_write=0)) + "\n")
    r = S.report(7)
    assert "| codex | claude-haiku-5-5 | 1 |" in r and "| hermes | claude-opus-5-5 | 1 |" in r
    assert "context reached 200k" in r
    p = subprocess.run([sys.executable, os.path.join(HERE, "setup.py"), "report", "7"], capture_output=True, text=True,
                       env=dict(os.environ, HOME=str(home), FRUGAL_HOME=str(fb)))
    assert p.returncode == 0 and "| codex |" in p.stdout


def test_tool_gone_block_removed_backed_up_file_deleted_if_empty(home, monkeypatch, capsys):
    """A host installed earlier and gone now: its Frugal block is removed (the file goes when it is then empty), the
    old file is backed up first, and nothing else of the tool is touched."""
    FH.build(home, ["gemini"], monkeypatch, S, HOSTS)
    assert install("gemini") == 0
    gem = home / ".gemini" / "GEMINI.md"
    assert "frugal-bridge:start" in gem.read_text()
    settings = read(home, ".gemini/settings.json")
    agents = sorted(p.name for p in (home / ".gemini" / "agents").iterdir())
    monkeypatch.setattr(S.shutil, "which", lambda b: None)
    install()  # no tool at all: check() reports PROBLEMS (exit 1), fine here                                   # hosts auto: nothing installed now
    out = capsys.readouterr().out
    assert "skipped gemini: not installed" in out and "GEMINI.md" in out
    assert not gem.exists()                                 # it held only our block
    backed = list((home / ".frugal-bridge" / "backup").rglob("GEMINI.md"))
    assert backed and "frugal-bridge:start" in backed[0].read_text()
    assert read(home, ".gemini/settings.json") == settings
    assert sorted(p.name for p in (home / ".gemini" / "agents").iterdir()) == agents   # first install's files stay


def test_tool_gone_user_text_kept_only_block_removed(home, monkeypatch, capsys):
    FH.build(home, ["gemini"], monkeypatch, S, HOSTS)
    gem = home / ".gemini" / "GEMINI.md"
    gem.write_text("# my own rules\nkeep me\n")
    assert install("gemini") == 0
    assert "frugal-bridge:start" in gem.read_text()
    monkeypatch.setattr(S.shutil, "which", lambda b: None)
    install()  # no tool at all: check() reports PROBLEMS (exit 1), fine here
    assert gem.read_text() == "# my own rules\nkeep me\n"  # byte-identical to before Frugal


def test_tool_gone_other_kit_block_stays(home, monkeypatch):
    """A base's block in the same file is another kit's: only the Frugal block goes."""
    FH.build(home, ["gemini"], monkeypatch, S, HOSTS)
    gem = home / ".gemini" / "GEMINI.md"
    base = "<!-- base-folder:start v1 -->\nbase text\n<!-- base-folder:end -->\n"
    gem.write_text(base)
    assert install("gemini") == 0
    assert "frugal-bridge:start" in gem.read_text() and "base text" in gem.read_text()
    monkeypatch.setattr(S.shutil, "which", lambda b: None)
    install()  # no tool at all: check() reports PROBLEMS (exit 1), fine here
    assert gem.read_text() == base


def test_tool_gone_without_registry_block_still_removed(home, monkeypatch):
    """A block left behind by an install no longer in the registry is removed too (the file itself decides)."""
    gem = home / ".gemini" / "GEMINI.md"
    gem.parent.mkdir(parents=True)
    gem.write_text("<!-- frugal-bridge:start v5 -->\nOLDTEXT\n<!-- frugal-bridge:end -->\n")
    monkeypatch.setattr(S.shutil, "which", lambda b: None)
    install()                                  # no tool at all: check() reports PROBLEMS (exit 1), which is fine here
    assert not gem.exists()


def test_shared_rules_file_kept_while_a_sharing_host_is_installed(home, monkeypatch):
    """Gemini CLI and Antigravity read the same ~/.gemini/GEMINI.md: Gemini gone but Antigravity present keeps the block."""
    FH.build(home, ["gemini", "antigravity"], monkeypatch, S, HOSTS)
    assert install("gemini") == 0
    gem = home / ".gemini" / "GEMINI.md"
    monkeypatch.setattr(S.shutil, "which", lambda b: "/fake/bin/antigravity" if b == "antigravity" else None)
    assert install() == 0                                   # Antigravity installed (its bin), Gemini CLI not
    assert gem.read_text().count("frugal-bridge:start v6") == 1


@pytest.mark.parametrize("tool", [t for t in ALL if HOSTS.H[t].get("rules") not in (None, "aider-read")])
def test_absent_host_untouched_on_install_and_refresh(tool, home, monkeypatch, capsys):
    """install --global (auto) and a refresh run write nothing under the root of a tool that is not installed, and
    none of its rules files gets a Frugal block."""
    keep = "codex" if tool == "claude-code" else "claude-code"
    FH.build(home, [keep, tool], monkeypatch, S, HOSTS)
    root = os.path.realpath(HOSTS.root(tool)) if HOSTS.root(tool) else None
    own = [HOSTS.expand(tool, HOSTS.H[tool]["rules"])]
    under = lambda p: root and os.path.realpath(os.path.join(str(home), p)).startswith(root + os.sep)
    # 1. the tool is installed: registry records it
    assert install() == 0
    # 2. the tool goes away (its binary and proof files are gone; its own config stays, as on a real machine)
    monkeypatch.setattr(S.shutil, "which", lambda b: f"/fake/bin/{b}" if b in [HOSTS.H[keep]["bins"][0]] else None)
    for p in HOSTS.H[tool].get("proof") or []:
        q = HOSTS.expand(tool, p)
        if os.path.isdir(q):
            shutil.rmtree(q)
        elif os.path.exists(q):
            os.remove(q)
    assert install() == 0
    capsys.readouterr()
    # 3. refresh runs: nothing under the absent tool's root changes any more, and no Frugal block is in its rules file
    before = FH.snapshot(home)
    assert install() == 0
    assert install() == 0
    after = FH.snapshot(home)
    changed = [p for p in set(before) | set(after) if before.get(p) != after.get(p) and under(p)]
    assert changed == [], changed
    for f in own:
        assert not (os.path.exists(f) and "frugal-bridge:start" in open(f).read()), f


def test_upgrade_from_older_install_keeps_keys_added_since(home, monkeypatch):
    """An older Frugal (no ledger) recorded settings.json before a base added its keys: uninstall after the upgrade
    must keep the base's keys (no restore from the old snapshot) and drop only Frugal's hooks."""
    FH.build(home, ["claude-code"], monkeypatch, S, HOSTS)
    st = home / ".claude" / "settings.json"
    old_snapshot = st.read_text()
    hook = f'python3 "{home}/.frugal-bridge/frugal_hook.py" {S.HOOK_TAG}'
    d = json.loads(old_snapshot)
    d["hooks"]["SessionStart"] = [{"hooks": [{"type": "command", "command": hook}]}]
    d["permissions"] = {"additionalDirectories": ["/kb"]}                   # added by a base after that install
    st.write_text(json.dumps(d, indent=2) + "\n")
    (home / ".frugal-bridge").mkdir(exist_ok=True)
    (home / ".frugal-bridge" / "global.json").write_text(json.dumps({"version": "2.60", "tools": {"claude-code": {
        "file": str(home / ".claude" / "CLAUDE.md"), "mode": "append", "created": False, "block_sha": []}},
        "orig": {str(st): old_snapshot}}))
    assert install("claude-code") == 0
    assert S.main(["setup.py", "uninstall", "--global"]) == 0
    after = json.loads(st.read_text())
    assert after["permissions"] == {"additionalDirectories": ["/kb"]} and after["model"] == "opus"
    assert "frugal_hook" not in st.read_text() and after["hooks"] == {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}


def test_codex_stop_usage_hook_installed(home, monkeypatch):
    """Codex CLI 0.159.x has no PostModelRequest event: the usage hook must run on Stop (kept beside the others)."""
    FH.build(home, ["codex"], monkeypatch, S, HOSTS)
    assert install("codex") == 0
    hooks = json.loads(read(home, ".codex/hooks.json"))["hooks"]
    assert {"SessionStart", "UserPromptSubmit", "PostToolUse", "Stop", "PostModelRequest"} <= set(hooks)
    assert "--event usage" in json.dumps(hooks["Stop"])


# ------------------------------------------------------------------ an absent tool: the base's block is never touched
BASE_BLOCK = ("<!-- base-folder:start v1 -->\nOld pointer: Then run `cd <base> && python3 tools/brain.py index`. "
              "Keep a short copy in your own memory too.\n<!-- base-folder:end -->\n")


def test_absent_tool_merged_form_keeps_base_block_verbatim(home, monkeypatch, capsys):
    """The merged form a machine had: the base's block sits inside our block. Removing our block for an absent tool
    leaves exactly the base's block, with its bytes, and nothing of ours."""
    FH.build(home, ["gemini"], monkeypatch, S, HOSTS)
    gem = home / ".gemini" / "GEMINI.md"
    gem.parent.mkdir(parents=True, exist_ok=True)
    gem.write_text("<!-- frugal-bridge:start v6 -->\nour rules\n" + BASE_BLOCK + "<!-- frugal-bridge:end -->\n")
    monkeypatch.setattr(S.shutil, "which", lambda b: None)
    install()
    assert gem.exists() and gem.read_text() == BASE_BLOCK


def test_absent_tool_base_below_ours_left_byte_identical(home, monkeypatch):
    """The base connected first; our block was appended under it. Gemini then goes away: the base is byte-identical."""
    FH.build(home, ["gemini"], monkeypatch, S, HOSTS)
    gem = home / ".gemini" / "GEMINI.md"
    gem.parent.mkdir(parents=True, exist_ok=True)
    gem.write_text(BASE_BLOCK)
    assert install("gemini") == 0
    assert "frugal-bridge:start" in gem.read_text() and BASE_BLOCK in gem.read_text()
    monkeypatch.setattr(S.shutil, "which", lambda b: None)
    install()
    assert gem.read_text() == BASE_BLOCK


def test_base_above_ours_then_base_added_below_left_byte_identical(home, monkeypatch):
    """Our block first (no base yet), then a base block appended below it: removing ours leaves the base verbatim."""
    FH.build(home, ["gemini"], monkeypatch, S, HOSTS)
    gem = home / ".gemini" / "GEMINI.md"
    assert install("gemini") == 0
    gem.write_text(gem.read_text() + "\n\n" + BASE_BLOCK)
    monkeypatch.setattr(S.shutil, "which", lambda b: None)
    install()
    assert gem.read_text() == BASE_BLOCK


def test_absent_tool_not_listed_and_record_dropped(home, monkeypatch, capsys):
    FH.build(home, ["gemini", "claude-code"], monkeypatch, S, HOSTS)
    assert install("gemini", "claude-code") == 0
    monkeypatch.setattr(S.shutil, "which", lambda b: "/fake/bin/claude" if b == "claude" else None)
    capsys.readouterr()
    assert install() == 0
    out = capsys.readouterr().out
    assert "  gemini: rules" not in out and "  claude-code: rules" in out
    reg = json.loads((home / ".frugal-bridge" / "global.json").read_text())
    assert "gemini" not in (reg.get("tools") or {}) and "gemini" not in (reg.get("native_hooks") or [])
    assert "claude-code" in reg["tools"]


# ------------------------------------------------------------------ skills: each tool's own folder; the shared one only when needed
KIT_SKILLS = os.path.join(HERE, "skills")


def test_codex_skills_in_its_own_folder_not_the_shared_one(home, monkeypatch):
    FH.build(home, ["codex"], monkeypatch, S, HOSTS)
    assert install("codex") == 0
    assert (home / ".codex" / "skills" / "frugal-delegate" / "SKILL.md").exists()
    assert not (home / ".agents" / "skills").exists()


def test_shared_copy_removed_when_no_installed_host_needs_it(home, monkeypatch, capsys):
    FH.build(home, ["gemini"], monkeypatch, S, HOSTS)
    assert install("gemini") == 0
    shared = home / ".agents" / "skills"
    assert (shared / "frugal-delegate" / "SKILL.md").exists()
    (shared / "mine").mkdir(); (shared / "mine" / "SKILL.md").write_text("my own skill\n")
    monkeypatch.setattr(S.shutil, "which", lambda b: None)
    install()                                              # gemini gone: nothing installed reads the shared folder
    for sk in os.listdir(KIT_SKILLS):
        assert not (shared / sk).exists(), sk
    assert (shared / "mine" / "SKILL.md").read_text() == "my own skill\n"     # the user's skill stays
    assert list((home / ".frugal-bridge" / "backup").rglob("frugal-delegate/SKILL.md"))   # backed up first


def test_shared_copy_kept_while_an_installed_host_reads_it(home, monkeypatch):
    FH.build(home, ["gemini", "codex"], monkeypatch, S, HOSTS)
    assert install("gemini", "codex") == 0
    assert install("gemini", "codex") == 0                 # refresh: gemini still reads the shared folder
    assert (home / ".agents" / "skills" / "frugal-delegate" / "SKILL.md").exists()
    assert not (home / ".codex" / "skills" / "frugal-delegate").exists()   # codex reads the shared copy: no second one


def test_user_edited_shared_copy_kept(home, monkeypatch):
    FH.build(home, ["gemini"], monkeypatch, S, HOSTS)
    assert install("gemini") == 0
    f = home / ".agents" / "skills" / "frugal-delegate" / "SKILL.md"
    f.write_text("my edit\n")
    monkeypatch.setattr(S.shutil, "which", lambda b: None)
    install()
    assert f.read_text() == "my edit\n"


def test_old_unrecorded_shared_copy_identical_to_kit_is_kept(home, monkeypatch):
    """2.70 (replaces the removal): a copy in ~/.agents/skills that no ledger records as Frugal's is never deleted,
    even when it holds the kit's text; codex uses its own folder."""
    sk = home / ".agents" / "skills" / "frugal-delegate"
    sk.mkdir(parents=True)
    sk.joinpath("SKILL.md").write_text(open(os.path.join(KIT_SKILLS, "frugal-delegate", "SKILL.md")).read())
    FH.build(home, ["codex"], monkeypatch, S, HOSTS)
    assert install("codex") == 0
    assert sk.joinpath("SKILL.md").exists()
    assert (home / ".agents" / "skills").is_dir()
    assert (home / ".codex" / "skills" / "frugal-delegate" / "SKILL.md").exists()


# ---- Codex compact_prompt (top-level TOML key, written before the first [table])
def test_toml_top_level_inserted_before_first_table():
    text = '[profiles.work]\nmodel = "a"\n'
    out, notes = HOSTS.toml_apply(text, [("", "compact_prompt", "hi")])
    assert out == 'compact_prompt = "hi"  # frugal-bridge\n[profiles.work]\nmodel = "a"\n'
    assert notes == []


def test_toml_top_level_no_table_appends_and_rerun_is_idempotent():
    once, _ = HOSTS.toml_apply('approval_policy = "on-request"\n', [("", "compact_prompt", "x")])
    assert once == 'approval_policy = "on-request"\ncompact_prompt = "x"  # frugal-bridge\n'
    again, notes = HOSTS.toml_apply(once, [("", "compact_prompt", "x")])
    assert again == once and notes == []
    changed, _ = HOSTS.toml_apply(once, [("", "compact_prompt", "y")])
    assert changed.count("compact_prompt") == 1 and 'compact_prompt = "y"  # frugal-bridge' in changed


def test_toml_top_level_untagged_user_value_left_alone():
    text = 'compact_prompt = "mine"\n[t]\nk = 1\n'
    out, notes = HOSTS.toml_apply(text, [("", "compact_prompt", "frugal")])
    assert out == text
    assert any("left as is" in n for n in notes)


def test_codex_install_writes_compact_prompt(home, monkeypatch):
    tomllib = pytest.importorskip("tomllib")
    FH.build(home, ["codex"], monkeypatch, S, HOSTS)
    assert install("codex") == 0
    cfg = read(home, ".codex/config.toml")
    assert 'compact_prompt = ' in cfg and cfg.count("# frugal-bridge") >= 1
    parsed = tomllib.loads(cfg)
    assert parsed["compact_prompt"] == HOSTS.CODEX_COMPACT_PROMPT
    assert parsed["approval_policy"] == "on-request"                  # the user's own key untouched
    assert HOSTS.host_changes("claude-code") == []


def test_codex_uninstall_removes_compact_prompt(home, monkeypatch):
    FH.build(home, ["codex"], monkeypatch, S, HOSTS)
    before = read(home, ".codex/config.toml")
    assert install("codex") == 0
    assert "compact_prompt" in read(home, ".codex/config.toml")
    assert S.main(["setup.py", "uninstall", "--global"]) == 0
    assert read(home, ".codex/config.toml") == before
    assert "compact_prompt" not in (read(home, ".codex/config.toml") or "")
