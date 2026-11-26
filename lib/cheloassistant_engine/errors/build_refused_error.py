from cheloassistant_engine.errors.cheloassistant_error import CheloAssistantError


class BuildRefusedError(CheloAssistantError):
    """The builder's work cannot move on: its report or its worktree breaks a rule."""
