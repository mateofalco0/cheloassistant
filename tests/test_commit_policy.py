import pytest
from cheloassistant_engine.commit_policy import CommitPolicy
from cheloassistant_engine.errors import GitActionRefusedError

VALID = "feat: add savings goal\n\nTracks the monthly target so the overview can show progress.\n"


def test_a_valid_message_is_accepted_and_ends_with_one_newline() -> None:
    assert CommitPolicy().check_message(VALID.strip()) == VALID


@pytest.mark.parametrize(
    "message",
    [
        "",
        "add savings goal\n\nWhy.",
        "feature: add savings goal\n\nWhy.",
        "feat:no space\n\nWhy.",
        "feat: " + "x" * 70 + "\n\nWhy.",
        "feat: no body",
        "feat: no blank line\nWhy.",
        "feat: blank body\n\n   \n",
    ],
)
def test_a_message_that_breaks_the_format_is_refused(message: str) -> None:
    with pytest.raises(GitActionRefusedError):
        CommitPolicy().check_message(message)


@pytest.mark.parametrize(
    "attribution",
    [
        "Co-Authored-By: Someone <someone@example.com>",
        "Generated with a tool",
        "Claude-Session: abc",
        "see anthropic.com",
        "\U0001f916",
    ],
)
def test_attribution_is_refused(attribution: str) -> None:
    with pytest.raises(GitActionRefusedError, match="attribution"):
        CommitPolicy().check_message(f"{VALID}\n{attribution}\n")


def test_requested_paths_must_be_changed_files() -> None:
    assert CommitPolicy().check_paths(["a.txt"], {"a.txt", "b.txt"}) == ["a.txt"]


def test_a_repeated_path_is_listed_once() -> None:
    assert CommitPolicy().check_paths(["a.txt", "a.txt"], {"a.txt"}) == ["a.txt"]


@pytest.mark.parametrize("requested", [[], ["."], ["-A"], ["missing.txt"]])
def test_no_path_or_an_unchanged_one_is_refused(requested: list[str]) -> None:
    with pytest.raises(GitActionRefusedError):
        CommitPolicy().check_paths(requested, {"a.txt"})
