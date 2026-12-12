"""Errors the pipeline may raise on purpose."""


class PipelineError(Exception):
    """A failure the user should hear about, in plain words.

    Raise it from extract/link/validate/check for problems the user can act on, e.g.
    ``raise PipelineError("This PDF looks scanned: no text could be extracted.")``.
    The message is shown as-is in ``GET /api/checks/{id}`` (field ``error``), so keep it
    short and free of internals. Any other exception is reported as a generic failure.
    """

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message
