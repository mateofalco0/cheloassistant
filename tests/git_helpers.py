import subprocess
from pathlib import Path

TEST_IDENTITY = (
    "-c",
    "user.name=Test",
    "-c",
    "user.email=test@example.com",
    "-c",
    "commit.gpgsign=false",
)


def run_git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *TEST_IDENTITY, *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def commit_file(project: Path, name: str, content: str) -> None:
    (project / name).write_text(content)
    run_git(project, "add", name)
    run_git(project, "commit", "-m", f"add {name}")


def connect_origin(project: Path, origin: Path) -> None:
    run_git(project, "remote", "add", "origin", str(origin))
    run_git(project, "push", "origin", "main")
