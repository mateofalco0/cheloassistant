from cheloassistant_engine.errors.cheloassistant_error import CheloAssistantError


class IllegalTransitionError(CheloAssistantError):
    def __init__(self, source: str, target: str) -> None:
        super().__init__(f"cannot move from {source} to {target}")
