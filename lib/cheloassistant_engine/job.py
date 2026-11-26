from dataclasses import dataclass
from pathlib import Path

from cheloassistant_engine.errors import MissingWorktreeError
from cheloassistant_engine.stage import Stage


@dataclass(frozen=True)
class Job:
    id: str
    project: str
    stage: Stage
    base_branch: str
    branch: str | None
    worktree: str | None
    round: int

    def require_worktree(self) -> Path:
        if self.worktree is None:
            raise MissingWorktreeError(self.id)
        return Path(self.worktree)
