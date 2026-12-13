"""Exercise pin.py only in disposable sibling repositories."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, env=ENV, text=True).strip()


def init(repo: Path) -> None:
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "Example")
    git(repo, "config", "user.email", "test@example.org")


def commit(repo: Path) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Example revision")
    return git(repo, "rev-parse", "HEAD")


class PinTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.core = root / "fuzz-agent-core"
        init(self.core)
        shutil.copyfile(Path(__file__).resolve().parents[1] / "pin.py", self.core / "pin.py")
        (self.core / "examples").mkdir()
        (self.core / "examples/old.txt").write_text("old")
        self.before = commit(self.core)
        self.parents = (root / "llm-generated-mutators-framework", root / "fuzz-agent")
        for repo in self.parents:
            init(repo)
            git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q",
                str(self.core), "shared")
            git(repo / "shared", "checkout", "-q", "--detach")
            (repo / "examples").mkdir()
            (repo / "examples/old.txt").symlink_to("../shared/examples/old.txt")
            commit(repo)
        (self.core / "examples/old.txt").unlink()
        (self.core / "examples/new.txt").write_text("new")
        self.after = commit(self.core)

    def pin(self, *args: str, failure: bool = False) -> None:
        result = subprocess.run(
            ["uv", "run", "--no-project", "--python", sys.executable, "pin.py", *args],
            cwd=self.core, env=ENV, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode != 0, failure, result.stdout + result.stderr)

    def assert_unchanged(self, repo: Path) -> None:
        self.assertEqual(git(repo / "shared", "rev-parse", "HEAD"), self.before)
        self.assertEqual(git(repo, "status", "--porcelain"), "")
        self.assertEqual((repo / "examples/old.txt").read_text(), "old")
        self.assertFalse((repo / "examples/new.txt").is_symlink())

    def test_preview_apply_and_clean_rerun(self) -> None:
        self.pin()
        for repo in self.parents:
            self.assert_unchanged(repo)
        self.pin("--apply")
        for repo in self.parents:
            self.assertEqual(git(repo / "shared", "rev-parse", "HEAD"), self.after)
            self.assertEqual(git(repo / "shared", "branch", "--show-current"), "")
            self.assertEqual(git(repo, "rev-parse", ":shared"), self.after)
            self.assertFalse(os.path.lexists(repo / "examples/old.txt"))
            link = repo / "examples/new.txt"
            self.assertEqual(os.readlink(link), "../shared/examples/new.txt")
            self.assertEqual(link.read_text(), "new")
            self.assertEqual(git(repo, "diff", "--cached", "--name-only", "--no-renames"),
                             "examples/new.txt\nexamples/old.txt\nshared")
            commit(repo)
        self.pin("--apply")
        for repo in self.parents:
            self.assertEqual(git(repo, "status", "--porcelain"), "")

    def test_second_dirty_submodule_blocks_both(self) -> None:
        first, second = self.parents
        local = second / "shared/examples/old.txt"
        local.write_text("local edit")
        self.pin("--apply", failure=True)
        self.assert_unchanged(first)
        self.assertEqual(git(second, "rev-parse", ":shared"), self.before)
        self.assertEqual(local.read_text(), "local edit")

    def test_second_parent_file_blocks_both(self) -> None:
        first, second = self.parents
        local = second / "examples/new.txt"
        local.write_text("local file")
        self.pin("--apply", failure=True)
        self.assert_unchanged(first)
        self.assertEqual(git(second, "rev-parse", ":shared"), self.before)
        self.assertEqual(local.read_text(), "local file")
