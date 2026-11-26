from cheloassistant_engine.errors.cheloassistant_error import CheloAssistantError


class MissingWorktreeError(CheloAssistantError):
    def __init__(self, job_id: str) -> None:
        super().__init__(f"job {job_id!r} has no worktree yet")
