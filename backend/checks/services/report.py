"""DB models -> report dict in the shape of docs/report.schema.json. The only place that does it."""

from __future__ import annotations

from typing import Any

from django.db.models import Prefetch

from checks.models import Check, Citation, Reference, Verdict


def build_report(check: Check) -> dict[str, Any]:
    references = list(
        check.references.order_by("position").prefetch_related(
            Prefetch("citations", queryset=Citation.objects.order_by("position"))
        )
    )
    return {
        "check_id": str(check.pk),
        "status": check.status,
        "paper": {
            "title": check.title,
            "authors": list(check.authors or []),
            "venue": check.venue,
            "year": check.year,
            "abstract": check.abstract,
        },
        "summary": summarize(references),
        "references": [_reference(ref) for ref in references],
    }


def summarize(references: list[Reference]) -> dict[str, int]:
    summary = {"total": len(references)}
    for verdict in Verdict.values:
        summary[verdict] = sum(1 for ref in references if ref.verdict == verdict)
    return summary


def _reference(ref: Reference) -> dict[str, Any]:
    return {
        "id": ref.ref_id,
        "raw": ref.raw,
        "title": ref.title,
        "authors": list(ref.authors or []),
        "year": ref.year,
        "doi": ref.doi,
        "verdict": ref.verdict,
        "reason": ref.reason,
        "validation": {
            "exists": bool(ref.exists),
            "source_database": ref.source_database,
            "match_score": ref.match_score if ref.match_score is not None else 0.0,
        },
        "citations": [_citation(cit) for cit in ref.citations.all()],
    }


def _citation(cit: Citation) -> dict[str, Any]:
    return {
        "marker": cit.marker,
        "sentence": cit.sentence,
        "section": cit.section,
        "page": cit.page,
        "closest_passage": cit.closest_passage,
    }
