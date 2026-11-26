import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path

from cheloassistant_engine.errors import GitCommandError

REMOTE_NO_MATCH_EXIT_CODE = 2


class GitClient:
    def current_branch(self, project: Path) -> str:
        return self._require(["symbolic-ref", "--short", "HEAD"], project)

    def is_valid_branch_name(self, name: str) -> bool:
        # A leading dash would be read by git as an option, not as a name.
        if not name or name.startswith("-"):
            return False
        return self._execute(["check-ref-format", "--branch", name], None).returncode == 0

    def add_worktree(self, project: Path, base_branch: str, branch: str, destination: Path) -> None:
        if not self.is_valid_branch_name(branch):
            raise GitCommandError(f"invalid branch name: {branch}")
        self._require(["worktree", "add", "-b", branch, str(destination), base_branch], project)

    def commits_since(self, worktree: Path, base_branch: str) -> int:
        return int(self._require(["rev-list", "--count", f"{base_branch}..HEAD"], worktree))

    def has_changes(self, worktree: Path) -> bool:
        return bool(self._require(["status", "--porcelain"], worktree))

    def changed_paths(self, worktree: Path) -> list[str]:
        raw = self._require_raw(
            ["status", "--porcelain=v1", "-z", "--untracked-files=all"], worktree
        )
        records = iter(raw.split("\0"))
        paths: list[str] = []
        for record in records:
            if not record:
                continue
            paths.append(record[3:])
            if record[0] in "RC":
                next(records, None)  # a rename or copy is followed by the path it came from
        return paths

    def commit_paths(self, worktree: Path, paths: Sequence[str], message: str) -> None:
        self._require(["add", "--", *paths], worktree)
        with tempfile.TemporaryDirectory() as folder:
            message_file = Path(folder) / "message.txt"
            message_file.write_text(message)
            self._require(["commit", "--file", str(message_file), "--", *paths], worktree)

    def has_remote(self, worktree: Path, remote: str) -> bool:
        return self._execute(["remote", "get-url", remote], worktree).returncode == 0

    def remote_has_branch(self, worktree: Path, remote: str, branch: str) -> bool:
        result = self._execute(
            ["ls-remote", "--exit-code", "--heads", remote, f"refs/heads/{branch}"], worktree
        )
        if result.returncode == 0:
            return True
        if result.returncode == REMOTE_NO_MATCH_EXIT_CODE:
            return False
        raise GitCommandError(result.stderr.strip() or "git ls-remote failed")

    def push_branch(self, worktree: Path, remote: str, branch: str) -> None:
        if not self.is_valid_branch_name(branch):
            raise GitCommandError(f"invalid branch name: {branch}")
        self._require(["push", "-u", remote, branch], worktree)

    def _require(self, arguments: list[str], project: Path | None) -> str:
        return self._require_raw(arguments, project).strip()

    def _require_raw(self, arguments: list[str], project: Path | None) -> str:
        result = self._execute(arguments, project)
        if result.returncode != 0:
            raise GitCommandError(result.stderr.strip() or f"git {arguments[0]} failed")
        return result.stdout

    def _execute(
        self, arguments: list[str], project: Path | None
    ) -> "subprocess.CompletedProcess[str]":
        # -C instead of cwd: a missing folder must read as a git failure, not as git missing.
        prefix = ["git", "-C", str(project)] if project is not None else ["git"]
        try:
            return subprocess.run(
                [*prefix, *arguments], capture_output=True, text=True, check=False
            )
        except FileNotFoundError as error:
            raise GitCommandError("git is not installed or not on PATH") from error
