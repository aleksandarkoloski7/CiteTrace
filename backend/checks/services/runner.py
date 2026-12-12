"""PipelineRunner: runs one check through extract -> link -> validate -> check.

It talks only to the ``Pipeline`` protocol, stores every result in the DB, reports
progress and "latest lookups" as it goes, and always deletes the uploaded PDF.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from django.utils import timezone

from checks.models import Check, CheckEvent
from checks.models import Citation as CitationRow
from checks.models import Reference as ReferenceRow
from checks.pipeline.base import Pipeline
from checks.pipeline.errors import PipelineError
from checks.pipeline.registry import get_pipeline
from checks.services import verdicts
from checks.services.uploads import delete_upload
from pipeline import contract

logger = logging.getLogger(__name__)

GENERIC_ERROR = "Something went wrong while checking this PDF. Please try again later."
MISSING_FILE_ERROR = "The uploaded file is no longer available. Please upload it again."
EVENT_MAX_LENGTH = 500

# (step, weight in percent). The weights add up to 100.
STEPS: tuple[tuple[str, int], ...] = (
    ("extract", 20),
    ("link", 20),
    ("validate", 40),
    ("check", 20),
)


def step_percentage(step: str, fraction: float = 0.0) -> int:
    """Overall percentage when ``step`` is ``fraction`` (0..1) done."""
    done = 0
    for name, weight in STEPS:
        if name == step:
            return min(100, round(done + weight * max(0.0, min(1.0, fraction))))
        done += weight
    raise ValueError(f"unknown step {step!r}")


@dataclass
class _LinkedReference:
    row: ReferenceRow
    ref: contract.Reference
    citations: list[tuple[CitationRow, contract.Citation]]


class _CheckLogger(logging.LoggerAdapter):
    def process(self, msg: Any, kwargs: Any) -> tuple[Any, Any]:
        kwargs["extra"] = {**self.extra, **kwargs.get("extra", {})}
        return msg, kwargs


class PipelineRunner:
    def __init__(self, check: Check, pipeline: Pipeline) -> None:
        self.check = check
        self.pipeline = pipeline
        self.log = _CheckLogger(logger, {"check_id": str(check.pk)})

    def run(self) -> None:
        self.log.info("Check started")
        try:
            self._mark_running()
            paper = self._extract()
            linked = self._link(paper)
            validations = self._validate(linked)
            self._check(linked, validations)
            self._finish()
        except PipelineError as exc:
            self.log.warning("Check failed: %s", exc.user_message, exc_info=True)
            self._fail(exc.user_message)
        except Exception:
            self.log.exception("Check crashed")
            self._fail(GENERIC_ERROR)
        finally:
            delete_upload(self.check)

    # --- steps --------------------------------------------------------------

    def _extract(self) -> contract.Paper:
        self._progress("extract", 0.0)
        if not self.check.file or not self.check.file.storage.exists(self.check.file.name):
            raise PipelineError(MISSING_FILE_ERROR)
        paper = self.pipeline.extract(self.check.file.path)

        self.check.title = paper.title
        self.check.authors = list(paper.authors)
        self.check.venue = paper.venue
        self.check.year = paper.year
        self.check.abstract = paper.abstract
        self.check.save(update_fields=["title", "authors", "venue", "year", "abstract"])

        self.check.references.all().delete()  # makes a re-run start clean
        ReferenceRow.objects.bulk_create(
            ReferenceRow(
                check_run=self.check,
                ref_id=ref.id,
                position=position,
                raw=ref.raw,
                title=ref.title,
                authors=list(ref.authors),
                venue=ref.venue,
                year=ref.year,
                doi=ref.doi,
            )
            for position, ref in enumerate(paper.references)
        )
        self._event(f"Extracted {len(paper.references)} references from the PDF")
        return paper

    def _link(self, paper: contract.Paper) -> list[_LinkedReference]:
        self._progress("link", 0.0)
        citations = self.pipeline.link(paper)

        rows = {row.ref_id: row for row in self.check.references.all()}
        linked = {
            ref.id: _LinkedReference(row=rows[ref.id], ref=ref, citations=[])
            for ref in paper.references
        }
        positions: dict[str, int] = defaultdict(int)
        to_create: list[tuple[CitationRow, contract.Citation]] = []
        for citation in citations:
            target = linked.get(citation.reference_id)
            if target is None:
                self.log.warning(
                    "Citation points to an unknown reference",
                    extra={"reference_id": citation.reference_id, "marker": citation.marker},
                )
                continue
            row = CitationRow(
                reference=target.row,
                position=positions[citation.reference_id],
                marker=citation.marker,
                sentence=citation.sentence,
                section=citation.section,
                page=citation.page,
            )
            positions[citation.reference_id] += 1
            target.citations.append((row, citation))
            to_create.append((row, citation))
        CitationRow.objects.bulk_create(row for row, _ in to_create)

        self._event(f"Linked {len(to_create)} citations to references")
        return list(linked.values())

    def _validate(self, linked: list[_LinkedReference]) -> dict[str, contract.ValidationResult]:
        results: dict[str, contract.ValidationResult] = {}
        self._progress("validate", 0.0)
        for index, item in enumerate(linked, start=1):
            result = self.pipeline.validate(item.ref)
            results[item.ref.id] = result

            item.row.exists = result.exists
            item.row.matched_record = result.matched_record
            item.row.source_database = result.source_database
            item.row.match_score = result.match_score
            item.row.save(
                update_fields=["exists", "matched_record", "source_database", "match_score"]
            )
            self._event(self._lookup_message(item.ref, result))
            self._progress("validate", index / len(linked))
        return results

    def _check(
        self, linked: list[_LinkedReference], validations: dict[str, contract.ValidationResult]
    ) -> None:
        self._progress("check", 0.0)
        for index, item in enumerate(linked, start=1):
            validation = validations[item.ref.id]
            evidence = verdicts.evidence_for(validation)
            outcomes = []
            for row, citation in item.citations:
                result = None
                if evidence is not None:
                    result = self.pipeline.check(citation, evidence)
                outcome = verdicts.CitationOutcome(
                    marker=citation.marker,
                    section=citation.section,
                    page=citation.page,
                    result=result,
                )
                outcomes.append(outcome)
                if validation.exists:
                    shown = verdicts.citation_verdict(outcome, validation)
                    row.verdict = shown.verdict.value
                    row.reason = shown.reason
                row.closest_passage = result.closest_passage if result else None
                row.save(update_fields=["verdict", "reason", "closest_passage"])

            final = verdicts.reference_verdict(validation, outcomes)
            item.row.verdict = final.verdict.value
            item.row.reason = final.reason
            item.row.save(update_fields=["verdict", "reason"])
            if validation.exists:
                self._event(f"Checked {self._label(item.ref)}: {final.verdict.value}")
            self._progress("check", index / len(linked))

    # --- state --------------------------------------------------------------

    def _mark_running(self) -> None:
        now = timezone.now()
        self.check.status = Check.Status.RUNNING
        self.check.started_at = self.check.started_at or now
        self.check.error = ""
        self.check.save(update_fields=["status", "started_at", "error"])

    def _finish(self) -> None:
        self.check.status = Check.Status.DONE
        self.check.percentage = 100
        self.check.finished_at = timezone.now()
        self.check.save(update_fields=["status", "percentage", "finished_at"])
        self.log.info("Check done")

    def _fail(self, message: str) -> None:
        self.check.status = Check.Status.FAILED
        self.check.error = message[:500]
        self.check.finished_at = timezone.now()
        self.check.save(update_fields=["status", "error", "finished_at"])

    def _progress(self, step: str, fraction: float) -> None:
        percentage = step_percentage(step, fraction)
        # Progress never goes backwards, even when a step starts at its own 0%.
        percentage = max(percentage, self.check.percentage)
        if step == self.check.current_step and percentage == self.check.percentage:
            return
        self.check.current_step = step
        self.check.percentage = percentage
        self.check.save(update_fields=["current_step", "percentage"])
        self.log.info("Progress", extra={"step": step, "percentage": percentage})

    def _event(self, message: str) -> None:
        CheckEvent.objects.create(check_run=self.check, message=message[:EVENT_MAX_LENGTH])

    # --- messages -----------------------------------------------------------

    @staticmethod
    def _label(ref: contract.Reference) -> str:
        return ref.title or ref.raw[:80] or ref.id

    def _lookup_message(self, ref: contract.Reference, result: contract.ValidationResult) -> str:
        if result.exists:
            return f"{verdicts.database_label(result.source_database)}: {self._label(ref)} (found)"
        return f"Lookup: {self._label(ref)} (not found)"


def run_check(check: Check, pipeline: Pipeline | None = None) -> None:
    """Run one check to the end. Never raises: failures end up in ``check.status``."""
    try:
        pipeline = pipeline or get_pipeline()
    except Exception:
        logger.exception("Could not build the pipeline", extra={"check_id": str(check.pk)})
        Check.objects.filter(pk=check.pk).update(
            status=Check.Status.FAILED, error=GENERIC_ERROR, finished_at=timezone.now()
        )
        delete_upload(check)
        return
    PipelineRunner(check, pipeline).run()
