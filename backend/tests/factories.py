"""Small helpers to create checks in a given state without running the pipeline."""

from __future__ import annotations

from typing import Any

from django.core.files.base import ContentFile

from checks.models import Check, Citation, Reference

# A few bytes that pass the PDF checks (generated here: no binary files in the repo).
TINY_PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n"


def make_check(status: str = Check.Status.QUEUED, with_file: bool = True, **fields: Any) -> Check:
    check = Check(original_filename="paper.pdf", status=status, **fields)
    if with_file:
        check.file.save("test-upload.pdf", ContentFile(TINY_PDF), save=False)
    check.save()
    return check


def make_reference(check: Check, position: int = 0, **fields: Any) -> Reference:
    defaults: dict[str, Any] = {
        "ref_id": f"ref-{position + 1}",
        "raw": "Raw reference text",
        "title": "A title",
        "authors": ["A. Author"],
        "year": 2020,
        "verdict": "green",
        "reason": "Fine.",
        "exists": True,
        "source_database": "crossref",
        "match_score": 0.9,
    }
    defaults.update(fields)
    return Reference.objects.create(check_run=check, position=position, **defaults)


def make_citation(reference: Reference, position: int = 0, **fields: Any) -> Citation:
    defaults: dict[str, Any] = {
        "marker": f"[{position + 1}]",
        "sentence": "A claim.",
        "section": "Introduction",
        "page": 1,
    }
    defaults.update(fields)
    return Citation.objects.create(reference=reference, position=position, **defaults)
