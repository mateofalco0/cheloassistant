import re
from collections.abc import Collection, Sequence

from cheloassistant_engine.errors import GitActionRefusedError

COMMIT_TYPES = ("feat", "fix", "refactor", "chore", "docs")
MAX_SUBJECT_LENGTH = 72
SUBJECT_PATTERN = re.compile(rf"^({'|'.join(COMMIT_TYPES)}): \S")
# Same list as the user's git guard hook, which cannot see the commits this engine makes itself.
ATTRIBUTION_PATTERN = re.compile(
    r"co-authored-by|generated with|claude-session|anthropic\.com|\U0001f916", re.IGNORECASE
)


class CommitPolicy:
    def check_message(self, message: str) -> str:
        lines = message.strip().splitlines()
        subject = lines[0] if lines else ""
        if not SUBJECT_PATTERN.match(subject):
            raise GitActionRefusedError(
                f"the subject must look like 'type: summary' with type one of {COMMIT_TYPES}"
            )
        if len(subject) > MAX_SUBJECT_LENGTH:
            raise GitActionRefusedError(
                f"the subject must be at most {MAX_SUBJECT_LENGTH} characters"
            )
        body_follows_blank_line = len(lines) > 2 and not lines[1].strip()
        if not body_follows_blank_line or not any(line.strip() for line in lines[2:]):
            raise GitActionRefusedError(
                "the message needs a blank line and a body that explains why"
            )
        if ATTRIBUTION_PATTERN.search(message):
            raise GitActionRefusedError("the message must carry no attribution of any kind")
        return message.strip() + "\n"

    def check_paths(self, requested: Sequence[str], changed: Collection[str]) -> list[str]:
        if not requested:
            raise GitActionRefusedError("name the files to commit, one by one")
        selected: list[str] = []
        for path in requested:
            if path not in changed:
                raise GitActionRefusedError(f"not a changed file: {path}")
            if path not in selected:
                selected.append(path)
        return selected
