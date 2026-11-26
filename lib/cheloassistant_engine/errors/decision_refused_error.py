from cheloassistant_engine.errors.cheloassistant_error import CheloAssistantError


class DecisionRefusedError(CheloAssistantError):
    """The approver's report does not carry a decision the flow can act on."""
