import os
from pathlib import Path

import pytest
from git_helpers import commit_file, run_git


@pytest.fixture(autouse=True)
def isolated_git_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.com")


@pytest.fixture
def git_project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    run_git(project, "init", "-b", "main")
    commit_file(project, "README.md", "hello\n")
    return project


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path / "chelo-home"


@pytest.fixture
def origin(tmp_path: Path) -> Path:
    path = tmp_path / "origin.git"
    path.mkdir()
    run_git(path, "init", "--bare", "-b", "main")
    return path
