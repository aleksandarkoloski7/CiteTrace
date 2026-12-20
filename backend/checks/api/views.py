"""Thin HTTP layer: validate input, call a service, return its output."""

from __future__ import annotations

from django.db import connection
from django.http import HttpResponse
from django.urls import reverse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from checks.api import serializers as s
from checks.api.exceptions import error_body
from checks.api.throttles import UploadRateThrottle
from checks.services import checks as service
from checks.services.uploads import max_upload_bytes

# Multipart framing around the file; a request bigger than this is rejected before parsing.
MULTIPART_OVERHEAD_BYTES = 64 * 1024

ERRORS = {
    404: OpenApiResponse(s.ErrorSerializer, description="Unknown check id."),
    409: OpenApiResponse(s.ErrorSerializer, description="The check is not done."),
}


class CheckListView(APIView):
    parser_classes = [MultiPartParser]
    throttle_classes = [UploadRateThrottle]
    throttle_scope = "uploads"

    @extend_schema(
        summary="Upload a PDF and start a check",
        request=s.UploadSerializer,
        responses={
            202: s.CheckCreatedSerializer,
            400: OpenApiResponse(s.ErrorSerializer, description="Missing file or not a PDF."),
            413: OpenApiResponse(s.ErrorSerializer, description="File larger than MAX_UPLOAD_MB."),
            429: OpenApiResponse(s.ErrorSerializer, description="Too many uploads."),
        },
    )
    def post(self, request: Request) -> Response:
        if _content_length(request) > max_upload_bytes() + MULTIPART_OVERHEAD_BYTES:
            return Response(
                error_body("file_too_large", "The file is larger than the upload limit."),
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        upload = s.UploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        check = service.create_check(upload.validated_data["file"])

        def url(name: str) -> str:
            return request.build_absolute_uri(reverse(name, args=[check.pk]))

        body = {
            "check_id": str(check.pk),
            "status": check.status,
            "status_url": url("check-status"),
            "report_url": url("check-report"),
        }
        return Response(body, status=status.HTTP_202_ACCEPTED)


class CheckStatusView(APIView):
    @extend_schema(
        summary="Status and progress of a check",
        responses={200: s.CheckStatusSerializer, 404: ERRORS[404]},
    )
    def get(self, request: Request, check_id: str) -> Response:
        return Response(service.get_status(check_id))


class CheckReportView(APIView):
    @extend_schema(summary="The finished report", responses={200: s.ReportSerializer, **ERRORS})
    def get(self, request: Request, check_id: str) -> Response:
        return Response(service.build_report(check_id))


class CheckCsvView(APIView):
    @extend_schema(
        summary="The reference table as CSV",
        responses={(200, "text/csv"): OpenApiTypes.STR, **ERRORS},
    )
    def get(self, request: Request, check_id: str) -> HttpResponse:
        check, text = service.export_csv(check_id)
        response = HttpResponse(text.encode("utf-8"), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="citetrace-{check.pk}.csv"'
        return response


class HealthView(APIView):
    @extend_schema(
        summary="Liveness and database check",
        responses={200: s.HealthSerializer, 503: s.ErrorSerializer},
    )
    def get(self, request: Request) -> Response:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            return Response(
                error_body("database_unavailable", "The database is not reachable."),
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"status": "ok"})


def _content_length(request: Request) -> int:
    try:
        return int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        return 0
