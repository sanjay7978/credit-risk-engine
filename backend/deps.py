"""Shared pieces of the API: error helpers, the admin-token gate, the DB 503 handler and the session dependency."""

from __future__ import annotations

import logging
import os
import secrets

from fastapi import Header, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from backend.database import get_db  # noqa: F401  (re-exported: routers import it from here or from backend.database)
from backend.logging_config import request_id_var as _request_id_var
from backend.ratelimit import client_ip, rate_limit  # noqa: F401  (re-exported for the routers)
from src.validation import DataValidationError

logger = logging.getLogger("credit_risk.api")  # never log applicant data


def server_error(status_code: int, message: str, exc: BaseException) -> HTTPException:
    """Log the real exception server-side; the client gets the sentence and the request ID only."""
    request_id = _request_id_var.get()
    logger.error("%s (request ID: %s)", message, request_id, exc_info=exc)
    return HTTPException(status_code=status_code, detail=f"{message} (request ID: {request_id})")


def input_error(prefix: str, exc: Exception) -> HTTPException:
    """422 for bad applicant data: our own DataValidationError text is user-facing, anything else is not."""
    if isinstance(exc, DataValidationError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{prefix}: {exc}")
    return server_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "The applicant data could not be scored.", exc)


def client_key(request: Request) -> str:
    """Per-visitor key for the AI rate limits (see backend/ratelimit.py client_ip)."""
    return client_ip(request)


async def database_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """One 503 for any database error a route does not handle itself.

    The real exception is logged with the request ID; the client gets a generic sentence and the ID.
    The session dependency (backend.database.get_db) has already rolled the transaction back.
    """
    request_id = _request_id_var.get()
    logger.error("Database error on %s %s (request ID: %s)", request.method, request.url.path, request_id, exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": f"A database error occurred. Nothing was changed. Try again shortly. (request ID: {request_id})"},
    )


def require_admin_token(x_admin_token: str | None = Header(default=None)) -> None:
    """Gate for the /mlops write routes. Fails closed when ADMIN_TOKEN is not configured."""
    expected = os.getenv("ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin endpoints are disabled: ADMIN_TOKEN is not configured.",
        )
    if not x_admin_token or not secrets.compare_digest(x_admin_token.encode(), expected.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
            headers={"WWW-Authenticate": "X-Admin-Token"},
        )
