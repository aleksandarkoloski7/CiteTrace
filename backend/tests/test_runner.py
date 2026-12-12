from __future__ import annotations

import pytest

from checks.models import Check
from checks.pipeline.stub import StubPipeline
from checks.services import runner
from checks.services.runner import STEPS, PipelineRunner, step_percentage

from .factories import make_check

pytestmark = pytest.mark.django_db


def test_step_weights_add_up_to_100():
    assert sum(weight for _, weight in STEPS) == 100
    assert [name for name, _ in STEPS] == ["extract", "link", "validate", "check"]


@pytest.mark.parametrize(
    ("step", "fraction", "expected"),
    [
        ("extract", 0, 0),
        ("extract", 1, 20),
        ("link", 0, 20),
        ("validate", 0, 40),
        ("validate", 0.5, 60),
        ("validate", 1, 80),
        ("check", 1 / 3, 87),
        ("check", 1, 100),
        ("check", 5, 100),
    ],
)
def test_step_percentage(step, fraction, expected):
    assert step_percentage(step, fraction) == expected


def test_progress_only_goes_up_and_reaches_100(settings, monkeypatch):
    check = make_check(status=Check.Status.RUNNING)
    seen: list[tuple[str, int]] = []
    original = PipelineRunner._progress

    def spy(self, step, fraction):
        original(self, step, fraction)
        seen.append((self.check.current_step, self.check.percentage))

    monkeypatch.setattr(PipelineRunner, "_progress", spy)

    PipelineRunner(check, StubPipeline(settings.SAMPLE_REPORT_PATH)).run()

    percentages = [p for _, p in seen]
    assert percentages == sorted(percentages)
    # Per-reference updates inside validate (3 references) and check.
    assert [p for s, p in seen if s == "validate"] == [40, 53, 67, 80]
    assert [p for s, p in seen if s == "check"] == [80, 87, 93, 100]
    check.refresh_from_db()
    assert (check.status, check.percentage) == (Check.Status.DONE, 100)


def test_rerun_replaces_previous_results(settings):
    check = make_check(status=Check.Status.RUNNING)
    PipelineRunner(check, StubPipeline(settings.SAMPLE_REPORT_PATH)).run()

    check.refresh_from_db()
    from django.core.files.base import ContentFile

    from .factories import TINY_PDF

    check.file.save("again.pdf", ContentFile(TINY_PDF))
    PipelineRunner(check, StubPipeline(settings.SAMPLE_REPORT_PATH)).run()

    assert check.references.count() == 3


def test_missing_file_fails_with_clear_message():
    check = make_check(status=Check.Status.RUNNING, with_file=False)

    runner.run_check(check)

    check.refresh_from_db()
    assert check.status == Check.Status.FAILED
    assert check.error == runner.MISSING_FILE_ERROR


def test_reference_without_abstract_is_yellow(settings):
    class NoAbstract(StubPipeline):
        def validate(self, reference):
            result = super().validate(reference)
            if result.matched_record:
                result.matched_record = {**result.matched_record, "abstract": None}
            return result

    check = make_check(status=Check.Status.RUNNING)
    PipelineRunner(check, NoAbstract(settings.SAMPLE_REPORT_PATH)).run()

    verdicts = dict(check.references.values_list("ref_id", "verdict"))
    assert verdicts == {"ref-1": "yellow", "ref-2": "yellow", "ref-3": "red"}
    ref1 = check.references.get(ref_id="ref-1")
    assert "could not be checked" in ref1.reason
    assert ref1.citations.get().verdict == "yellow"
