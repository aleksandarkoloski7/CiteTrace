"""Input validation for uploads, and the response shapes (used for the OpenAPI docs)."""

from rest_framework import serializers


class UploadSerializer(serializers.Serializer):
    file = serializers.FileField(help_text="The paper as a PDF.")


class ErrorDetailSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()


class ErrorSerializer(serializers.Serializer):
    error = ErrorDetailSerializer()


class CheckCreatedSerializer(serializers.Serializer):
    check_id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=["queued", "running", "done", "failed"])
    status_url = serializers.URLField()
    report_url = serializers.URLField()


class CheckStatusSerializer(serializers.Serializer):
    check_id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=["queued", "running", "done", "failed"])
    percentage = serializers.IntegerField(min_value=0, max_value=100)
    current_step = serializers.ChoiceField(
        choices=["extract", "link", "validate", "check"],
        allow_null=True,
        help_text="The step running now, or the last one that ran. Null while queued.",
    )
    latest_lookups = serializers.ListField(
        child=serializers.CharField(), help_text="Up to 5 most recent lookups, oldest first."
    )
    error = serializers.CharField(
        allow_null=True, help_text="Short user-facing message; null unless status is failed."
    )


class PaperSerializer(serializers.Serializer):
    title = serializers.CharField()
    authors = serializers.ListField(child=serializers.CharField())
    venue = serializers.CharField(allow_null=True)
    year = serializers.IntegerField(allow_null=True)
    abstract = serializers.CharField()


class SummarySerializer(serializers.Serializer):
    total = serializers.IntegerField()
    green = serializers.IntegerField()
    yellow = serializers.IntegerField()
    red = serializers.IntegerField()


class ValidationSerializer(serializers.Serializer):
    exists = serializers.BooleanField()
    source_database = serializers.CharField(allow_null=True)
    match_score = serializers.FloatField(min_value=0, max_value=1)


class CitationSerializer(serializers.Serializer):
    marker = serializers.CharField()
    sentence = serializers.CharField()
    section = serializers.CharField()
    page = serializers.IntegerField()
    closest_passage = serializers.CharField(allow_null=True)


class ReferenceSerializer(serializers.Serializer):
    id = serializers.CharField()
    raw = serializers.CharField()
    title = serializers.CharField(allow_null=True)
    authors = serializers.ListField(child=serializers.CharField())
    year = serializers.IntegerField(allow_null=True)
    doi = serializers.CharField(allow_null=True)
    verdict = serializers.ChoiceField(choices=["green", "yellow", "red"])
    reason = serializers.CharField()
    validation = ValidationSerializer()
    citations = CitationSerializer(many=True)


class ReportSerializer(serializers.Serializer):
    """Mirrors docs/report.schema.json."""

    check_id = serializers.CharField()
    status = serializers.ChoiceField(choices=["queued", "running", "done", "failed"])
    paper = PaperSerializer()
    summary = SummarySerializer()
    references = ReferenceSerializer(many=True)


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()
