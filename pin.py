# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Review or stage a committed Core version in the two local parent repositories."""

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
PARENTS = ("llm-generated-mutators-framework", "fuzz-agent")
DIRECTORIES = {"agent-reference", "prompts"}
MIXED = {"core", "chat-backend", "pipeline", "peach_dsl", "examples"}


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", repo, *args], text=True).rstrip("\n")


def links(commit: str) -> set[Path]:
    result: set[Path] = set()
    for entry in git(ROOT, "ls-tree", "-rz", commit).split("\0"):
        if not entry:
            continue
        info, name = entry.split("\t", 1)
        path = Path(name)
        first = path.parts[0]
        if first in DIRECTORIES | MIXED or name == ".python-version":
            if info.split()[0] not in {"100644", "100755"}:
                raise SystemExit(f"Expected a regular shared file at {name}.")
            result.add(Path(first) if first in DIRECTORIES else path)
    return result


def relative_link(path: Path) -> str:
    return os.path.relpath(Path("shared") / path, path.parent)


@dataclass(frozen=True)
class Update:
    repo: Path
    previous: str
    added: set[Path]
    removed: set[Path]

    def stage(self, version: str) -> None:
        if self.previous == version:
            return
        child = self.repo / "shared"
        git(child, "fetch", "-q", "--no-tags", "--no-recurse-submodules", str(ROOT), version)
        git(child, "checkout", "-q", "--no-overwrite-ignore", "--detach", version)
        for path in self.removed:
            (self.repo / path).unlink()
        for path in self.added:
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).symlink_to(relative_link(path))
        git(self.repo, "add", "-A", "--", "shared", *map(str, self.added | self.removed))


def inspect(repo: Path, version: str, expected: set[Path]) -> Update:
    child = repo / "shared"
    index = git(repo, "ls-files", "--stage", "--", "shared").split()
    if len(index) != 4 or index[0] != "160000" or index[2:] != ["0", "shared"] or not (child / ".git").exists():
        raise SystemExit(f"{repo}: initialize the shared submodule first.")
    previous = index[1]
    if git(child, "rev-parse", "HEAD") != previous or git(child, "status", "--porcelain"):
        raise SystemExit(f"{child}: local changes or an unrecorded checkout. Review it first.")
    if git(child, "branch", "--show-current"):
        raise SystemExit(f"{child}: on a local branch. Finish editing and detach it before updating.")
    if git(ROOT, "merge-base", previous, version) != previous:
        raise SystemExit(f"{repo}: update would rewind or replace Core history.")
    current = links(previous)
    for path in current:
        link = repo / path
        if not link.is_symlink() or os.readlink(link) != relative_link(path):
            raise SystemExit(f"Expected the existing shared link at {link}.")
    for path in expected - current:
        dest = repo / path
        if os.path.lexists(dest) or any(p.is_symlink() or (p.exists() and not p.is_dir())
                                      for p in dest.parents if p.is_relative_to(repo)):
            raise SystemExit(f"Cannot create {dest} without replacing a local path.")
    changed = current ^ expected
    if changed and git(repo, "diff", "--cached", "--name-only", "--", *map(str, changed)):
        raise SystemExit(f"{repo}: a link to be changed has staged edits.")
    print(f"{repo.name}  {previous[:12]} → {version[:12]}  (+{len(expected-current)} / -{len(current-expected)} links)")
    return Update(repo, previous, expected - current, current - expected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Update and stage only shared and affected links")
    parser.add_argument("parents", nargs="*", type=Path, help="Parent checkout paths (default: both siblings)")
    args = parser.parse_args()
    if git(ROOT, "status", "--porcelain"):
        raise SystemExit("Commit or set aside your Core changes first.")
    version = git(ROOT, "rev-parse", "HEAD")
    expected = links(version)
    parents = args.parents or [ROOT.parent / name for name in PARENTS]
    updates = [inspect(p, version, expected) for p in dict.fromkeys(p.resolve() for p in parents)]
    if args.apply:
        for update in updates:
            update.stage(version)
    else:
        print("Preview only. Pass --apply to stage these versions.")


if __name__ == "__main__":
    main()
