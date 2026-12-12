from __future__ import annotations

import pytest

from checks.services.verdicts import (
    NOT_FOUND_REASON,
    CitationOutcome,
    citation_verdict,
    evidence_for,
    reference_verdict,
)
from pipeline.contract import CheckResult, ValidationResult, Verdict

FOUND = ValidationResult(
    exists=True,
    matched_record={"abstract": "Some abstract."},
    source_database="crossref",
    match_score=0.9,
)
NOT_FOUND = ValidationResult(
    exists=False, matched_record=None, source_database=None, match_score=0.1
)


def cit(marker: str, verdict: Verdict | None, reason: str = "") -> CitationOutcome:
    result = None if verdict is None else CheckResult(verdict, reason or f"{verdict}", None)
    return CitationOutcome(marker=marker, section="Intro", page=3, result=result)


G, Y, R = Verdict.GREEN, Verdict.YELLOW, Verdict.RED


@pytest.mark.parametrize(
    ("validation", "outcomes", "verdict", "reason"),
    [
        pytest.param(NOT_FOUND, [], R, NOT_FOUND_REASON, id="not-found-no-citations"),
        pytest.param(NOT_FOUND, [cit("[1]", G)], R, NOT_FOUND_REASON, id="not-found-wins"),
        pytest.param(
            FOUND, [cit("[1]", G, "Supported.")], G, "Supported.", id="one-green-keeps-reason"
        ),
        pytest.param(
            FOUND,
            [cit("[1]", G), cit("[2]", G)],
            G,
            "Record found in Crossref and all 2 citations are supported by the source.",
            id="all-green",
        ),
        pytest.param(
            FOUND,
            [],
            G,
            "Record found in Crossref; the paper does not cite it in the text.",
            id="found-never-cited",
        ),
        pytest.param(
            FOUND, [cit("[1]", Y, "Gain not mentioned.")], Y, "Gain not mentioned.", id="one-yellow"
        ),
        pytest.param(
            FOUND,
            [cit("[1]", G), cit("[2]", Y, "Gain not mentioned.")],
            Y,
            "[2] (Intro, p. 3): Gain not mentioned.",
            id="yellow-names-the-citation",
        ),
        pytest.param(
            FOUND,
            [cit("[1]", Y, "First."), cit("[2]", Y, "Second.")],
            Y,
            "[1] (Intro, p. 3): First. 1 other citation also needs review.",
            id="several-yellow",
        ),
        pytest.param(
            FOUND,
            [cit("[1]", Y, "a"), cit("[2]", Y, "b"), cit("[3]", Y, "c")],
            Y,
            "[1] (Intro, p. 3): a 2 other citations also need review.",
            id="many-yellow-plural",
        ),
        pytest.param(
            FOUND,
            [cit("[1]", R, "Contradicts the claim.")],
            Y,
            "Contradicts the claim.",
            id="citation-red-becomes-yellow",
        ),
        pytest.param(
            FOUND,
            [cit("[1]", None)],
            Y,
            "Record found in Crossref, but it has no abstract to check the claim against "
            "(could not be checked).",
            id="no-evidence-could-not-be-checked",
        ),
        pytest.param(
            FOUND,
            [cit("[1]", G), cit("[4]", None)],
            Y,
            "[4] (Intro, p. 3): Record found in Crossref, but it has no abstract to check the "
            "claim against (could not be checked).",
            id="one-unchecked-among-green",
        ),
    ],
)
def test_reference_verdict(validation, outcomes, verdict, reason):
    result = reference_verdict(validation, outcomes)

    assert result.verdict == verdict
    assert result.reason == reason


@pytest.mark.parametrize(
    ("validation", "expected"),
    [
        (FOUND, "Some abstract."),
        (NOT_FOUND, None),
        (ValidationResult(True, None, "openalex", 0.9), None),
        (ValidationResult(True, {"abstract": "   "}, "openalex", 0.9), None),
        (ValidationResult(True, {"abstract": None}, "openalex", 0.9), None),
        (ValidationResult(True, {"title": "x"}, "openalex", 0.9), None),
        (ValidationResult(True, {"abstract": "  text "}, "openalex", 0.9), "text"),
    ],
)
def test_evidence_for(validation, expected):
    assert evidence_for(validation) == expected


def test_citation_verdict_for_unchecked_mentions_database():
    validation = ValidationResult(True, None, "semantic_scholar", 0.8)

    result = citation_verdict(cit("[1]", None), validation)

    assert result.verdict == Y
    assert "Semantic Scholar" in result.reason
