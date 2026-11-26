from pathlib import Path

import pytest
from cheloassistant_engine.errors import MissingWorktreeError
from cheloassistant_engine.job import Job
from cheloassistant_engine.stage import Stage


def make_job(worktree: str | None) -> Job:
    return Job(
        id="001-fix-login",
        project="/projects/shop",
        stage=Stage.BUILD,
        base_branch="main",
        branch="feat/x",
        worktree=worktree,
        round=1,
    )


def test_require_worktree_returns_the_worktree_as_a_path() -> None:
    assert make_job("/wt/001").require_worktree() == Path("/wt/001")


def test_require_worktree_refuses_a_job_that_has_none() -> None:
    with pytest.raises(MissingWorktreeError, match="001-fix-login"):
        make_job(None).require_worktree()
