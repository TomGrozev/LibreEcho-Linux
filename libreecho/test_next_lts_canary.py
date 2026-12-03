#!/usr/bin/env python3
"""Series selection in next_lts_canary.sh.

The canary must replay exactly the LibreEcho commits: not upstream commits
brought in by stable merges, and not nothing when our commits arrive through
a merged pull request (their merge commit's first parent is the old main).
Nor the commits of the retired 6.1 line, which the switch to 6.18 merged
as history only.  Subtree commits are not replayed: the subtree is staged
from HEAD and commits that only touch it are skipped.
"""

from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parent / "next_lts_canary.sh"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@invalid",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@invalid",
            "PATH": "/usr/bin:/bin",
        },
    ).stdout.strip()


def commit(repo: Path, name: str) -> str:
    (repo / name).write_text(name + "\n")
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", name)
    return git(repo, "rev-parse", "HEAD")


def set_sublevel(repo: Path, sublevel: int, series: str = "6.18") -> None:
    (repo / "Makefile").write_text(
        f"kernelversion:\n\t@echo {series}.{sublevel}\n"
    )
    git(repo, "add", "Makefile")


def add_subtree(repo: Path, prefix: str = "sub") -> None:
    """Add a squashed subtree at prefix, as `git subtree add --squash` does."""
    git(repo, "checkout", "-q", "--orphan", "squash")
    git(repo, "rm", "-q", "-rf", ".")
    (repo / "Kbuild").write_text("v1\n")
    git(repo, "add", "Kbuild")
    git(repo, "commit", "-q", "-m",
        f"Squashed '{prefix}/' content\n\ngit-subtree-dir: {prefix}\n"
        "git-subtree-split: 0")
    git(repo, "checkout", "-q", "-f", "main")
    git(repo, "merge", "-q", "-s", "ours", "--no-commit",
        "--allow-unrelated-histories", "squash")
    git(repo, "read-tree", f"--prefix={prefix}/", "-u", "squash")
    git(repo, "commit", "-q", "-m", f"Add {prefix}")


def edit(repo: Path, message: str, **files: str) -> str:
    for name, text in files.items():
        path = repo / name.replace("__", "/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        git(repo, "add", str(path.relative_to(repo)))
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


class SeriesSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        set_sublevel(self.repo, 58)
        git(self.repo, "commit", "-q", "-m", "Linux 6.18.58")
        git(self.repo, "tag", "v6.18.58")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def series(self, retired: str = "") -> list:
        out = subprocess.run(
            ["bash", str(SCRIPT), "--list-series"],
            cwd=self.repo,
            check=True,
            capture_output=True,
            text=True,
            env={"PATH": "/usr/bin:/bin", "RETIRED_LINE": retired},
        ).stdout
        return out.split()

    def test_commits_from_a_merged_pull_request_are_selected(self) -> None:
        git(self.repo, "checkout", "-q", "-b", "feature/x")
        ours = [commit(self.repo, "a"), commit(self.repo, "b")]
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge PR", "feature/x")
        self.assertEqual(self.series(), ours)

    def test_upstream_commits_from_a_stable_merge_are_excluded(self) -> None:
        ours = [commit(self.repo, "a")]
        git(self.repo, "checkout", "-q", "-b", "stable", "v6.18.58")
        commit(self.repo, "upstream-fix")
        set_sublevel(self.repo, 59)
        git(self.repo, "commit", "-q", "-m", "Linux 6.18.59")
        git(self.repo, "tag", "v6.18.59")
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "--no-ff", "-X", "theirs", "-m", "Merge v6.18.59", "v6.18.59")
        ours.append(commit(self.repo, "b"))
        self.assertEqual(self.series(), ours)

    def test_subtree_squash_commits_are_skipped(self) -> None:
        ours = [commit(self.repo, "a")]
        git(self.repo, "checkout", "-q", "--orphan", "squash")
        git(self.repo, "rm", "-q", "-rf", ".")
        commit(self.repo, "Kbuild")
        git(
            self.repo, "commit", "-q", "--amend", "-m",
            "Squashed 'sub/' content\n\ngit-subtree-dir: sub\ngit-subtree-split: 0",
        )
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "--allow-unrelated-histories", "-m", "Add sub", "squash")
        ours.append(commit(self.repo, "b"))
        self.assertEqual(self.series(), ours)

    def test_retired_6_1_line_is_excluded(self) -> None:
        ours = [commit(self.repo, "a")]
        # The old line: its own upstream root and LibreEcho commits.
        git(self.repo, "checkout", "-q", "--orphan", "old")
        git(self.repo, "rm", "-q", "-rf", ".")
        set_sublevel(self.repo, 178, series="6.1")
        git(self.repo, "commit", "-q", "-m", "Linux 6.1.178")
        commit(self.repo, "old-fix")
        retired = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "-s", "ours", "--allow-unrelated-histories",
            "-m", "Supersede 6.1", "old")
        ours.append(commit(self.repo, "b"))
        self.assertEqual(self.series(retired), ours)

    def test_6_1_line_is_excluded_without_retired_line(self) -> None:
        ours = [commit(self.repo, "a")]
        git(self.repo, "checkout", "-q", "--orphan", "old")
        git(self.repo, "rm", "-q", "-rf", ".")
        set_sublevel(self.repo, 178, series="6.1")
        git(self.repo, "commit", "-q", "-m", "Linux 6.1.178")
        commit(self.repo, "old-fix")
        git(self.repo, "checkout", "-q", "-f", "main")
        git(self.repo, "merge", "-q", "-s", "ours", "--allow-unrelated-histories",
            "-m", "Supersede 6.1", "old")
        ours.append(commit(self.repo, "b"))
        # A later 6.1 fix, merged again as history only.
        git(self.repo, "checkout", "-q", "-f", "old")
        commit(self.repo, "old-fix-2")
        git(self.repo, "checkout", "-q", "-f", "main")
        git(self.repo, "merge", "-q", "-s", "ours", "-m", "Merge 6.1 line", "old")
        ours.append(commit(self.repo, "c"))
        self.assertEqual(self.series(), ours)

    def test_subtree_only_commits_are_skipped(self) -> None:
        add_subtree(self.repo)
        ours = [edit(self.repo, "use sub", build="obj-y += sub/\n")]
        edit(self.repo, "sub: adapt", sub__Kbuild="v2\n")
        ours.append(edit(self.repo, "mixed", sub__Kbuild="v3\n", c="c\n"))
        self.assertEqual(self.series(), ours)

    def test_replay_stages_the_subtree(self) -> None:
        add_subtree(self.repo)
        edit(self.repo, "use sub", build="obj-y += sub/\n")
        edit(self.repo, "sub: adapt to new APIs", sub__Kbuild="v2\n")
        edit(self.repo, "mixed", sub__Kbuild="v3\n", c="c\n")
        # The next stable release, in a separate "upstream" repository.
        up = self.repo / ".." / (self.repo.name + "-up")
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(up)]))
        git(self.repo, "clone", "-q", "--no-local", str(self.repo), str(up))
        git(up, "checkout", "-q", "-b", "next", "v6.18.58")
        set_sublevel(up, 1, series="6.19")
        git(up, "commit", "-q", "-m", "Linux 6.19.1")
        git(up, "tag", "v6.19.1")
        work = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(work)]))
        result = subprocess.run(
            ["bash", str(SCRIPT)],
            cwd=self.repo,
            capture_output=True,
            text=True,
            env={"PATH": "/usr/bin:/bin", "RETIRED_LINE": "",
                 "STABLE_URL": up.resolve().as_uri(), "WORK": str(work)},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("## LibreEcho series on v6.19.1", result.stdout)
        self.assertIn("| staged | subtree `sub`", result.stdout)
        self.assertIn("| subtree |", result.stdout)
        self.assertIn("sub: adapt to new APIs", result.stdout)
        self.assertNotIn("**conflict**", result.stdout)
        self.assertIn("2 of 2 commits apply cleanly; 0 need porting", result.stdout)

    def test_missing_retired_line_fails_closed(self) -> None:
        commit(self.repo, "a")
        result = subprocess.run(
            ["bash", str(SCRIPT), "--list-series"],
            cwd=self.repo,
            capture_output=True,
            text=True,
            env={"PATH": "/usr/bin:/bin", "RETIRED_LINE": "0" * 40},
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("retired line", result.stderr)


if __name__ == "__main__":
    unittest.main()
