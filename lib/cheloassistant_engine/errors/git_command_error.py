from cheloassistant_engine.errors.cheloassistant_error import CheloAssistantError


class GitCommandError(CheloAssistantError):
    """A git call failed; the message is what git said, or why the call was never made."""
