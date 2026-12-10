"""The suite's guard against writes into the real tool homes (conftest.leaks), and the two conftest copies stay one."""
import os

import conftest

HERE = os.path.dirname(os.path.abspath(__file__))


def test_guard_finds_a_file_naming_a_pytest_folder(tmp_path):
    live = tmp_path / "copilot" / "hooks"
    live.mkdir(parents=True)
    (live / "frugal-bridge.json").write_text('{"bash": "python3 /tmp/pytest-of-u/pytest-6/home83/.frugal-bridge/x.py"}')
    (live / "fine.json").write_text("{}")
    got = conftest.leaks(dirs=[str(tmp_path)], since=0)
    assert [os.path.basename(g) for g in got] == ["frugal-bridge.json"]


def test_home_is_isolated_during_a_test():
    assert os.path.realpath(os.environ["HOME"]) not in conftest._REAL_DIRS
    for v in ("COPILOT_HOME", "CODEX_HOME", "CLAUDE_CONFIG_DIR", "HERMES_HOME", "GEMINI_CLI_HOME"):
        assert v not in os.environ


def test_kit_and_adapter_conftests_are_the_same_file():
    with open(os.path.join(HERE, "conftest.py")) as a, open(os.path.join(HERE, "..", "adapter", "conftest.py")) as b:
        assert a.read() == b.read(), "kit/conftest.py and adapter/conftest.py are one source: keep them identical"
