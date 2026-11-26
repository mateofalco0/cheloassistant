from collections.abc import Sequence
from pathlib import Path

from cheloassistant_engine.commit_policy import CommitPolicy
from cheloassistant_engine.errors import (
    BuildRefusedError,
    DecisionRefusedError,
    GitActionRefusedError,
    ReviewRefusedError,
    SpecBlockedError,
)
from cheloassistant_engine.git_client import GitClient
from cheloassistant_engine.job import Job
from cheloassistant_engine.job_store import BUILD_FILE, SPEC_FILE, JobStore, review_file_name
from cheloassistant_engine.stage import Stage

NO_VALUE = "none"
BUILD_READY_STATUS = "STATUS: READY"
SPEC_BLOCKED_PREFIX = "BLOCKED:"
REVIEW_PASS = "VERDICT: PASS"
REVIEW_CHANGES = "VERDICT: CHANGES"
MAX_ROUNDS = 3
DECISION_FILE = "decision.md"
DECISION_APPROVE = "DECISION: APPROVE"
DECISION_ESCALATE = "DECISION: ESCALATE"
COMMIT_MESSAGE_FILE = "commit-message.md"
PROTECTED_BRANCHES = frozenset({"main", "master"})
REMOTE_NAME = "origin"


class TicketWorkflow:
    def __init__(self, store: JobStore, git: GitClient, worktrees_root: Path) -> None:
        self._store = store
        self._git = git
        self._worktrees_root = worktrees_root
        self._commit_policy = CommitPolicy()

    def start(self, project: Path, ticket_text: str) -> Job:
        # Stacked branches are normal here, so the base is whatever the project is on now.
        base_branch = self._git.current_branch(project)
        return self._store.create(project, ticket_text, base_branch)

    def job_folder(self, job_id: str) -> Path:
        return self._store.folder(job_id)

    def record_context(self, job_id: str) -> Job:
        return self._store.save_context(job_id)

    def record_spec(self, job_id: str) -> Job:
        status = self._store.read_status(job_id, SPEC_FILE)
        if status.startswith(SPEC_BLOCKED_PREFIX):
            raise SpecBlockedError(status)
        return self._store.save_spec(job_id)

    def record_build(self, job_id: str) -> Job:
        job = self._store.load(job_id)
        job.stage.require_move_to(Stage.REVIEW)
        status = self._store.read_status(job.id, BUILD_FILE)
        if status != BUILD_READY_STATUS:
            raise BuildRefusedError(f"the builder did not report a finished build: {status}")
        worktree = job.require_worktree()
        # The user decides when anything is committed, so a builder that committed broke the rule.
        if self._git.commits_since(worktree, job.base_branch) > 0:
            raise BuildRefusedError("the builder made commits; commits are only made when asked")
        if not self._git.has_changes(worktree):
            raise BuildRefusedError("the builder left no changes in the worktree")
        return self._store.advance(job.id, Stage.REVIEW)

    def record_review(self, job_id: str) -> Job:
        job = self._store.load(job_id)
        # Only the review stage can move on to approval.
        job.stage.require_move_to(Stage.APPROVE)
        status = self._store.read_status(job.id, review_file_name(job.round))
        if status == REVIEW_PASS:
            return self._store.advance(job.id, Stage.APPROVE)
        if status != REVIEW_CHANGES:
            raise ReviewRefusedError(f"the reviewer did not give a verdict: {status}")
        if job.round >= MAX_ROUNDS:
            return self._store.advance(job.id, Stage.NEEDS_HUMAN)
        return self._store.next_round(job.id)

    def record_decision(self, job_id: str) -> Job:
        job = self._store.load(job_id)
        # Only the approval stage can move on to ready.
        job.stage.require_move_to(Stage.READY)
        status = self._store.read_status(job.id, DECISION_FILE)
        if status == DECISION_APPROVE:
            return self._store.advance(job.id, Stage.READY)
        if status == DECISION_ESCALATE:
            return self._store.advance(job.id, Stage.NEEDS_HUMAN)
        raise DecisionRefusedError(f"the approver did not give a decision: {status}")

    def changed_paths(self, job_id: str) -> list[str]:
        job = self._store.load(job_id)
        return self._git.changed_paths(job.require_worktree())

    def commit(self, job_id: str, paths: Sequence[str]) -> Job:
        job = self._store.load(job_id)
        job.stage.require_move_to(Stage.COMMITTED)
        message = self._commit_policy.check_message(
            self._store.read_text(job.id, COMMIT_MESSAGE_FILE)
        )
        worktree = job.require_worktree()
        selected = self._commit_policy.check_paths(paths, set(self._git.changed_paths(worktree)))
        self._git.commit_paths(worktree, selected, message)
        return self._store.advance(job.id, Stage.COMMITTED)

    def push(self, job_id: str) -> Job:
        job = self._store.load(job_id)
        job.stage.require_move_to(Stage.PUSHED)
        worktree = job.require_worktree()
        branch = self._git.current_branch(worktree)
        if branch != job.branch:
            raise GitActionRefusedError(
                f"the worktree is on {branch!r}, not on the job's branch {job.branch!r}"
            )
        if branch in PROTECTED_BRANCHES:
            raise GitActionRefusedError(f"never publishing the protected branch {branch!r}")
        if not self._git.has_remote(worktree, REMOTE_NAME):
            raise GitActionRefusedError(f"the project has no {REMOTE_NAME!r} remote")
        # A stacked branch needs its parent published first, and that is the user's call.
        if not self._git.remote_has_branch(worktree, REMOTE_NAME, job.base_branch):
            raise GitActionRefusedError(
                f"the base branch {job.base_branch!r} is not on {REMOTE_NAME!r}; publish it first"
            )
        self._git.push_branch(worktree, REMOTE_NAME, branch)
        return self._store.advance(job.id, Stage.PUSHED)

    def header(self, job_id: str) -> str:
        job = self._store.load(job_id)
        return (
            f"Job: {job.id}. Job folder: {self._store.folder(job.id)}/. Project: {job.project}. "
            f"Worktree: {job.worktree or NO_VALUE}. Branch: {job.branch or NO_VALUE}. "
            f"Base: {job.base_branch}. Round: {job.round}."
        )

    def prepare_worktree(self, job_id: str, branch: str) -> Job:
        job = self._store.load(job_id)
        # Checked before touching git so a refused move leaves no worktree behind.
        job.stage.require_move_to(Stage.SPEC)
        destination = self._worktrees_root / job.id
        self._git.add_worktree(Path(job.project), job.base_branch, branch, destination)
        return self._store.attach_worktree(job.id, branch, destination)
