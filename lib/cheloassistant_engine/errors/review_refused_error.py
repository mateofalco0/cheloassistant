from cheloassistant_engine.errors.cheloassistant_error import CheloAssistantError


class ReviewRefusedError(CheloAssistantError):
    """The reviewer's report does not carry a verdict the flow can act on."""
