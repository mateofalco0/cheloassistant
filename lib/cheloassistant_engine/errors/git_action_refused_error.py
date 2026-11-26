from cheloassistant_engine.errors.cheloassistant_error import CheloAssistantError


class GitActionRefusedError(CheloAssistantError):
    """A commit or a push was refused because it would break one of the user's git rules."""
