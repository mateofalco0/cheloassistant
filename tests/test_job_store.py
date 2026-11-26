from pathlib import Path

import pytest
from cheloassistant_engine.errors import (
    EmptyTextError,
    IllegalTransitionError,
    JobNotFoundError,
)
from cheloassistant_engine.job import Job
from cheloassistant_engine.job_store import JobStore
from cheloassistant_engine.stage import Stage
from job_helpers import write_build, write_context, write_spec

PROJECT = Path("/projects/shop")


def job_at_spec(store: JobStore, home: Path) -> Job:
    job = store.create(PROJECT, "Fix login", "main")
    write_context(home, job.id)
    store.save_context(job.id)
    return store.attach_worktree(job.id, "feat/x", Path("/wt/001"))


def test_first_job_id_is_numbered_and_slugged_from_the_ticket(home: Path) -> None:
    job = JobStore(home).create(PROJECT, "Add dark mode toggle!\n\nMore details", "main")

    assert job.id == "001-add-dark-mode-toggle"


def test_job_numbers_increase(home: Path) -> None:
    store = JobStore(home)
    store.create(PROJECT, "first", "main")

    assert store.create(PROJECT, "second", "main").id == "002-second"


def test_job_number_follows_the_highest_existing_one_and_ignores_other_folders(
    home: Path,
) -> None:
    (home / "jobs" / "005-old").mkdir(parents=True)
    (home / "jobs" / "notes").mkdir()

    assert JobStore(home).create(PROJECT, "next", "main").id == "006-next"


def test_slug_skips_leading_blank_lines(home: Path) -> None:
    assert JobStore(home).create(PROJECT, "\n\n  Fix login  \n", "main").id == "001-fix-login"


def test_slug_is_truncated_without_a_trailing_hyphen(home: Path) -> None:
    job = JobStore(home).create(PROJECT, "word " * 20, "main")

    assert job.id == "001-" + "-".join(["word"] * 8)


def test_slug_falls_back_when_the_first_line_has_no_letters_or_digits(home: Path) -> None:
    assert JobStore(home).create(PROJECT, "!!! ???", "main").id == "001-ticket"


def test_new_job_starts_at_the_context_stage_with_no_branch(home: Path) -> None:
    job = JobStore(home).create(PROJECT, "Fix login", "develop")

    assert job.stage is Stage.CONTEXT
    assert job.project == str(PROJECT)
    assert job.base_branch == "develop"
    assert job.branch is None
    assert job.worktree is None
    assert job.round == 1


def test_ticket_is_stored_verbatim(home: Path) -> None:
    text = "Fix login\n\n  keep   spacing\n"

    job = JobStore(home).create(PROJECT, text, "main")

    assert (home / "jobs" / job.id / "ticket.md").read_text() == text


def test_the_job_folder_is_where_its_files_live(home: Path) -> None:
    store = JobStore(home)
    job = store.create(PROJECT, "Fix login", "main")

    assert store.folder(job.id) == home / "jobs" / job.id
    assert (store.folder(job.id) / "job.json").is_file()


def test_a_new_store_reads_what_an_earlier_one_saved(home: Path) -> None:
    job = JobStore(home).create(PROJECT, "Fix login", "main")

    assert JobStore(home).load(job.id) == job


@pytest.mark.parametrize("text", ["", "   \n\t "])
def test_blank_ticket_is_refused_and_nothing_is_saved(home: Path, text: str) -> None:
    with pytest.raises(EmptyTextError, match="ticket"):
        JobStore(home).create(PROJECT, text, "main")

    assert list(home.rglob("job.json")) == []


@pytest.mark.parametrize("job_id", ["001-missing", "", "../escape", "001-a/../../x"])
def test_loading_an_unknown_or_malformed_id_fails(home: Path, job_id: str) -> None:
    with pytest.raises(JobNotFoundError):
        JobStore(home).load(job_id)


def test_saving_context_accepts_the_file_in_the_job_folder_and_moves_to_worktree(
    home: Path,
) -> None:
    store = JobStore(home)
    job = store.create(PROJECT, "Fix login", "main")
    write_context(home, job.id, "Stack: Python\n")

    updated = store.save_context(job.id)

    assert updated.stage is Stage.WORKTREE
    assert store.load(job.id).stage is Stage.WORKTREE
    assert (home / "jobs" / job.id / "context.md").read_text() == "Stack: Python\n"


def test_context_can_only_be_saved_once(home: Path) -> None:
    store = JobStore(home)
    job = store.create(PROJECT, "Fix login", "main")
    write_context(home, job.id, "first")
    store.save_context(job.id)
    write_context(home, job.id, "second")

    with pytest.raises(IllegalTransitionError):
        store.save_context(job.id)


def test_saving_context_without_a_file_is_refused_and_the_stage_stays(home: Path) -> None:
    store = JobStore(home)
    job = store.create(PROJECT, "Fix login", "main")

    with pytest.raises(EmptyTextError, match="context"):
        store.save_context(job.id)

    assert store.load(job.id).stage is Stage.CONTEXT


def test_saving_a_blank_context_file_is_refused_and_the_stage_stays(home: Path) -> None:
    store = JobStore(home)
    job = store.create(PROJECT, "Fix login", "main")
    write_context(home, job.id, "  \n")

    with pytest.raises(EmptyTextError, match="context"):
        store.save_context(job.id)

    assert store.load(job.id).stage is Stage.CONTEXT


def test_saving_context_for_an_unknown_job_fails(home: Path) -> None:
    with pytest.raises(JobNotFoundError):
        JobStore(home).save_context("001-missing")


def test_attaching_a_worktree_records_it_and_moves_to_spec(home: Path) -> None:
    store = JobStore(home)
    job = store.create(PROJECT, "Fix login", "main")
    write_context(home, job.id)
    store.save_context(job.id)

    updated = store.attach_worktree(job.id, "feat/fix-login", Path("/wt/001"))

    assert updated.stage is Stage.SPEC
    assert updated.branch == "feat/fix-login"
    assert updated.worktree == "/wt/001"
    assert store.load(job.id) == updated


def test_a_worktree_cannot_be_attached_before_the_context_is_saved(home: Path) -> None:
    store = JobStore(home)
    job = store.create(PROJECT, "Fix login", "main")

    with pytest.raises(IllegalTransitionError):
        store.attach_worktree(job.id, "feat/x", Path("/wt/001"))


def test_saving_the_spec_accepts_the_file_in_the_job_folder_and_moves_to_build(
    home: Path,
) -> None:
    store = JobStore(home)
    job = job_at_spec(store, home)
    write_spec(home, job.id)

    updated = store.save_spec(job.id)

    assert updated.stage is Stage.BUILD
    assert store.load(job.id).stage is Stage.BUILD


def test_the_spec_can_only_be_saved_once(home: Path) -> None:
    store = JobStore(home)
    job = job_at_spec(store, home)
    write_spec(home, job.id)
    store.save_spec(job.id)

    with pytest.raises(IllegalTransitionError):
        store.save_spec(job.id)


@pytest.mark.parametrize("text", [None, "  \n"])
def test_a_missing_or_blank_spec_is_refused_and_the_stage_stays(
    home: Path, text: str | None
) -> None:
    store = JobStore(home)
    job = job_at_spec(store, home)
    if text is not None:
        write_spec(home, job.id, text)

    with pytest.raises(EmptyTextError, match="spec"):
        store.save_spec(job.id)

    assert store.load(job.id).stage is Stage.SPEC


def test_the_spec_cannot_be_saved_before_the_worktree_exists(home: Path) -> None:
    store = JobStore(home)
    job = store.create(PROJECT, "Fix login", "main")
    write_spec(home, job.id)

    with pytest.raises(IllegalTransitionError):
        store.save_spec(job.id)


def test_saving_the_spec_for_an_unknown_job_fails(home: Path) -> None:
    with pytest.raises(JobNotFoundError):
        JobStore(home).save_spec("001-missing")


def test_advancing_moves_the_job_and_saves_it(home: Path) -> None:
    store = JobStore(home)
    job = job_at_spec(store, home)

    updated = store.advance(job.id, Stage.BUILD)

    assert updated.stage is Stage.BUILD
    assert store.load(job.id).stage is Stage.BUILD


def test_advancing_to_an_illegal_stage_is_refused(home: Path) -> None:
    store = JobStore(home)
    job = job_at_spec(store, home)

    with pytest.raises(IllegalTransitionError):
        store.advance(job.id, Stage.REVIEW)

    assert store.load(job.id).stage is Stage.SPEC


def test_the_status_line_is_the_first_line_of_the_file(home: Path) -> None:
    store = JobStore(home)
    job = job_at_spec(store, home)
    write_build(home, job.id, "STATUS: READY  \nmore text\n")

    assert store.read_status(job.id, "build.md") == "STATUS: READY"


@pytest.mark.parametrize("text", [None, "\n  \n"])
def test_a_missing_or_blank_file_has_no_status_line(home: Path, text: str | None) -> None:
    store = JobStore(home)
    job = job_at_spec(store, home)
    if text is not None:
        write_build(home, job.id, text)

    with pytest.raises(EmptyTextError, match=r"build\.md"):
        store.read_status(job.id, "build.md")


def test_the_status_of_an_unknown_job_fails(home: Path) -> None:
    with pytest.raises(JobNotFoundError):
        JobStore(home).read_status("001-missing", "build.md")


def job_at_review(store: JobStore, home: Path) -> Job:
    job = job_at_spec(store, home)
    store.advance(job.id, Stage.BUILD)
    return store.advance(job.id, Stage.REVIEW)


def test_the_next_round_returns_to_build_and_counts_the_round(home: Path) -> None:
    store = JobStore(home)
    job = job_at_review(store, home)

    updated = store.next_round(job.id)

    assert (updated.stage, updated.round) == (Stage.BUILD, 2)
    assert store.load(job.id) == updated


def test_the_next_round_archives_the_finished_build_report(home: Path) -> None:
    store = JobStore(home)
    job = job_at_review(store, home)
    write_build(home, job.id, "STATUS: READY\nfirst round\n")

    store.next_round(job.id)

    assert not (home / "jobs" / job.id / "build.md").exists()
    assert (home / "jobs" / job.id / "build-1.md").read_text() == "STATUS: READY\nfirst round\n"


def test_the_next_round_is_refused_outside_review_and_touches_nothing(home: Path) -> None:
    store = JobStore(home)
    job = job_at_spec(store, home)
    write_build(home, job.id)

    with pytest.raises(IllegalTransitionError):
        store.next_round(job.id)

    assert (home / "jobs" / job.id / "build.md").exists()
    assert store.load(job.id).round == 1


def test_read_text_returns_the_whole_file(home: Path) -> None:
    store = JobStore(home)
    job = job_at_spec(store, home)
    (home / "jobs" / job.id / "commit-message.md").write_text("feat: x\n\nWhy.\n")

    assert store.read_text(job.id, "commit-message.md") == "feat: x\n\nWhy.\n"


@pytest.mark.parametrize("text", [None, " \n"])
def test_read_text_refuses_a_missing_or_blank_file(home: Path, text: str | None) -> None:
    store = JobStore(home)
    job = job_at_spec(store, home)
    if text is not None:
        (home / "jobs" / job.id / "commit-message.md").write_text(text)

    with pytest.raises(EmptyTextError, match=r"commit-message\.md"):
        store.read_text(job.id, "commit-message.md")
