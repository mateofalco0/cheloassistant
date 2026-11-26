from pathlib import Path

import pytest
from cheloassistant_engine.errors import GitCommandError
from cheloassistant_engine.git_client import GitClient
from git_helpers import commit_file, connect_origin, run_git


def test_current_branch_returns_the_checked_out_branch(git_project: Path) -> None:
    assert GitClient().current_branch(git_project) == "main"


def test_current_branch_refuses_a_detached_head(git_project: Path) -> None:
    run_git(git_project, "checkout", "--detach")

    with pytest.raises(GitCommandError):
        GitClient().current_branch(git_project)


def test_current_branch_refuses_a_folder_that_is_not_a_repository(tmp_path: Path) -> None:
    with pytest.raises(GitCommandError):
        GitClient().current_branch(tmp_path)


def test_a_missing_git_executable_is_reported_as_a_git_error(
    git_project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", "")

    with pytest.raises(GitCommandError, match="not installed"):
        GitClient().current_branch(git_project)


@pytest.mark.parametrize("name", ["feat/dark-mode", "fix/login_bug", "chore/x"])
def test_valid_branch_names_are_accepted(name: str) -> None:
    assert GitClient().is_valid_branch_name(name)


@pytest.mark.parametrize("name", ["", "has space", "..bad", "-option", "ends.lock", "a//b"])
def test_invalid_branch_names_are_refused(name: str) -> None:
    assert not GitClient().is_valid_branch_name(name)


def test_add_worktree_checks_out_a_new_branch_from_the_base(
    git_project: Path, tmp_path: Path
) -> None:
    destination = tmp_path / "wt"

    GitClient().add_worktree(git_project, "main", "feat/dark-mode", destination)

    assert (destination / "README.md").read_text() == "hello\n"
    assert run_git(destination, "branch", "--show-current") == "feat/dark-mode"


def test_add_worktree_branches_from_the_base_not_from_the_current_checkout(
    git_project: Path, tmp_path: Path
) -> None:
    run_git(git_project, "checkout", "-b", "develop")
    commit_file(git_project, "develop.txt", "only on develop\n")
    run_git(git_project, "checkout", "main")
    destination = tmp_path / "wt"

    GitClient().add_worktree(git_project, "develop", "feat/x", destination)

    assert (destination / "develop.txt").exists()


def test_add_worktree_leaves_the_main_checkout_untouched(git_project: Path, tmp_path: Path) -> None:
    (git_project / "wip.txt").write_text("unfinished\n")
    destination = tmp_path / "wt"

    GitClient().add_worktree(git_project, "main", "feat/x", destination)

    assert not (destination / "wip.txt").exists()
    assert (git_project / "wip.txt").exists()
    assert run_git(git_project, "branch", "--show-current") == "main"


def test_add_worktree_refuses_a_branch_that_already_exists(
    git_project: Path, tmp_path: Path
) -> None:
    run_git(git_project, "branch", "feat/taken")

    with pytest.raises(GitCommandError):
        GitClient().add_worktree(git_project, "main", "feat/taken", tmp_path / "wt")


def test_add_worktree_refuses_an_invalid_branch_name_and_creates_nothing(
    git_project: Path, tmp_path: Path
) -> None:
    destination = tmp_path / "wt"

    with pytest.raises(GitCommandError, match="has space"):
        GitClient().add_worktree(git_project, "main", "has space", destination)

    assert not destination.exists()


def test_add_worktree_refuses_an_unknown_base(git_project: Path, tmp_path: Path) -> None:
    with pytest.raises(GitCommandError):
        GitClient().add_worktree(git_project, "missing", "feat/x", tmp_path / "wt")


def test_add_worktree_refuses_a_folder_that_is_not_a_repository(tmp_path: Path) -> None:
    with pytest.raises(GitCommandError):
        GitClient().add_worktree(tmp_path, "main", "feat/x", tmp_path / "wt")


def test_commits_since_counts_commits_made_after_the_base(
    git_project: Path, tmp_path: Path
) -> None:
    destination = tmp_path / "wt"
    GitClient().add_worktree(git_project, "main", "feat/x", destination)
    assert GitClient().commits_since(destination, "main") == 0

    commit_file(destination, "new.txt", "new\n")

    assert GitClient().commits_since(destination, "main") == 1


def test_commits_since_refuses_an_unknown_base(git_project: Path) -> None:
    with pytest.raises(GitCommandError):
        GitClient().commits_since(git_project, "missing")


def test_has_changes_is_false_for_a_clean_checkout(git_project: Path) -> None:
    assert not GitClient().has_changes(git_project)


def test_has_changes_sees_an_untracked_file(git_project: Path) -> None:
    (git_project / "new.txt").write_text("new\n")

    assert GitClient().has_changes(git_project)


def test_has_changes_sees_a_modified_file(git_project: Path) -> None:
    (git_project / "README.md").write_text("changed\n")

    assert GitClient().has_changes(git_project)


def test_has_changes_refuses_a_folder_that_is_not_a_repository(tmp_path: Path) -> None:
    with pytest.raises(GitCommandError):
        GitClient().has_changes(tmp_path)


def test_changed_paths_lists_modified_and_untracked_files_one_by_one(git_project: Path) -> None:
    (git_project / "README.md").write_text("changed\n")
    (git_project / "docs").mkdir()
    (git_project / "docs" / "a.md").write_text("a\n")
    (git_project / "docs" / "b.md").write_text("b\n")

    assert sorted(GitClient().changed_paths(git_project)) == ["README.md", "docs/a.md", "docs/b.md"]


def test_changed_paths_keeps_names_with_spaces(git_project: Path) -> None:
    (git_project / "my notes.md").write_text("n\n")

    assert GitClient().changed_paths(git_project) == ["my notes.md"]


def test_changed_paths_reports_a_rename_by_its_new_name(git_project: Path) -> None:
    run_git(git_project, "mv", "README.md", "GUIDE.md")

    assert GitClient().changed_paths(git_project) == ["GUIDE.md"]


def test_changed_paths_is_empty_for_a_clean_checkout(git_project: Path) -> None:
    assert GitClient().changed_paths(git_project) == []


def test_changed_paths_refuses_a_folder_that_is_not_a_repository(tmp_path: Path) -> None:
    with pytest.raises(GitCommandError):
        GitClient().changed_paths(tmp_path)


def test_commit_paths_commits_only_the_named_files(git_project: Path) -> None:
    (git_project / "a.txt").write_text("a\n")
    (git_project / "b.txt").write_text("b\n")

    GitClient().commit_paths(git_project, ["a.txt"], "feat: add a\n\nWhy.\n")

    assert run_git(git_project, "log", "-1", "--format=%B") == "feat: add a\n\nWhy."
    assert run_git(git_project, "show", "--name-only", "--format=", "HEAD") == "a.txt"
    assert GitClient().changed_paths(git_project) == ["b.txt"]


def test_commit_paths_refuses_a_file_with_nothing_to_commit(git_project: Path) -> None:
    with pytest.raises(GitCommandError):
        GitClient().commit_paths(git_project, ["README.md"], "fix: nothing\n\nWhy.\n")


def test_has_remote_tells_whether_the_remote_is_configured(git_project: Path, origin: Path) -> None:
    assert not GitClient().has_remote(git_project, "origin")

    connect_origin(git_project, origin)

    assert GitClient().has_remote(git_project, "origin")


def test_remote_has_branch_tells_which_branches_were_published(
    git_project: Path, origin: Path
) -> None:
    connect_origin(git_project, origin)

    assert GitClient().remote_has_branch(git_project, "origin", "main")
    assert not GitClient().remote_has_branch(git_project, "origin", "feat/x")


def test_remote_has_branch_refuses_an_unreachable_remote(git_project: Path, tmp_path: Path) -> None:
    run_git(git_project, "remote", "add", "origin", str(tmp_path / "missing.git"))

    with pytest.raises(GitCommandError):
        GitClient().remote_has_branch(git_project, "origin", "main")


def test_push_branch_publishes_it_and_tracks_it(
    git_project: Path, origin: Path, tmp_path: Path
) -> None:
    connect_origin(git_project, origin)
    destination = tmp_path / "wt"
    GitClient().add_worktree(git_project, "main", "feat/x", destination)
    commit_file(destination, "n.txt", "n\n")

    GitClient().push_branch(destination, "origin", "feat/x")

    assert GitClient().remote_has_branch(git_project, "origin", "feat/x")
    assert run_git(destination, "rev-parse", "--abbrev-ref", "feat/x@{upstream}") == "origin/feat/x"


def test_push_branch_refuses_an_invalid_branch_name(git_project: Path, origin: Path) -> None:
    connect_origin(git_project, origin)

    with pytest.raises(GitCommandError):
        GitClient().push_branch(git_project, "origin", "-f")
