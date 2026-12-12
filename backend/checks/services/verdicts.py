"""Verdict policy: how validation and citation checks combine into one reference verdict.

Pure functions, no Django. The rules, in order:

1. The reference was not found in any database -> red.
2. Found, and every citation check is green -> green.
3. Found, but a citation is not green, or there was no evidence (no abstract) to check
   it against -> yellow. A citation-level red also becomes yellow: at reference level
   red means "not found", and this record was found.

The reason names the citation that caused a yellow verdict when there is more than one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from pipeline.contract import CheckResult, ValidationResult, Verdict

DATABASE_LABELS = {
    "crossref": "Crossref",
    "openalex": "OpenAlex",
    "semantic_scholar": "Semantic Scholar",
}

NOT_FOUND_REASON = "No matching record in Crossref, OpenAlex or Semantic Scholar."


@dataclass(frozen=True)
class CitationOutcome:
    """One citation of the reference and what the check step said about it.

    ``result`` is None when there was no evidence, so the check could not run.
    """

    marker: str
    section: str
    page: int
    result: CheckResult | None


@dataclass(frozen=True)
class ReferenceVerdict:
    verdict: Verdict
    reason: str


def database_label(source_database: str | None) -> str:
    if not source_database:
        return "a database"
    return DATABASE_LABELS.get(source_database, source_database)


def evidence_for(validation: ValidationResult) -> str | None:
    """The text a citation is checked against: the matched record's abstract."""
    if not validation.exists or not validation.matched_record:
        return None
    abstract = validation.matched_record.get("abstract")
    if not isinstance(abstract, str) or not abstract.strip():
        return None
    return abstract.strip()


def unchecked_reason(validation: ValidationResult) -> str:
    return (
        f"Record found in {database_label(validation.source_database)}, but it has no "
        "abstract to check the claim against (could not be checked)."
    )


def citation_verdict(outcome: CitationOutcome, validation: ValidationResult) -> ReferenceVerdict:
    """The verdict shown for one citation on its own."""
    if outcome.result is None:
        return ReferenceVerdict(Verdict.YELLOW, unchecked_reason(validation))
    verdict = Verdict.GREEN if outcome.result.verdict == Verdict.GREEN else Verdict.YELLOW
    return ReferenceVerdict(verdict, outcome.result.reason)


def reference_verdict(
    validation: ValidationResult, outcomes: Sequence[CitationOutcome]
) -> ReferenceVerdict:
    if not validation.exists:
        return ReferenceVerdict(Verdict.RED, NOT_FOUND_REASON)

    source = database_label(validation.source_database)
    if not outcomes:
        return ReferenceVerdict(
            Verdict.GREEN, f"Record found in {source}; the paper does not cite it in the text."
        )

    verdicts = [citation_verdict(outcome, validation) for outcome in outcomes]
    problems = [
        (outcome, verdict)
        for outcome, verdict in zip(outcomes, verdicts, strict=True)
        if verdict.verdict != Verdict.GREEN
    ]

    if not problems:
        if len(outcomes) == 1:
            return verdicts[0]
        return ReferenceVerdict(
            Verdict.GREEN,
            f"Record found in {source} and all {len(outcomes)} citations are "
            "supported by the source.",
        )

    if len(outcomes) == 1:
        return problems[0][1]

    outcome, verdict = problems[0]
    reason = f"{_where(outcome)}: {verdict.reason}"
    if len(problems) > 1:
        others = len(problems) - 1
        noun = "citation also needs" if others == 1 else "citations also need"
        reason += f" {others} other {noun} review."
    return ReferenceVerdict(Verdict.YELLOW, reason)


def _where(outcome: CitationOutcome) -> str:
    return f"{outcome.marker} ({outcome.section}, p. {outcome.page})"
