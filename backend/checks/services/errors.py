"""Use-case errors. The API layer maps each one to an HTTP status (checks/api/exceptions.py)."""


class ServiceError(Exception):
    code = "error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidUploadError(ServiceError):
    code = "invalid_pdf"


class UploadTooLargeError(ServiceError):
    code = "file_too_large"


class CheckNotFoundError(ServiceError):
    code = "check_not_found"

    def __init__(self, check_id: str) -> None:
        super().__init__(f"No check with id '{check_id}'.")


class ReportNotReadyError(ServiceError):
    code = "report_not_ready"
