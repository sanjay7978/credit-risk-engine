"""FastAPI application for the Explainable Credit Risk Decision Engine.

App creation, middleware, exception handlers and startup live here; the routes are in backend/routers/.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from backend.deps import database_error_handler
from backend.logging_config import configure_logging, request_id_var as _request_id_var
from backend.routers import ai, assess, health, history, mlops, monitoring, pricing, reviews
from backend.routers.assess import _build_audit_record  # noqa: F401  (kept importable from here)
from src.mlops.registry import ensure_serving_bundle_registered

configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """On startup, make sure the registry knows the bundle that serves. A down database or a
    registry error is logged and startup continues."""
    try:
        ensure_serving_bundle_registered()
    except Exception:  # ensure_... never raises; this is belt and braces for startup
        logger.warning("Serving-bundle registration failed at startup.", exc_info=True)
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Explainable Credit Risk & Loan Default Decision Engine",
    description="Enterprise API serving calibrated default probability, local TreeSHAP reason codes, policy decisions, audit persistence, What-If simulation, and counterfactual decision intelligence.",
    version="1.2.0",
)

LOCAL_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


def cors_origins(value: str | None) -> list[str]:
    """Allowed browser origins: CORS_ORIGINS (comma-separated) in a deployment, else local dev.

    Bare hosts get https://. A bare Render service name (no dot, as render.yaml's `host`
    property supplies it, e.g. `credit-risk-web-23vi`) is its public `<name>.onrender.com`.
    """
    if not value or not value.strip():
        return LOCAL_ORIGINS
    origins = []
    for item in value.split(","):
        item = item.strip().rstrip("/")
        if item:
            if "://" not in item:
                item = f"https://{item if '.' in item else item + '.onrender.com'}"
            origins.append(item)
    return origins


logger = logging.getLogger("credit_risk.api")  # never log applicant data
access_logger = logging.getLogger("credit_risk.access")

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    """Tag every request with an ID (echoed in X-Request-ID) and turn unhandled errors into a clean 500.

    Registered before CORSMiddleware so it sits inside it: the 500 below still gets CORS headers.
    """
    incoming = request.headers.get("x-request-id", "")
    request_id = incoming if _REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex
    request.state.request_id = request_id
    token = _request_id_var.set(request_id)
    started = time.perf_counter()
    try:
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Unhandled error on %s %s (request ID: %s)", request.method, request.url.path, request_id)
            response = JSONResponse(status_code=500, content={"detail": "Internal server error.", "request_id": request_id})
        access_logger.info(
            "%s %s -> %s",
            request.method,
            request.url.path,
            response.status_code,
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
    finally:
        _request_id_var.reset(token)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's 422, minus each error's echoed `input` (a NaN/Infinity there can't be serialized)."""
    errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Any database error a route does not handle itself becomes one 503 (see backend/deps.py)."""
    return await database_error_handler(request, exc)


MAX_BODY_BYTES = 1_000_000  # a 100-applicant /assess/batch is about 60 KB


class BodySizeLimitMiddleware:
    """Answer 413 when a request body is over the limit (by Content-Length, or once streaming exceeds it).

    Added before CORSMiddleware so CORS stays outermost and the 413 carries CORS headers.
    """

    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def _reject(self, send) -> None:
        body = json.dumps({"detail": f"Request body too large (limit {self.max_bytes} bytes)."}).encode()
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > self.max_bytes:
            await self._reject(send)
            return
        # Buffer the (at most max_bytes) body so a streamed body over the limit is refused before the app runs.
        messages, total = [], 0
        while True:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break
            total += len(message.get("body", b""))
            if total > self.max_bytes:
                await self._reject(send)
                return
            if not message.get("more_body", False):
                break
        replay = iter(messages)

        async def replay_receive():
            return next(replay, None) or await receive()

        await self.app(scope, replay_receive, send)


app.add_middleware(BodySizeLimitMiddleware)

# Enable CORS: the deployed site only when CORS_ORIGINS is set, otherwise local development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(os.getenv("CORS_ORIGINS")),
    allow_credentials=False,  # the app uses no cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(assess.router)
app.include_router(history.router)
app.include_router(reviews.router)
app.include_router(pricing.router)
app.include_router(ai.router)
app.include_router(monitoring.router)
app.include_router(mlops.router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
