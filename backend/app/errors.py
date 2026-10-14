"""Domain-level exceptions mapped to HTTP responses in main.py."""
from __future__ import annotations


class BusinessError(Exception):
    """Base class for expected, user-facing failures."""

    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None, detail: dict | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.detail = detail or {}


class NotFoundError(BusinessError):
    status_code = 404
    code = "not_found"


class PermissionDenied(BusinessError):
    status_code = 403
    code = "permission_denied"


class AuthError(BusinessError):
    status_code = 401
    code = "unauthorized"


class ConflictError(BusinessError):
    status_code = 409
    code = "booking_conflict"


class ValidationError(BusinessError):
    status_code = 422
    code = "validation_error"
