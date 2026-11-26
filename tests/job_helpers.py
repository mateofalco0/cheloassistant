from pathlib import Path


def write_context(home: Path, job_id: str, text: str = "context\n") -> None:
    (home / "jobs" / job_id / "context.md").write_text(text)


def write_spec(home: Path, job_id: str, text: str = "spec\n") -> None:
    (home / "jobs" / job_id / "spec.md").write_text(text)


def write_build(home: Path, job_id: str, text: str = "STATUS: READY\nBuilt it.\n") -> None:
    (home / "jobs" / job_id / "build.md").write_text(text)


def write_review(home: Path, job_id: str, round_number: int, text: str) -> None:
    (home / "jobs" / job_id / f"review-{round_number}.md").write_text(text)


def write_decision(home: Path, job_id: str, text: str) -> None:
    (home / "jobs" / job_id / "decision.md").write_text(text)


def write_commit_message(home: Path, job_id: str, text: str) -> None:
    (home / "jobs" / job_id / "commit-message.md").write_text(text)
