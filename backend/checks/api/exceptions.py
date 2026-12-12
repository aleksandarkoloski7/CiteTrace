"""One error format for every API error: {"error": {"code": "...", "message": "..."}}."""

from __future__ import annotations

import logging
from typing import Any, cast

from django.http import Http404, HttpRequest, JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from checks.services.errors import (
    CheckNotFoundError,
    InvalidUploadError,
    ReportNotReadyError,
    ServiceError,
    UploadTooLargeError,
)

logger = logging.getLogger(__name__)

SERVICE_STATUS: dict[type[ServiceError], int] = {
    InvalidUploadError: status.HTTP_400_BAD_REQUEST,
    UploadTooLargeError: status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
    CheckNotFoundError: status.HTTP_404_NOT_FOUND,
    ReportNotReadyError: status.HTTP_409_CONFLICT,
}


def error_body(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


def error_handler(exc: Exception, context: dict[str, Any]) -> Response:
    if isinstance(exc, ServiceError):
        http_status = SERVICE_STATUS.get(type(exc), status.HTTP_400_BAD_REQUEST)
        return Response(error_body(exc.code, exc.message), status=http_status)

    if isinstance(exc, Http404):
        exc = exceptions.NotFound()

    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled API error", exc_info=exc)
        return Response(
            error_body("server_error", "Internal server error."),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    api_exc = cast(exceptions.APIException, exc)
    if isinstance(api_exc, exceptions.ValidationError):
        code, message = "invalid_request", _flatten(api_exc.detail)
    else:
        code, message = str(api_exc.get_codes()), str(api_exc.detail)
    response.data = error_body(code, message)
    return response


def _flatten(detail: Any, prefix: str = "") -> str:
    if isinstance(detail, dict):
        return " ".join(_flatten(value, f"{key}: ") for key, value in detail.items())
    if isinstance(detail, list):
        return " ".join(_flatten(item, prefix) for item in detail)
    return f"{prefix}{detail}"


def not_found_view(request: HttpRequest, exception: Exception) -> JsonResponse:
    return JsonResponse(error_body("not_found", "Not found."), status=404)


def server_error_view(request: HttpRequest) -> JsonResponse:
    return JsonResponse(error_body("server_error", "Internal server error."), status=500)
