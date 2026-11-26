from cheloassistant_engine.errors.cheloassistant_error import CheloAssistantError


class EmptyTextError(CheloAssistantError):
    def __init__(self, field: str) -> None:
        super().__init__(f"the {field} must not be empty")
