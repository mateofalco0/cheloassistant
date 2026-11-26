import io
from pathlib import Path

import pytest
from cheloassistant_engine.cli import main, resolve_home
from cheloassistant_engine.job_store import JobStore
from cheloassistant_engine.stage import Stage
from git_helpers import connect_origin, run_git
from job_helpers import write_build, write_context, write_review, write_spec

JOB_ID = "001-fix-login"


def run_cli(argv: list[str], home: Path, stdin_text: str = "") -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = main(
        argv,
        {"CHELOASSISTANT_HOME": str(home)},
        io.StringIO(stdin_text),
        stdout,
        stderr,
    )
    return code, stdout.getvalue(), stderr.getvalue()


def create_job(project: Path, home: Path) -> None:
    run_cli(["create", "--project", str(project)], home, "Fix login")


def create_job_with_context(project: Path, home: Path) -> None:
    create_job(project, home)
    write_context(home, JOB_ID)
    run_cli(["save-context", JOB_ID], home)


def create_job_at_spec(project: Path, home: Path) -> None:
    create_job_with_context(project, home)
    run_cli(["worktree", JOB_ID, "--branch", "feat/fix-login"], home)


def test_home_comes_from_the_environment_when_set() -> None:
    assert resolve_home({"CHELOASSISTANT_HOME": "/custom"}) == Path("/custom")


def test_home_defaults_to_a_folder_in_the_user_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))

    assert resolve_home({}) == tmp_path / ".cheloassistant"


def test_create_prints_the_job_id_then_its_folder_and_stores_the_ticket(
    git_project: Path, home: Path
) -> None:
    code, out, err = run_cli(["create", "--project", str(git_project)], home, "Fix login\n")

    folder = home / "jobs" / JOB_ID
    assert (code, out, err) == (0, f"{JOB_ID}\n{folder}\n", "")
    assert (folder / "ticket.md").read_text() == "Fix login\n"


def test_create_outside_a_repository_reports_an_error(tmp_path: Path, home: Path) -> None:
    code, out, err = run_cli(["create", "--project", str(tmp_path)], home, "Fix login")

    assert code == 1
    assert out == ""
    assert err.startswith("error:")


def test_create_with_an_empty_ticket_reports_an_error(git_project: Path, home: Path) -> None:
    code, _, err = run_cli(["create", "--project", str(git_project)], home, "")

    assert code == 1
    assert "ticket" in err


def test_save_context_reads_the_file_in_the_job_folder_and_moves_to_worktree(
    git_project: Path, home: Path
) -> None:
    create_job(git_project, home)
    write_context(home, JOB_ID)

    code, out, err = run_cli(["save-context", JOB_ID], home)

    assert (code, out, err) == (0, "", "")
    assert JobStore(home).load(JOB_ID).stage is Stage.WORKTREE


def test_save_context_without_the_file_reports_an_error(git_project: Path, home: Path) -> None:
    create_job(git_project, home)

    code, _, err = run_cli(["save-context", JOB_ID], home)

    assert code == 1
    assert "context" in err


def test_save_context_for_an_unknown_job_reports_an_error(home: Path) -> None:
    code, _, err = run_cli(["save-context", "001-missing"], home)

    assert code == 1
    assert err.startswith("error:")


def test_worktree_prints_its_path_and_moves_the_job_to_spec(git_project: Path, home: Path) -> None:
    create_job_with_context(git_project, home)

    code, out, _ = run_cli(["worktree", JOB_ID, "--branch", "feat/fix-login"], home)

    expected = home / "worktrees" / JOB_ID
    assert (code, out) == (0, f"{expected}\n")
    assert run_git(expected, "branch", "--show-current") == "feat/fix-login"
    assert JobStore(home).load(JOB_ID).stage is Stage.SPEC


def test_worktree_with_an_invalid_branch_reports_an_error(git_project: Path, home: Path) -> None:
    create_job_with_context(git_project, home)

    code, _, err = run_cli(["worktree", JOB_ID, "--branch", "has space"], home)

    assert code == 1
    assert err.startswith("error:")


def test_worktree_before_the_context_reports_an_error(git_project: Path, home: Path) -> None:
    create_job(git_project, home)

    code, _, err = run_cli(["worktree", JOB_ID, "--branch", "feat/x"], home)

    assert code == 1
    assert "context" in err


def test_save_spec_reads_the_file_in_the_job_folder_and_moves_to_build(
    git_project: Path, home: Path
) -> None:
    create_job_at_spec(git_project, home)
    write_spec(home, JOB_ID)

    code, out, err = run_cli(["save-spec", JOB_ID], home)

    assert (code, out, err) == (0, "", "")
    assert JobStore(home).load(JOB_ID).stage is Stage.BUILD


def test_save_spec_without_the_file_reports_an_error(git_project: Path, home: Path) -> None:
    create_job_at_spec(git_project, home)

    code, _, err = run_cli(["save-spec", JOB_ID], home)

    assert code == 1
    assert "spec" in err


def test_header_prints_the_one_line_description_of_the_job(git_project: Path, home: Path) -> None:
    create_job_at_spec(git_project, home)

    code, out, _ = run_cli(["header", JOB_ID], home)

    assert code == 0
    assert out == (
        f"Job: {JOB_ID}. Job folder: {home / 'jobs' / JOB_ID}/. Project: {git_project}. "
        f"Worktree: {home / 'worktrees' / JOB_ID}. Branch: feat/fix-login. Base: main. Round: 1.\n"
    )


def test_header_for_an_unknown_job_reports_an_error(home: Path) -> None:
    code, _, err = run_cli(["header", "001-missing"], home)

    assert code == 1
    assert err.startswith("error:")


@pytest.mark.parametrize("argv", [[], ["unknown"]])
def test_a_missing_or_unknown_subcommand_is_a_usage_error(argv: list[str], home: Path) -> None:
    with pytest.raises(SystemExit) as raised:
        run_cli(argv, home)

    assert raised.value.code == 2


def create_job_at_build(project: Path, home: Path) -> None:
    create_job_at_spec(project, home)
    write_spec(home, JOB_ID)
    run_cli(["save-spec", JOB_ID], home)


def test_save_build_moves_a_job_with_changes_to_review(git_project: Path, home: Path) -> None:
    create_job_at_build(git_project, home)
    (home / "worktrees" / JOB_ID / "new.txt").write_text("new\n")
    write_build(home, JOB_ID)

    code, out, err = run_cli(["save-build", JOB_ID], home)

    assert (code, out, err) == (0, "", "")
    assert JobStore(home).load(JOB_ID).stage is Stage.REVIEW


def test_save_build_without_changes_reports_an_error(git_project: Path, home: Path) -> None:
    create_job_at_build(git_project, home)
    write_build(home, JOB_ID)

    code, _, err = run_cli(["save-build", JOB_ID], home)

    assert code == 1
    assert "no changes" in err


def test_save_build_for_an_unknown_job_reports_an_error(home: Path) -> None:
    code, _, err = run_cli(["save-build", "001-missing"], home)

    assert code == 1
    assert err.startswith("error:")


def test_save_spec_refuses_a_blocked_spec(git_project: Path, home: Path) -> None:
    create_job_at_spec(git_project, home)
    write_spec(home, JOB_ID, "BLOCKED: the ticket does not say which view\n")

    code, _, err = run_cli(["save-spec", JOB_ID], home)

    assert code == 1
    assert "blocked" in err


def create_job_at_review(project: Path, home: Path) -> None:
    create_job_at_build(project, home)
    (home / "worktrees" / JOB_ID / "new.txt").write_text("new\n")
    write_build(home, JOB_ID)
    run_cli(["save-build", JOB_ID], home)


def test_save_review_prints_approve_when_the_review_passes(git_project: Path, home: Path) -> None:
    create_job_at_review(git_project, home)
    write_review(home, JOB_ID, 1, "VERDICT: PASS\n")

    code, out, err = run_cli(["save-review", JOB_ID], home)

    assert (code, out, err) == (0, "approve\n", "")


def test_save_review_prints_build_when_changes_are_requested(git_project: Path, home: Path) -> None:
    create_job_at_review(git_project, home)
    write_review(home, JOB_ID, 1, "VERDICT: CHANGES\n")

    code, out, _ = run_cli(["save-review", JOB_ID], home)

    assert (code, out) == (0, "build\n")


def test_save_review_without_a_verdict_reports_an_error(git_project: Path, home: Path) -> None:
    create_job_at_review(git_project, home)
    write_review(home, JOB_ID, 1, "Looks fine.\n")

    code, _, err = run_cli(["save-review", JOB_ID], home)

    assert code == 1
    assert "verdict" in err


def test_save_review_for_an_unknown_job_reports_an_error(home: Path) -> None:
    code, _, err = run_cli(["save-review", "001-missing"], home)

    assert code == 1
    assert err.startswith("error:")


def create_job_at_ready(project: Path, home: Path) -> None:
    create_job_at_review(project, home)
    write_review(home, JOB_ID, 1, "VERDICT: PASS\n")
    run_cli(["save-review", JOB_ID], home)
    (home / "jobs" / JOB_ID / "decision.md").write_text("DECISION: APPROVE\n")
    run_cli(["save-decision", JOB_ID], home)


def test_save_decision_prints_ready_when_the_approver_approves(
    git_project: Path, home: Path
) -> None:
    create_job_at_review(git_project, home)
    write_review(home, JOB_ID, 1, "VERDICT: PASS\n")
    run_cli(["save-review", JOB_ID], home)
    (home / "jobs" / JOB_ID / "decision.md").write_text("DECISION: APPROVE\n")

    code, out, err = run_cli(["save-decision", JOB_ID], home)

    assert (code, out, err) == (0, "ready\n", "")


def test_save_decision_without_a_decision_reports_an_error(git_project: Path, home: Path) -> None:
    create_job_at_review(git_project, home)

    code, _, err = run_cli(["save-decision", JOB_ID], home)

    assert code == 1
    assert err.startswith("error:")


def test_changes_lists_one_changed_path_per_line(git_project: Path, home: Path) -> None:
    create_job_at_ready(git_project, home)

    code, out, _ = run_cli(["changes", JOB_ID], home)

    assert (code, out) == (0, "new.txt\n")


def test_changes_for_an_unknown_job_reports_an_error(home: Path) -> None:
    code, _, err = run_cli(["changes", "001-missing"], home)

    assert code == 1
    assert err.startswith("error:")


def test_commit_commits_the_named_paths_with_the_message_file(
    git_project: Path, home: Path
) -> None:
    create_job_at_ready(git_project, home)
    (home / "jobs" / JOB_ID / "commit-message.md").write_text("feat: add it\n\nIt is needed.\n")

    code, out, err = run_cli(["commit", JOB_ID, "--path", "new.txt"], home)

    assert (code, out, err) == (0, "committed\n", "")
    assert run_git(home / "worktrees" / JOB_ID, "log", "-1", "--format=%s") == "feat: add it"


def test_commit_with_a_bad_message_reports_an_error(git_project: Path, home: Path) -> None:
    create_job_at_ready(git_project, home)
    (home / "jobs" / JOB_ID / "commit-message.md").write_text("added it\n")

    code, _, err = run_cli(["commit", JOB_ID, "--path", "new.txt"], home)

    assert code == 1
    assert "type" in err


def test_commit_needs_at_least_one_path(git_project: Path, home: Path) -> None:
    with pytest.raises(SystemExit) as raised:
        run_cli(["commit", JOB_ID], home)

    assert raised.value.code == 2


def test_push_publishes_the_branch(git_project: Path, origin: Path, home: Path) -> None:
    connect_origin(git_project, origin)
    create_job_at_ready(git_project, home)
    (home / "jobs" / JOB_ID / "commit-message.md").write_text("feat: add it\n\nIt is needed.\n")
    run_cli(["commit", JOB_ID, "--path", "new.txt"], home)

    code, out, err = run_cli(["push", JOB_ID], home)

    assert (code, out, err) == (0, "pushed\n", "")


def test_push_without_a_commit_reports_an_error(
    git_project: Path, origin: Path, home: Path
) -> None:
    connect_origin(git_project, origin)
    create_job_at_ready(git_project, home)

    code, _, err = run_cli(["push", JOB_ID], home)

    assert code == 1
    assert err.startswith("error:")
