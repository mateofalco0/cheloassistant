import pytest
from cheloassistant_engine.errors import IllegalTransitionError
from cheloassistant_engine.stage import Stage


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (Stage.CONTEXT, Stage.WORKTREE),
        (Stage.WORKTREE, Stage.SPEC),
        (Stage.SPEC, Stage.BUILD),
        (Stage.BUILD, Stage.REVIEW),
        (Stage.REVIEW, Stage.BUILD),
        (Stage.REVIEW, Stage.APPROVE),
        (Stage.REVIEW, Stage.NEEDS_HUMAN),
        (Stage.APPROVE, Stage.READY),
        (Stage.APPROVE, Stage.NEEDS_HUMAN),
        (Stage.READY, Stage.COMMITTED),
        (Stage.COMMITTED, Stage.PUSHED),
    ],
)
def test_each_stage_moves_to_the_stages_after_it(source: Stage, target: Stage) -> None:
    source.require_move_to(target)


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (Stage.CONTEXT, Stage.SPEC),
        (Stage.CONTEXT, Stage.REVIEW),
        (Stage.CONTEXT, Stage.CONTEXT),
        (Stage.WORKTREE, Stage.CONTEXT),
        (Stage.WORKTREE, Stage.WORKTREE),
        (Stage.WORKTREE, Stage.BUILD),
        (Stage.SPEC, Stage.CONTEXT),
        (Stage.SPEC, Stage.SPEC),
        (Stage.BUILD, Stage.SPEC),
        (Stage.BUILD, Stage.BUILD),
        (Stage.BUILD, Stage.APPROVE),
        (Stage.REVIEW, Stage.REVIEW),
        (Stage.APPROVE, Stage.REVIEW),
        (Stage.APPROVE, Stage.COMMITTED),
        (Stage.READY, Stage.PUSHED),
        (Stage.COMMITTED, Stage.READY),
        (Stage.PUSHED, Stage.PUSHED),
        (Stage.NEEDS_HUMAN, Stage.BUILD),
    ],
)
def test_illegal_moves_are_refused_and_name_both_stages(source: Stage, target: Stage) -> None:
    with pytest.raises(IllegalTransitionError, match=f"{source.value}.*{target.value}"):
        source.require_move_to(target)
