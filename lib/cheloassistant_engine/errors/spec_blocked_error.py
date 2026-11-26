from cheloassistant_engine.errors.cheloassistant_error import CheloAssistantError


class SpecBlockedError(CheloAssistantError):
    def __init__(self, reason: str) -> None:
        super().__init__(f"the spec writer is blocked: {reason}")
