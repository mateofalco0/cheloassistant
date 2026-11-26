from pathlib import Path

import pytest
from cheloassistant_engine.errors import (
    BuildRefusedError,
    DecisionRefusedError,
    EmptyTextError,
    GitActionRefusedError,
    GitCommandError,
    IllegalTransitionError,
    JobNotFoundError,
    ReviewRefusedError,
    SpecBlockedError,
)
from cheloassistant_engine.git_client import GitClient
from cheloassistant_engine.job import Job
from cheloassistant_engine.job_store import JobStore
from cheloassistant_engine.stage import Stage
from cheloassistant_engine.ticket_workflow import TicketWorkflow
from git_helpers import commit_file, connect_origin, run_git
from job_helpers import (
    write_build,
    write_commit_message,
    write_context,
    write_decision,
    write_review,
    write_spec,
)


def make_workflow(home: Path) -> TicketWorkflow:
    return TicketWorkflow(JobStore(home), GitClient(), home / "worktrees")


def job_with_context(workflow: TicketWorkflow, project: Path, home: Path) -> Job:
    job = workflow.start(project, "Fix login")
    write_context(home, job.id)
    return workflow.record_context(job.id)


def test_start_records_the_branch_the_project_is_on_as_the_base(
    git_project: Path, home: Path
) -> None:
    run_git(git_project, "checkout", "-b", "feature/parent")

    job = make_workflow(home).start(git_project, "Fix login")

    assert job.base_branch == "feature/parent"
    assert job.stage is Stage.CONTEXT


def test_start_outside_a_repository_fails_and_creates_no_job(tmp_path: Path, home: Path) -> None:
    with pytest.raises(GitCommandError):
        make_workflow(home).start(tmp_path, "Fix login")

    assert list(home.rglob("job.json")) == []


def test_start_with_a_blank_ticket_fails(git_project: Path, home: Path) -> None:
    with pytest.raises(EmptyTextError):
        make_workflow(home).start(git_project, " ")


def test_the_job_folder_is_under_the_home(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = workflow.start(git_project, "Fix login")

    assert workflow.job_folder(job.id) == home / "jobs" / job.id


def test_record_context_moves_the_job_to_worktree(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)

    assert job_with_context(workflow, git_project, home).stage is Stage.WORKTREE


def test_prepare_worktree_creates_the_branch_in_its_own_folder(
    git_project: Path, home: Path
) -> None:
    workflow = make_workflow(home)
    job = job_with_context(workflow, git_project, home)

    prepared = workflow.prepare_worktree(job.id, "feat/fix-login")

    expected = home / "worktrees" / job.id
    assert prepared.stage is Stage.SPEC
    assert prepared.worktree == str(expected)
    assert run_git(expected, "branch", "--show-current") == "feat/fix-login"


def test_prepare_worktree_branches_from_the_jobs_base_not_from_the_current_checkout(
    git_project: Path, home: Path
) -> None:
    run_git(git_project, "checkout", "-b", "develop")
    commit_file(git_project, "develop.txt", "only on develop\n")
    workflow = make_workflow(home)
    job = job_with_context(workflow, git_project, home)
    run_git(git_project, "checkout", "main")

    prepared = workflow.prepare_worktree(job.id, "feat/x")

    assert prepared.worktree is not None
    assert (Path(prepared.worktree) / "develop.txt").exists()


def test_prepare_worktree_before_the_context_creates_nothing(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = workflow.start(git_project, "Fix login")

    with pytest.raises(IllegalTransitionError):
        workflow.prepare_worktree(job.id, "feat/x")

    assert not (home / "worktrees" / job.id).exists()
    assert run_git(git_project, "branch", "--list", "feat/x") == ""


def test_prepare_worktree_with_an_invalid_branch_keeps_the_job_at_worktree(
    git_project: Path, home: Path
) -> None:
    workflow = make_workflow(home)
    job = job_with_context(workflow, git_project, home)

    with pytest.raises(GitCommandError):
        workflow.prepare_worktree(job.id, "has space")

    assert JobStore(home).load(job.id).stage is Stage.WORKTREE


def test_prepare_worktree_cannot_run_twice(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_with_context(workflow, git_project, home)
    workflow.prepare_worktree(job.id, "feat/one")

    with pytest.raises(IllegalTransitionError):
        workflow.prepare_worktree(job.id, "feat/two")


def test_record_spec_moves_the_job_to_build(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_with_context(workflow, git_project, home)
    workflow.prepare_worktree(job.id, "feat/fix-login")
    write_spec(home, job.id)

    assert workflow.record_spec(job.id).stage is Stage.BUILD


def test_header_lists_the_paths_and_branches_of_a_prepared_job(
    git_project: Path, home: Path
) -> None:
    workflow = make_workflow(home)
    job = job_with_context(workflow, git_project, home)
    workflow.prepare_worktree(job.id, "feat/fix-login")

    assert workflow.header(job.id) == (
        f"Job: {job.id}. Job folder: {home / 'jobs' / job.id}/. Project: {git_project}. "
        f"Worktree: {home / 'worktrees' / job.id}. Branch: feat/fix-login. Base: main. Round: 1."
    )


def test_header_marks_what_does_not_exist_yet(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = workflow.start(git_project, "Fix login")

    assert workflow.header(job.id).endswith("Worktree: none. Branch: none. Base: main. Round: 1.")


def test_header_for_an_unknown_job_fails(home: Path) -> None:
    with pytest.raises(JobNotFoundError):
        make_workflow(home).header("001-missing")


def job_at_build(workflow: TicketWorkflow, project: Path, home: Path) -> Job:
    job = job_with_context(workflow, project, home)
    workflow.prepare_worktree(job.id, "feat/fix-login")
    write_spec(home, job.id)
    return workflow.record_spec(job.id)


def leave_changes(home: Path, job: Job) -> None:
    (home / "worktrees" / job.id / "new.txt").write_text("new\n")


def test_record_build_moves_the_job_to_review(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_build(workflow, git_project, home)
    leave_changes(home, job)
    write_build(home, job.id)

    assert workflow.record_build(job.id).stage is Stage.REVIEW


def test_record_build_refuses_a_build_that_is_not_ready(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_build(workflow, git_project, home)
    leave_changes(home, job)
    write_build(home, job.id, "STATUS: BLOCKED\nNeed a decision.\n")

    with pytest.raises(BuildRefusedError, match="BLOCKED"):
        workflow.record_build(job.id)

    assert JobStore(home).load(job.id).stage is Stage.BUILD


def test_record_build_needs_the_build_report(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_build(workflow, git_project, home)
    leave_changes(home, job)

    with pytest.raises(EmptyTextError, match=r"build\.md"):
        workflow.record_build(job.id)


def test_record_build_refuses_a_build_that_left_no_changes(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_build(workflow, git_project, home)
    write_build(home, job.id)

    with pytest.raises(BuildRefusedError, match="no changes"):
        workflow.record_build(job.id)

    assert JobStore(home).load(job.id).stage is Stage.BUILD


def test_record_build_refuses_a_builder_that_committed(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_build(workflow, git_project, home)
    commit_file(home / "worktrees" / job.id, "new.txt", "new\n")
    write_build(home, job.id)

    with pytest.raises(BuildRefusedError, match="commit"):
        workflow.record_build(job.id)

    assert JobStore(home).load(job.id).stage is Stage.BUILD


def test_record_build_cannot_run_before_the_build_stage(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_with_context(workflow, git_project, home)
    workflow.prepare_worktree(job.id, "feat/fix-login")
    write_build(home, job.id)

    with pytest.raises(IllegalTransitionError):
        workflow.record_build(job.id)


def test_record_spec_refuses_a_spec_the_writer_marked_as_blocked(
    git_project: Path, home: Path
) -> None:
    workflow = make_workflow(home)
    job = job_with_context(workflow, git_project, home)
    workflow.prepare_worktree(job.id, "feat/fix-login")
    write_spec(home, job.id, "BLOCKED: the ticket does not say which view\n")

    with pytest.raises(SpecBlockedError, match="which view"):
        workflow.record_spec(job.id)

    assert JobStore(home).load(job.id).stage is Stage.SPEC


def job_at_review(workflow: TicketWorkflow, project: Path, home: Path) -> Job:
    job = job_at_build(workflow, project, home)
    leave_changes(home, job)
    write_build(home, job.id)
    return workflow.record_build(job.id)


def test_a_passing_review_sends_the_job_to_approval(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_review(workflow, git_project, home)
    write_review(home, job.id, 1, "VERDICT: PASS\nAll good.\n")

    reviewed = workflow.record_review(job.id)

    assert (reviewed.stage, reviewed.round) == (Stage.APPROVE, 1)


def test_a_review_asking_for_changes_starts_the_next_round(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_review(workflow, git_project, home)
    write_review(home, job.id, 1, "VERDICT: CHANGES\n1. Fix it.\n")

    reviewed = workflow.record_review(job.id)

    assert (reviewed.stage, reviewed.round) == (Stage.BUILD, 2)
    assert (home / "jobs" / job.id / "build-1.md").exists()


def test_the_next_round_needs_a_new_build_report(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_review(workflow, git_project, home)
    write_review(home, job.id, 1, "VERDICT: CHANGES\n")
    workflow.record_review(job.id)

    with pytest.raises(EmptyTextError, match=r"build\.md"):
        workflow.record_build(job.id)


def test_each_round_is_judged_by_its_own_review(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_review(workflow, git_project, home)
    write_review(home, job.id, 1, "VERDICT: CHANGES\n")
    workflow.record_review(job.id)
    write_build(home, job.id)
    workflow.record_build(job.id)
    write_review(home, job.id, 2, "VERDICT: PASS\n")

    assert workflow.record_review(job.id).stage is Stage.APPROVE


def test_changes_still_requested_in_the_last_round_go_to_a_human(
    git_project: Path, home: Path
) -> None:
    workflow = make_workflow(home)
    job = job_at_review(workflow, git_project, home)
    for round_number in (1, 2):
        write_review(home, job.id, round_number, "VERDICT: CHANGES\n")
        workflow.record_review(job.id)
        write_build(home, job.id)
        workflow.record_build(job.id)
    write_review(home, job.id, 3, "VERDICT: CHANGES\n")

    reviewed = workflow.record_review(job.id)

    assert (reviewed.stage, reviewed.round) == (Stage.NEEDS_HUMAN, 3)


def test_a_review_without_a_verdict_is_refused_and_the_stage_stays(
    git_project: Path, home: Path
) -> None:
    workflow = make_workflow(home)
    job = job_at_review(workflow, git_project, home)
    write_review(home, job.id, 1, "Looks fine to me.\n")

    with pytest.raises(ReviewRefusedError, match="verdict"):
        workflow.record_review(job.id)

    assert JobStore(home).load(job.id).stage is Stage.REVIEW


def test_a_missing_review_report_is_refused(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_review(workflow, git_project, home)

    with pytest.raises(EmptyTextError, match=r"review-1\.md"):
        workflow.record_review(job.id)


def test_record_review_cannot_run_before_the_review_stage(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_build(workflow, git_project, home)
    write_review(home, job.id, 1, "VERDICT: PASS\n")

    with pytest.raises(IllegalTransitionError):
        workflow.record_review(job.id)


def job_at_approve(workflow: TicketWorkflow, project: Path, home: Path) -> Job:
    job = job_at_review(workflow, project, home)
    write_review(home, job.id, 1, "VERDICT: PASS\n")
    return workflow.record_review(job.id)


APPROVED = "DECISION: APPROVE\nSuggested message in the report.\n"
COMMIT_MESSAGE = "feat: add the widget\n\nThe overview needs it to show progress.\n"


def job_at_ready(workflow: TicketWorkflow, project: Path, home: Path) -> Job:
    job = job_at_approve(workflow, project, home)
    write_decision(home, job.id, APPROVED)
    return workflow.record_decision(job.id)


def job_at_committed(workflow: TicketWorkflow, project: Path, home: Path) -> Job:
    job = job_at_ready(workflow, project, home)
    write_commit_message(home, job.id, COMMIT_MESSAGE)
    return workflow.commit(job.id, ["new.txt"])


def test_an_approving_decision_makes_the_job_ready(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)

    assert job_at_ready(workflow, git_project, home).stage is Stage.READY


def test_an_escalating_decision_sends_the_job_to_a_human(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_approve(workflow, git_project, home)
    write_decision(home, job.id, "DECISION: ESCALATE\nThe ticket was ambiguous.\n")

    assert workflow.record_decision(job.id).stage is Stage.NEEDS_HUMAN


def test_a_decision_without_a_verdict_is_refused(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_approve(workflow, git_project, home)
    write_decision(home, job.id, "Seems fine.\n")

    with pytest.raises(DecisionRefusedError, match="decision"):
        workflow.record_decision(job.id)

    assert JobStore(home).load(job.id).stage is Stage.APPROVE


def test_a_missing_decision_report_is_refused(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_approve(workflow, git_project, home)

    with pytest.raises(EmptyTextError, match=r"decision\.md"):
        workflow.record_decision(job.id)


def test_record_decision_cannot_run_before_approval(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_review(workflow, git_project, home)
    write_decision(home, job.id, APPROVED)

    with pytest.raises(IllegalTransitionError):
        workflow.record_decision(job.id)


def test_changed_paths_lists_the_files_the_builder_left(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_ready(workflow, git_project, home)

    assert workflow.changed_paths(job.id) == ["new.txt"]


def test_commit_commits_the_named_files_and_moves_to_committed(
    git_project: Path, home: Path
) -> None:
    workflow = make_workflow(home)
    job = job_at_ready(workflow, git_project, home)
    (home / "worktrees" / job.id / "other.txt").write_text("other\n")
    write_commit_message(home, job.id, COMMIT_MESSAGE)

    committed = workflow.commit(job.id, ["new.txt"])

    worktree = home / "worktrees" / job.id
    assert committed.stage is Stage.COMMITTED
    assert run_git(worktree, "show", "--name-only", "--format=", "HEAD") == "new.txt"
    assert run_git(worktree, "log", "-1", "--format=%s") == "feat: add the widget"
    assert workflow.changed_paths(job.id) == ["other.txt"]


def test_commit_needs_the_message_file(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_ready(workflow, git_project, home)

    with pytest.raises(EmptyTextError, match=r"commit-message\.md"):
        workflow.commit(job.id, ["new.txt"])


def test_commit_refuses_a_bad_message_and_commits_nothing(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_ready(workflow, git_project, home)
    write_commit_message(home, job.id, "added the widget\n")

    with pytest.raises(GitActionRefusedError):
        workflow.commit(job.id, ["new.txt"])

    assert JobStore(home).load(job.id).stage is Stage.READY
    assert workflow.changed_paths(job.id) == ["new.txt"]


def test_commit_refuses_a_file_that_was_not_changed(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_ready(workflow, git_project, home)
    write_commit_message(home, job.id, COMMIT_MESSAGE)

    with pytest.raises(GitActionRefusedError, match="README.md"):
        workflow.commit(job.id, ["README.md"])


def test_commit_cannot_run_before_the_job_is_ready(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_approve(workflow, git_project, home)
    write_commit_message(home, job.id, COMMIT_MESSAGE)

    with pytest.raises(IllegalTransitionError):
        workflow.commit(job.id, ["new.txt"])


def test_push_publishes_the_branch_and_moves_to_pushed(
    git_project: Path, origin: Path, home: Path
) -> None:
    connect_origin(git_project, origin)
    workflow = make_workflow(home)
    job = job_at_committed(workflow, git_project, home)

    pushed = workflow.push(job.id)

    assert pushed.stage is Stage.PUSHED
    assert GitClient().remote_has_branch(git_project, "origin", "feat/fix-login")


def test_push_refuses_a_project_with_no_origin(git_project: Path, home: Path) -> None:
    workflow = make_workflow(home)
    job = job_at_committed(workflow, git_project, home)

    with pytest.raises(GitActionRefusedError, match="origin"):
        workflow.push(job.id)

    assert JobStore(home).load(job.id).stage is Stage.COMMITTED


def test_push_refuses_a_base_branch_that_is_not_on_origin(
    git_project: Path, origin: Path, home: Path
) -> None:
    run_git(git_project, "remote", "add", "origin", str(origin))
    workflow = make_workflow(home)
    job = job_at_committed(workflow, git_project, home)

    with pytest.raises(GitActionRefusedError, match="main"):
        workflow.push(job.id)


def test_push_never_publishes_a_protected_branch_name(
    git_project: Path, origin: Path, home: Path
) -> None:
    connect_origin(git_project, origin)
    workflow = make_workflow(home)
    job = job_with_context(workflow, git_project, home)
    workflow.prepare_worktree(job.id, "master")
    write_spec(home, job.id)
    workflow.record_spec(job.id)
    leave_changes(home, job)
    write_build(home, job.id)
    workflow.record_build(job.id)
    write_review(home, job.id, 1, "VERDICT: PASS\n")
    workflow.record_review(job.id)
    write_decision(home, job.id, APPROVED)
    workflow.record_decision(job.id)
    write_commit_message(home, job.id, COMMIT_MESSAGE)
    workflow.commit(job.id, ["new.txt"])

    with pytest.raises(GitActionRefusedError, match="master"):
        workflow.push(job.id)


def test_push_refuses_a_worktree_that_left_its_branch(
    git_project: Path, origin: Path, home: Path
) -> None:
    connect_origin(git_project, origin)
    workflow = make_workflow(home)
    job = job_at_committed(workflow, git_project, home)
    run_git(home / "worktrees" / job.id, "checkout", "-b", "elsewhere")

    with pytest.raises(GitActionRefusedError, match="elsewhere"):
        workflow.push(job.id)


def test_push_cannot_run_before_the_commit(git_project: Path, origin: Path, home: Path) -> None:
    connect_origin(git_project, origin)
    workflow = make_workflow(home)
    job = job_at_ready(workflow, git_project, home)

    with pytest.raises(IllegalTransitionError):
        workflow.push(job.id)
