from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from config import REPO_ROOT

from .factories import TINY_PDF


@pytest.fixture(autouse=True)
def media_root(settings: Any, tmp_path: Path) -> Path:
    """Every test stores uploads in its own temporary folder."""
    root = tmp_path / "media"
    root.mkdir()
    settings.MEDIA_ROOT = root
    return root


@pytest.fixture
def api() -> APIClient:
    return APIClient()


@pytest.fixture
def make_pdf() -> Callable[..., SimpleUploadedFile]:
    def _make(
        name: str = "paper.pdf",
        content: bytes = TINY_PDF,
        content_type: str = "application/pdf",
    ) -> SimpleUploadedFile:
        return SimpleUploadedFile(name, content, content_type=content_type)

    return _make


@pytest.fixture
def sample_report() -> dict[str, Any]:
    return json.loads((REPO_ROOT / "docs" / "sample_report.json").read_text(encoding="utf-8"))


@pytest.fixture
def report_schema() -> dict[str, Any]:
    return json.loads((REPO_ROOT / "docs" / "report.schema.json").read_text(encoding="utf-8"))


def uploaded_files(media_root: Path) -> list[Path]:
    folder = media_root / "uploads"
    return sorted(folder.iterdir()) if folder.exists() else []
