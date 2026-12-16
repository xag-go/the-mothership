"""publish.sh (private repo only) carries CHANGELOG.md to the public copy. The release tool writes the version and
CHANGELOG.md in the private repo; the public repo must get the same CHANGELOG.md on every sync."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PUBLISH = ROOT / "publish.sh"

pytestmark = pytest.mark.skipif(not PUBLISH.exists() or not shutil.which("rsync"),
                                reason="publish.sh lives only in the private repo (and needs rsync)")


def fake_src(tmp_path, changelog):
    """A minimal private repo: publish.sh and public/ as they are, small stand-ins for the rest."""
    src = tmp_path / "src"
    (src / "public").mkdir(parents=True)
    shutil.copy2(PUBLISH, src / "publish.sh")
    for f in (ROOT / "public").iterdir():
        if f.is_file():
            shutil.copy2(f, src / "public" / f.name)
    for d in ("kit", "adapter", "abtest"):
        (src / d).mkdir()
    (src / "kit" / "setup.py").write_text('RELEASE = "9.9"\n')
    (src / "adapter" / "a.py").write_text("x = 1\n")
    (src / "abtest" / "RESULTS.md").write_text("results\n")
    (src / "DESIGN.md").write_text("design\n")
    if changelog is not None:
        (src / "CHANGELOG.md").write_text(changelog)
    return src


def publish(src, dst):
    return subprocess.run(["bash", str(src / "publish.sh"), str(dst)], capture_output=True, text=True, timeout=120)


def test_changelog_is_copied_to_the_public_repo(tmp_path):
    text = "# Changelog\n\n## 9.9 - 2026-12-11\n- A change, in plain words.\n"
    src, dst = fake_src(tmp_path, text), tmp_path / "dst"
    p = publish(src, dst)
    assert p.returncode == 0, p.stdout + p.stderr
    assert (dst / "CHANGELOG.md").read_text() == text


def test_a_newer_changelog_replaces_the_old_public_one(tmp_path):
    dst = tmp_path / "dst"
    dst.mkdir()
    (dst / "CHANGELOG.md").write_text("# Changelog\n\n## 9.8 - old\n- old\n")
    new = "# Changelog\n\n## 9.9 - 2026-12-11\n- new\n\n## 9.8 - old\n- old\n"
    p = publish(fake_src(tmp_path, new), dst)
    assert p.returncode == 0, p.stdout + p.stderr
    assert (dst / "CHANGELOG.md").read_text() == new


def test_changelog_is_scrubbed_like_the_other_docs(tmp_path):
    src, dst = fake_src(tmp_path, "# Changelog\n\n## 9.9\n- Paths like " + "/ho" + "me/someone/x are scrubbed.\n"), tmp_path / "dst"
    p = publish(src, dst)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "/ho" + "me/someone/" not in (dst / "CHANGELOG.md").read_text()


def test_no_changelog_yet_is_not_an_error(tmp_path):
    src, dst = fake_src(tmp_path, None), tmp_path / "dst"
    p = publish(src, dst)
    assert p.returncode == 0, p.stdout + p.stderr
    assert not (dst / "CHANGELOG.md").exists()
    assert os.path.exists(dst / "README.md")
