"""Artifact service — validate / import / update / delete via Harbor."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, status

from harbor_client import HarborError
from models import (
    ArtifactResult,
    ErrorDetail,
    ErrorResponse,
    ImportRequest,
    UpdateRequest,
    ValidateRequest,
    ValidationResult,
)
from service import (
    check_reachable,
    delete_artifact,
    import_artifact,
    update_artifact,
    validate_reference,
)

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Software Registration – Artifact Service", version="1.0.0")


def _err(code: str, msg: str, detail: Any = None, status_code: int = 400) -> None:
    raise HTTPException(
        status_code=status_code,
        detail=ErrorResponse(
            error=ErrorDetail(code=code, message=msg, detail=detail)
        ).model_dump(),
    )


def _harbor_status(exc: HarborError) -> int:
    if exc.status == 404:
        return status.HTTP_404_NOT_FOUND
    if exc.status == 422:
        return status.HTTP_422_UNPROCESSABLE_ENTITY
    return status.HTTP_502_BAD_GATEWAY


# ------------------------------------------------------------------ #
# Validation                                                           #
# ------------------------------------------------------------------ #


@app.post("/validate", response_model=ValidationResult)
async def validate(req: ValidateRequest) -> ValidationResult:
    errors = validate_reference(req.artifact_reference, req.artifact_type)
    if not errors:
        errors = await check_reachable(req.project, req.artifact_reference)
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=ErrorResponse(
                error=ErrorDetail(
                    code="VALIDATION_ERROR",
                    message="Artifact validation failed",
                    detail=errors,
                )
            ).model_dump(),
        )
    return ValidationResult(valid=True)


# ------------------------------------------------------------------ #
# Import                                                               #
# ------------------------------------------------------------------ #


@app.post("/import", response_model=ArtifactResult, status_code=status.HTTP_201_CREATED)
async def artifact_import(req: ImportRequest) -> ArtifactResult:
    try:
        entry = await import_artifact(
            registration_id=req.registration_id,
            project=req.project,
            reference=req.artifact_reference,
            artifact_type=req.artifact_type,
            metadata=req.metadata,
        )
    except HarborError as exc:
        _err("HARBOR_ERROR", exc.message, status_code=_harbor_status(exc))

    return ArtifactResult(
        registration_id=entry.registration_id,
        digest=entry.digest,
        harbor_url=entry.harbor_url,
        status="imported",
    )


# ------------------------------------------------------------------ #
# Update                                                               #
# ------------------------------------------------------------------ #


@app.put("/update/{registration_id}", response_model=ArtifactResult)
async def artifact_update(registration_id: str, req: UpdateRequest) -> ArtifactResult:
    try:
        entry = await update_artifact(
            registration_id=registration_id,
            project=req.project,
            reference=req.artifact_reference,
            artifact_type=req.artifact_type,
            metadata=req.metadata,
        )
    except HarborError as exc:
        _err("HARBOR_ERROR", exc.message, status_code=_harbor_status(exc))

    return ArtifactResult(
        registration_id=entry.registration_id,
        digest=entry.digest,
        harbor_url=entry.harbor_url,
        status="updated",
    )


# ------------------------------------------------------------------ #
# Delete                                                               #
# ------------------------------------------------------------------ #


@app.delete("/delete/{registration_id}", status_code=status.HTTP_204_NO_CONTENT)
async def artifact_delete(registration_id: str) -> None:
    try:
        await delete_artifact(registration_id)
    except HarborError as exc:
        _err("HARBOR_ERROR", exc.message, status_code=_harbor_status(exc))


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
