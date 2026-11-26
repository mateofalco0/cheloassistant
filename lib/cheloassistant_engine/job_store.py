import json
import re
from dataclasses import replace
from pathlib import Path

from cheloassistant_engine.errors import EmptyTextError, IllegalTransitionError, JobNotFoundError
from cheloassistant_engine.job import Job
from cheloassistant_engine.stage import Stage

JOBS_FOLDER = "jobs"
JOB_FILE = "job.json"
TICKET_FILE = "ticket.md"
CONTEXT_FILE = "context.md"
SPEC_FILE = "spec.md"
BUILD_FILE = "build.md"
FIRST_ROUND = 1
ID_NUMBER_WIDTH = 3
MAX_SLUG_LENGTH = 40
FALLBACK_SLUG = "ticket"
JOB_ID_PATTERN = re.compile(r"^(\d{3,})-[a-z0-9]+(?:-[a-z0-9]+)*$")
JSON_INDENT = 2


class JobStore:
    def __init__(self, home: Path) -> None:
        self._jobs_dir = home / JOBS_FOLDER

    def create(self, project: Path, ticket_text: str, base_branch: str) -> Job:
        if not ticket_text.strip():
            raise EmptyTextError("ticket")
        job_id = f"{self._next_number():0{ID_NUMBER_WIDTH}d}-{self._slug(ticket_text)}"
        job = Job(
            id=job_id,
            project=str(project),
            stage=Stage.CONTEXT,
            base_branch=base_branch,
            branch=None,
            worktree=None,
            round=FIRST_ROUND,
        )
        (self._jobs_dir / job_id).mkdir(parents=True)
        (self._jobs_dir / job_id / TICKET_FILE).write_text(ticket_text)
        return self._save(job)

    def load(self, job_id: str) -> Job:
        # The pattern also keeps a crafted id from walking out of the jobs folder.
        job_file = self._jobs_dir / job_id / JOB_FILE
        if not JOB_ID_PATTERN.match(job_id) or not job_file.is_file():
            raise JobNotFoundError(job_id)
        stored = json.loads(job_file.read_text())
        return Job(
            id=stored["id"],
            project=stored["project"],
            stage=Stage(stored["stage"]),
            base_branch=stored["base_branch"],
            branch=stored["branch"],
            worktree=stored["worktree"],
            round=stored["round"],
        )

    def folder(self, job_id: str) -> Path:
        return self._jobs_dir / job_id

    def save_context(self, job_id: str) -> Job:
        return self._accept_file(job_id, Stage.WORKTREE, CONTEXT_FILE, "context")

    def save_spec(self, job_id: str) -> Job:
        return self._accept_file(job_id, Stage.BUILD, SPEC_FILE, "spec")

    def attach_worktree(self, job_id: str, branch: str, worktree: Path) -> Job:
        job = self.load(job_id)
        job.stage.require_move_to(Stage.SPEC)
        return self._save(replace(job, stage=Stage.SPEC, branch=branch, worktree=str(worktree)))

    def advance(self, job_id: str, target: Stage) -> Job:
        job = self.load(job_id)
        job.stage.require_move_to(target)
        return self._save(replace(job, stage=target))

    def next_round(self, job_id: str) -> Job:
        job = self.load(job_id)
        if job.stage is not Stage.REVIEW:
            raise IllegalTransitionError(job.stage.value, Stage.BUILD.value)
        # The finished round's report is archived so the next build must write a fresh one.
        build_file = self.folder(job.id) / BUILD_FILE
        if build_file.is_file():
            build_file.rename(self.folder(job.id) / f"build-{job.round}.md")
        return self._save(replace(job, stage=Stage.BUILD, round=job.round + 1))

    def read_text(self, job_id: str, file_name: str) -> str:
        job = self.load(job_id)
        written = self.folder(job.id) / file_name
        if not written.is_file() or not written.read_text().strip():
            raise EmptyTextError(file_name)
        return written.read_text()

    def read_status(self, job_id: str, file_name: str) -> str:
        text = self.read_text(job_id, file_name)
        return next(line.strip() for line in text.splitlines() if line.strip())

    def _accept_file(self, job_id: str, target: Stage, file_name: str, field: str) -> Job:
        job = self.load(job_id)
        job.stage.require_move_to(target)
        # The caller writes this file itself, so its text never travels through a shell command,
        # where other tools (such as git guards) could misread it.
        written = self.folder(job.id) / file_name
        if not written.is_file() or not written.read_text().strip():
            raise EmptyTextError(field)
        return self._save(replace(job, stage=target))

    def _save(self, job: Job) -> Job:
        stored = {
            "id": job.id,
            "project": job.project,
            "stage": job.stage.value,
            "base_branch": job.base_branch,
            "branch": job.branch,
            "worktree": job.worktree,
            "round": job.round,
        }
        (self._jobs_dir / job.id / JOB_FILE).write_text(json.dumps(stored, indent=JSON_INDENT))
        return job

    def _next_number(self) -> int:
        if not self._jobs_dir.is_dir():
            return 1
        numbers = [
            int(match.group(1))
            for folder in self._jobs_dir.iterdir()
            if (match := JOB_ID_PATTERN.match(folder.name))
        ]
        return max(numbers, default=0) + 1

    def _slug(self, ticket_text: str) -> str:
        first_line = next(line for line in ticket_text.splitlines() if line.strip())
        slug = re.sub(r"[^a-z0-9]+", "-", first_line.lower()).strip("-")
        return slug[:MAX_SLUG_LENGTH].strip("-") or FALLBACK_SLUG


def review_file_name(round_number: int) -> str:
    return f"review-{round_number}.md"
