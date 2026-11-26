import argparse
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TextIO

from cheloassistant_engine.errors import CheloAssistantError
from cheloassistant_engine.git_client import GitClient
from cheloassistant_engine.job_store import JobStore
from cheloassistant_engine.ticket_workflow import TicketWorkflow

HOME_ENV_VAR = "CHELOASSISTANT_HOME"
DEFAULT_HOME_FOLDER = ".cheloassistant"
WORKTREES_FOLDER = "worktrees"
FAILURE_EXIT_CODE = 1


def resolve_home(environ: Mapping[str, str]) -> Path:
    configured = environ.get(HOME_ENV_VAR)
    return Path(configured) if configured else Path.home() / DEFAULT_HOME_FOLDER


def main(
    argv: Sequence[str],
    environ: Mapping[str, str],
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    args = _build_parser().parse_args(argv)
    home = resolve_home(environ)
    workflow = TicketWorkflow(JobStore(home), GitClient(), home / WORKTREES_FOLDER)
    try:
        _COMMANDS[args.command](args, workflow, stdin, stdout)
    except CheloAssistantError as error:
        stderr.write(f"error: {error}\n")
        return FAILURE_EXIT_CODE
    return 0


def _create(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    job = workflow.start(args.project, stdin.read())
    stdout.write(f"{job.id}\n{workflow.job_folder(job.id)}\n")


def _save_context(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    workflow.record_context(args.job_id)


def _save_spec(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    workflow.record_spec(args.job_id)


def _save_build(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    workflow.record_build(args.job_id)


def _save_review(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    job = workflow.record_review(args.job_id)
    stdout.write(f"{job.stage.value}\n")


def _save_decision(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    job = workflow.record_decision(args.job_id)
    stdout.write(f"{job.stage.value}\n")


def _changes(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    for path in workflow.changed_paths(args.job_id):
        stdout.write(f"{path}\n")


def _commit(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    job = workflow.commit(args.job_id, args.paths)
    stdout.write(f"{job.stage.value}\n")


def _push(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    job = workflow.push(args.job_id)
    stdout.write(f"{job.stage.value}\n")


def _header(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    stdout.write(f"{workflow.header(args.job_id)}\n")


def _worktree(
    args: argparse.Namespace, workflow: TicketWorkflow, stdin: TextIO, stdout: TextIO
) -> None:
    job = workflow.prepare_worktree(args.job_id, args.branch)
    stdout.write(f"{job.worktree}\n")


_COMMANDS: dict[str, Callable[[argparse.Namespace, TicketWorkflow, TextIO, TextIO], None]] = {
    "create": _create,
    "save-context": _save_context,
    "worktree": _worktree,
    "save-spec": _save_spec,
    "save-build": _save_build,
    "save-review": _save_review,
    "save-decision": _save_decision,
    "changes": _changes,
    "commit": _commit,
    "push": _push,
    "header": _header,
}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cheloassistant-job")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create", help="create a job from the ticket text on stdin")
    create.add_argument("--project", type=Path, required=True)

    save_context = commands.add_parser(
        "save-context", help="accept the context.md the caller wrote in the job folder"
    )
    save_context.add_argument("job_id")

    worktree = commands.add_parser("worktree", help="create the job's worktree and branch")
    worktree.add_argument("job_id")
    worktree.add_argument("--branch", required=True)

    save_spec = commands.add_parser(
        "save-spec", help="accept the spec.md the caller wrote in the job folder"
    )
    save_spec.add_argument("job_id")

    save_build = commands.add_parser(
        "save-build", help="accept the builder's work after checking its report and worktree"
    )
    save_build.add_argument("job_id")

    save_review = commands.add_parser(
        "save-review", help="act on the reviewer's verdict and print the stage the job moves to"
    )
    save_review.add_argument("job_id")

    save_decision = commands.add_parser(
        "save-decision", help="act on the approver's decision and print the stage it moves to"
    )
    save_decision.add_argument("job_id")

    changes = commands.add_parser("changes", help="list the files changed in the job's worktree")
    changes.add_argument("job_id")

    commit = commands.add_parser(
        "commit", help="commit the named files with the commit-message.md in the job folder"
    )
    commit.add_argument("job_id")
    commit.add_argument("--path", action="append", required=True, dest="paths")

    push = commands.add_parser("push", help="publish the job's branch to origin, never forced")
    push.add_argument("job_id")

    header = commands.add_parser("header", help="print the one-line description agents start with")
    header.add_argument("job_id")

    return parser
