"""Database models for checks. Data only: behaviour lives in ``checks.services``."""

from __future__ import annotations

import uuid

from django.db import models


class Verdict(models.TextChoices):
    GREEN = "green", "Verified"
    YELLOW = "yellow", "Needs review"
    RED = "red", "Not found"


class Check(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        DONE = "done"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    percentage = models.PositiveSmallIntegerField(default=0)
    current_step = models.CharField(max_length=20, blank=True, default="")
    error = models.CharField(max_length=500, blank=True, default="")

    original_filename = models.CharField(max_length=255)
    # Stored under a random name; cleared once the check has finished.
    file = models.FileField(upload_to="uploads/", max_length=255, null=True, blank=True)

    # The paper as extracted by the pipeline.
    title = models.TextField(blank=True, default="")
    authors = models.JSONField(default=list, blank=True)
    venue = models.TextField(null=True, blank=True)
    year = models.IntegerField(null=True, blank=True)
    abstract = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"], name="check_status_created_idx")]

    def __str__(self) -> str:
        return f"{self.original_filename} ({self.status})"

    @property
    def is_finished(self) -> bool:
        return self.status in (self.Status.DONE, self.Status.FAILED)


class Reference(models.Model):
    check_run = models.ForeignKey(Check, on_delete=models.CASCADE, related_name="references")
    ref_id = models.CharField(max_length=50)
    position = models.PositiveIntegerField()

    raw = models.TextField()
    title = models.TextField(null=True, blank=True)
    authors = models.JSONField(default=list, blank=True)
    venue = models.TextField(null=True, blank=True)
    year = models.IntegerField(null=True, blank=True)
    doi = models.CharField(max_length=255, null=True, blank=True)

    # Result: filled in by the validate and check steps.
    verdict = models.CharField(max_length=10, choices=Verdict.choices, blank=True, default="")
    reason = models.TextField(blank=True, default="")
    exists = models.BooleanField(null=True)
    source_database = models.CharField(max_length=50, null=True, blank=True)
    match_score = models.FloatField(null=True, blank=True)
    matched_record = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["check_run", "ref_id"], name="unique_ref_per_check")
        ]

    def __str__(self) -> str:
        return f"{self.ref_id}: {self.title or self.raw[:60]}"


class Citation(models.Model):
    reference = models.ForeignKey(Reference, on_delete=models.CASCADE, related_name="citations")
    position = models.PositiveIntegerField()
    marker = models.CharField(max_length=100)
    sentence = models.TextField()
    section = models.CharField(max_length=255, blank=True, default="")
    page = models.IntegerField(default=0)

    closest_passage = models.TextField(null=True, blank=True)
    verdict = models.CharField(max_length=10, choices=Verdict.choices, blank=True, default="")
    reason = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["position"]

    def __str__(self) -> str:
        return f"{self.marker} {self.sentence[:60]}"


class CheckEvent(models.Model):
    """A human-readable progress line, e.g. "Crossref: Attention Is All You Need (found)"."""

    check_run = models.ForeignKey(Check, on_delete=models.CASCADE, related_name="events")
    message = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return self.message
