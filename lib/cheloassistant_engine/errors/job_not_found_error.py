from cheloassistant_engine.errors.cheloassistant_error import CheloAssistantError


class JobNotFoundError(CheloAssistantError):
    def __init__(self, job_id: str) -> None:
        super().__init__(f"job not found: {job_id!r}")
