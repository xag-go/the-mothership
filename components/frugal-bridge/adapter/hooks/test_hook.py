"""Tests for frugal_hook.py. Run: pytest -q adapters/claude-code/test_hook.py"""
import json, os, subprocess, sys

import pytest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frugal_hook.py")


def run(ev, home):
    env = dict(os.environ, HOME=str(home))
    r = subprocess.run([sys.executable, HOOK], input=json.dumps(ev), capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else None


def transcript(p, model, ctx):
    p.write_text(json.dumps({"type": "assistant", "message": {"model": model, "usage": {"input_tokens": 1, "cache_read_input_tokens": ctx, "output_tokens": 1}}}) + "\n")


def test_context_watch(tmp_path):
    t = tmp_path / "t.jsonl"; transcript(t, "claude-opus-5-5", 160000)
    ev = {"hook_event_name": "UserPromptSubmit", "session_id": "a", "transcript_path": str(t)}
    assert "160k" in run(ev, tmp_path)
    assert run(ev, tmp_path) is None
    transcript(t, "claude-opus-5-5", 310000)
    assert "plainly" in run(ev, tmp_path)


def test_haiku_threshold(tmp_path):
    t = tmp_path / "h.jsonl"; transcript(t, "claude-haiku-5-5", 101000)
    assert run({"hook_event_name": "UserPromptSubmit", "session_id": "h", "transcript_path": str(t)}, tmp_path)


def test_start_default_files(tmp_path):
    (tmp_path / "USER.md").write_text("u"); (tmp_path / "PROGRESS.md").write_text("p")
    r = run({"hook_event_name": "SessionStart", "cwd": str(tmp_path)}, tmp_path)
    assert r.index("PROGRESS.md") < r.index("USER.md")


def test_start_kits_slots(tmp_path):
    (tmp_path / "hot.md").write_text("n"); (tmp_path / "USER.md").write_text("stale")
    (tmp_path / ".kits.json").write_text(json.dumps({"slots": {"now": "hot.md", "user": "missing.md"}}))
    r = run({"hook_event_name": "SessionStart", "cwd": str(tmp_path)}, tmp_path)
    assert "hot.md" in r and "USER.md" not in r


def test_silent_without_files(tmp_path):
    assert run({"hook_event_name": "SessionStart", "cwd": str(tmp_path)}, tmp_path) is None


def test_state_follows_claude_config_dir(tmp_path):
    cfg, home = tmp_path / "worker-claude", tmp_path / "home"
    home.mkdir()
    t = tmp_path / "t.jsonl"; transcript(t, "claude-opus-5-5", 160000)
    ev = {"hook_event_name": "UserPromptSubmit", "session_id": "cfg", "transcript_path": str(t)}
    env = dict(os.environ, HOME=str(home), CLAUDE_CONFIG_DIR=str(cfg))
    r = subprocess.run([sys.executable, HOOK], input=json.dumps(ev), capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    assert "160k" in json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
    assert (cfg / "frugal-bridge" / "state.json").is_file()        # the warn flag lives in the Claude dir in use
    assert not (home / ".claude").exists()                         # and ~/.claude is never created


def test_moved_global_home_found_without_frugal_home(tmp_path):
    """A global install's hook copy finds its home from its own folder (global.json beside it): a home moved with
    FRUGAL_HOME keeps logging there for a host started without the variable, and ~/.frugal-bridge is never made."""
    import shutil
    fh, home = tmp_path / "base" / "engines" / "frugal-bridge", tmp_path / "home"
    fh.mkdir(parents=True); home.mkdir()
    (fh / "global.json").write_text("{}")
    shutil.copy(HOOK, fh / "frugal_hook.py")
    env = {k: v for k, v in os.environ.items() if k not in ("FRUGAL_HOME", "CLAUDE_CONFIG_DIR")}
    env["HOME"] = str(home)
    ev = {"hook_event_name": "PostModelRequest", "session_id": "s", "model": "gpt-6-luna", "status": "completed",
          "token_usage": {"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 1}}
    r = subprocess.run([sys.executable, str(fh / "frugal_hook.py"), "--tool", "codex", "--event", "usage"],
                       input=json.dumps(ev), capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    assert (fh / "usage.jsonl").read_text().strip()
    assert not (home / ".frugal-bridge").exists()
    (fh / "global.json").unlink()                      # not a global home: the default stays ~/.frugal-bridge
    r = subprocess.run([sys.executable, str(fh / "frugal_hook.py"), "--tool", "codex", "--event", "usage"],
                       input=json.dumps(ev), capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    assert (home / ".frugal-bridge" / "usage.jsonl").is_file()


def raw_run(ev, home, *args):
    env = dict(os.environ, HOME=str(home))
    r = subprocess.run([sys.executable, HOOK, *args], input=json.dumps(ev), capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_context_notice_asks_for_now_file_and_compact_line(tmp_path):
    t = tmp_path / "w.jsonl"; transcript(t, "claude-opus-5-5", 160000)
    warn = run({"hook_event_name": "UserPromptSubmit", "session_id": "w", "transcript_path": str(t)}, tmp_path)
    assert "/compact then read <that file's path>" in warn and "```" in warn
    assert "PROGRESS.md" in warn and "new session with handoff" in warn and len(warn) < 450
    transcript(t, "claude-opus-5-5", 310000)
    hard = run({"hook_event_name": "UserPromptSubmit", "session_id": "w", "transcript_path": str(t)}, tmp_path)
    assert "Compaction or a new session is needed now" in hard and "/compact then read" in hard and len(hard) < 450


def test_precompact_plain_text_for_claude_code_only(tmp_path):
    ev = {"hook_event_name": "PreCompact", "session_id": "p", "context_tokens": 200000}
    out = raw_run(ev, tmp_path)
    with pytest.raises(json.JSONDecodeError):
        json.loads(out)
    assert "standing rules" in out and "exact path of the plan/handoff/NOW file" in out
    home2 = tmp_path / "other"; home2.mkdir()
    assert raw_run(dict(ev, session_id="q"), home2, "--tool", "codex") == ""


def test_session_start_compact_rereads_and_resets_warn(tmp_path):
    t = tmp_path / "c.jsonl"; transcript(t, "claude-opus-5-5", 160000)
    ev = {"hook_event_name": "UserPromptSubmit", "session_id": "c", "transcript_path": str(t)}
    assert "160k" in run(ev, tmp_path)
    start = {"hook_event_name": "SessionStart", "source": "compact", "session_id": "c", "cwd": str(tmp_path)}
    r = run(start, tmp_path)
    assert r.startswith("[frugal-bridge] The chat was just compacted") and "read the plan/handoff/NOW file" in r
    transcript(t, "claude-opus-5-5", 165000)
    again = run(dict(ev, turn=2), tmp_path)                 # a new prompt payload: warns again after the reset
    assert again and "165k" in again



def test_no_stale_warning_right_after_compaction(tmp_path):
    # after /compact the transcript still ends with the old big answer, then a compact_boundary
    t = tmp_path / "c.jsonl"; transcript(t, "claude-opus-5-5", 358000)
    big = t.read_text()
    with open(t, "a") as fh:
        fh.write(json.dumps({"type": "system", "subtype": "compact_boundary"}) + "\n")
    ev = {"hook_event_name": "UserPromptSubmit", "session_id": "c", "transcript_path": str(t)}
    assert run(ev, tmp_path) is None
    with open(t, "a") as fh:   # a new big answer after compaction still warns
        fh.write(big)
    assert "358k" in (run(ev, tmp_path) or "")


def _aged_transcript(p, model, ctx, age_s):
    import datetime
    ts = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=age_s)).isoformat().replace("+00:00", "Z")
    p.write_text(json.dumps({"type": "assistant", "timestamp": ts, "message": {"model": model, "usage": {"input_tokens": 1, "cache_read_input_tokens": ctx, "output_tokens": 1}}}) + "\n")


def test_idle_past_cache_life_offers_new_session(tmp_path):
    t = tmp_path / "i.jsonl"; _aged_transcript(t, "claude-opus-5-5", 120000, 2 * 3600 + 60)
    ev = {"hook_event_name": "UserPromptSubmit", "session_id": "idle1", "transcript_path": str(t)}
    out = run(ev, tmp_path)
    assert "sat idle" in out and "120k" in out and "new session" in out


def test_no_idle_notice_inside_cache_life_or_small_chat(tmp_path):
    t = tmp_path / "j.jsonl"; _aged_transcript(t, "claude-opus-5-5", 120000, 20 * 60)      # Claude Code main chat: 1 h
    assert run({"hook_event_name": "UserPromptSubmit", "session_id": "idle2", "transcript_path": str(t)}, tmp_path) is None
    _aged_transcript(t, "claude-opus-5-5", 60000, 5 * 3600)                                  # idle, but small
    assert run({"hook_event_name": "UserPromptSubmit", "session_id": "idle3", "transcript_path": str(t)}, tmp_path) is None


def test_idle_and_size_notices_come_together(tmp_path):
    t = tmp_path / "k.jsonl"; _aged_transcript(t, "claude-opus-5-5", 160000, 3 * 3600)
    out = run({"hook_event_name": "UserPromptSubmit", "session_id": "idle4", "transcript_path": str(t)}, tmp_path)
    assert "sat idle" in out and "160k" in out and "Say why." in out


def test_user_messages_saved_and_named_once(tmp_path):
    ev = {"hook_event_name": "UserPromptSubmit", "session_id": "um1", "prompt": "Never touch config.yaml. Reply in French."}
    r = run(ev, tmp_path)
    f = os.path.join(os.environ["FRUGAL_HOME"], "user-messages", "claude-code-um1.md")
    assert f in r and "handoff" in r and len(r) < 450
    assert run(dict(ev, prompt="second message"), tmp_path) is None          # the file is named once
    body = open(f).read()
    assert "Never touch config.yaml. Reply in French." in body and body.index("Never") < body.index("second message")


def test_user_messages_cut_big_pastes_and_named_again_after_compaction(tmp_path):
    big = "START " + "x" * 9000 + " END"
    ev = {"hook_event_name": "UserPromptSubmit", "session_id": "um2", "prompt": big}
    assert run(ev, tmp_path)
    body = open(os.path.join(os.environ["FRUGAL_HOME"], "user-messages", "claude-code-um2.md")).read()
    assert "START" in body and "END" in body and "characters cut" in body and len(body) < 2400
    run({"hook_event_name": "SessionStart", "source": "compact", "session_id": "um2", "cwd": str(tmp_path)}, tmp_path)
    assert "user-messages" in run(dict(ev, prompt="after compaction"), tmp_path)


def test_user_messages_off_and_no_prompt(tmp_path):
    assert run({"hook_event_name": "UserPromptSubmit", "session_id": "um3"}, tmp_path) is None
    assert not os.path.exists(os.path.join(os.environ["FRUGAL_HOME"], "user-messages"))
