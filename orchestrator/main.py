"""Orchestrator service — single entry point for clients."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import JSONResponse

from models import (
    DeleteResponse,
    ErrorDetail,
    ErrorResponse,
    RegisterRequest,
    RegisterResponse,
    UpdateRequest,
    UpdateResponse,
)
from saga import RegistrationSaga, ServiceError

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

app = FastAPI(title="Software Registration Orchestrator", version="1.0.0")
saga = RegistrationSaga()


# ------------------------------------------------------------------ #
# Error handling                                                       #
# ------------------------------------------------------------------ #


def _service_error_response(exc: ServiceError) -> JSONResponse:
    """Map a downstream ServiceError to a structured HTTP response."""
    upstream_msg = exc.body.get("error", {}).get("message") or exc.body.get("message", str(exc))
    detail = exc.body.get("error", {}).get("detail") or exc.body

    http_status = exc.status
    # 4xx from downstream → surface as-is; 5xx → 502 Bad Gateway
    if http_status >= 500:
        http_status = status.HTTP_502_BAD_GATEWAY

    return JSONResponse(
        status_code=http_status,
        content=ErrorResponse(
            error=ErrorDetail(
                code="UPSTREAM_ERROR",
                message=upstream_msg,
                service=exc.service,
                detail=detail,
            )
        ).model_dump(),
    )


# ------------------------------------------------------------------ #
# Routes                                                               #
# ------------------------------------------------------------------ #


@app.post(
    "/registrations",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new software artifact with metadata",
)
async def register(req: RegisterRequest) -> Any:
    try:
        result = await saga.register(req)
    except ServiceError as exc:
        log.error("register saga failed: %s", exc)
        return _service_error_response(exc)

    return RegisterResponse(
        registration_id=result["registration_id"],
        metadata_id=result["metadata_id"],
        artifact_digest=result["artifact_digest"],
        harbor_url=result["harbor_url"],
    )


@app.put(
    "/registrations/{registration_id}",
    response_model=UpdateResponse,
    summary="Update metadata (and optionally the artifact) for a registration",
)
async def update(registration_id: str, req: UpdateRequest) -> Any:
    try:
        result = await saga.update(registration_id, req)
    except ServiceError as exc:
        log.error("update saga failed for %s: %s", registration_id, exc)
        if exc.status == 404:
            raise HTTPException(status_code=404, detail="Registration not found") from exc
        return _service_error_response(exc)

    return UpdateResponse(
        registration_id=registration_id,
        metadata_id=result["metadata_id"],
        artifact_digest=result.get("artifact_digest"),
    )


@app.delete(
    "/registrations/{registration_id}",
    response_model=DeleteResponse,
    summary="Delete a registration — removes both artifact and metadata",
)
async def delete(registration_id: str) -> Any:
    try:
        await saga.delete(registration_id)
    except ServiceError as exc:
        log.error("delete saga failed for %s: %s", registration_id, exc)
        if exc.status == 404:
            raise HTTPException(status_code=404, detail="Registration not found") from exc
        return _service_error_response(exc)

    return DeleteResponse(registration_id=registration_id)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
