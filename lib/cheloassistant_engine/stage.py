from enum import Enum

from cheloassistant_engine.errors import IllegalTransitionError


class Stage(str, Enum):
    CONTEXT = "context"
    WORKTREE = "worktree"
    SPEC = "spec"
    BUILD = "build"
    REVIEW = "review"
    APPROVE = "approve"
    NEEDS_HUMAN = "needs-human"
    READY = "ready"
    COMMITTED = "committed"
    PUSHED = "pushed"

    def require_move_to(self, target: "Stage") -> None:
        if target not in _NEXT_STAGES[self]:
            raise IllegalTransitionError(self.value, target.value)


# A new stage only needs a new entry here, so the pipeline can grow without touching callers.
_NEXT_STAGES: dict[Stage, frozenset[Stage]] = {
    Stage.CONTEXT: frozenset({Stage.WORKTREE}),
    Stage.WORKTREE: frozenset({Stage.SPEC}),
    Stage.SPEC: frozenset({Stage.BUILD}),
    Stage.BUILD: frozenset({Stage.REVIEW}),
    Stage.REVIEW: frozenset({Stage.BUILD, Stage.APPROVE, Stage.NEEDS_HUMAN}),
    Stage.APPROVE: frozenset({Stage.READY, Stage.NEEDS_HUMAN}),
    Stage.NEEDS_HUMAN: frozenset(),
    Stage.READY: frozenset({Stage.COMMITTED}),
    Stage.COMMITTED: frozenset({Stage.PUSHED}),
    Stage.PUSHED: frozenset(),
}
