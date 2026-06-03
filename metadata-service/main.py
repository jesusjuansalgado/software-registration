"""Metadata service — validate / ingest / update / delete registration metadata."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, status

from db import close_pool, get_pool
from models import (
    ErrorDetail,
    ErrorResponse,
    IngestResult,
    MetadataRecord,
    SoftwareMetadata,
    ValidationResult,
)
from service import (
    delete_by_metadata_id,
    delete_registration,
    get_registration,
    ingest_metadata,
    link_artifact,
    update_registration,
    validate_metadata,
)

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Software Registration – Metadata Service", version="1.0.0")


@app.on_event("startup")
async def startup() -> None:
    await get_pool()


@app.on_event("shutdown")
async def shutdown() -> None:
    await close_pool()


def _err(code: str, msg: str, detail: Any = None, status_code: int = 400):
    raise HTTPException(
        status_code=status_code,
        detail=ErrorResponse(
            error=ErrorDetail(code=code, message=msg, detail=detail)
        ).model_dump(),
    )


# ------------------------------------------------------------------ #
# Validation                                                           #
# ------------------------------------------------------------------ #


@app.post("/validate", response_model=ValidationResult)
async def validate(meta: SoftwareMetadata) -> ValidationResult:
    errors = validate_metadata(meta)
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=ErrorResponse(
                error=ErrorDetail(
                    code="VALIDATION_ERROR",
                    message="Metadata validation failed",
                    detail=errors,
                )
            ).model_dump(),
        )
    return ValidationResult(valid=True)


# ------------------------------------------------------------------ #
# Ingest                                                               #
# ------------------------------------------------------------------ #


@app.post("/ingest", response_model=IngestResult, status_code=status.HTTP_201_CREATED)
async def ingest(meta: SoftwareMetadata) -> IngestResult:
    metadata_id = await ingest_metadata(meta)
    return IngestResult(metadata_id=metadata_id)


# ------------------------------------------------------------------ #
# Registration CRUD                                                    #
# ------------------------------------------------------------------ #


@app.get("/registrations/{registration_id}", response_model=MetadataRecord)
async def get(registration_id: str) -> MetadataRecord:
    rec = await get_registration(registration_id)
    if not rec:
        _err("NOT_FOUND", "Registration not found", status_code=404)
    return rec  # type: ignore[return-value]


@app.put("/registrations/{registration_id}", response_model=MetadataRecord)
async def update(registration_id: str, meta: SoftwareMetadata) -> MetadataRecord:
    errors = validate_metadata(meta)
    if errors:
        _err("VALIDATION_ERROR", "Metadata validation failed", detail=errors)
    rec = await update_registration(registration_id, meta)
    if not rec:
        _err("NOT_FOUND", "Registration not found", status_code=404)
    return rec  # type: ignore[return-value]


@app.delete("/registrations/{registration_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(registration_id: str) -> None:
    deleted = await delete_registration(registration_id)
    if not deleted:
        _err("NOT_FOUND", "Registration not found", status_code=404)


# ------------------------------------------------------------------ #
# Internal endpoints (called only by orchestrator for compensation)   #
# ------------------------------------------------------------------ #


@app.delete("/internal/{metadata_id}", status_code=status.HTTP_204_NO_CONTENT)
async def internal_delete(metadata_id: str) -> None:
    """Compensate a failed register saga by removing an uncommitted metadata row."""
    await delete_by_metadata_id(metadata_id)


@app.patch("/internal/{metadata_id}/link")
async def internal_link(metadata_id: str, payload: dict[str, Any]) -> dict[str, str]:
    """Link artifact information to an already-ingested metadata record."""
    await link_artifact(
        metadata_id=metadata_id,
        registration_id=payload["registration_id"],
        artifact_reference=payload["artifact_reference"],
        artifact_type=payload["artifact_type"],
        project=payload["project"],
        artifact_digest=payload["artifact_digest"],
        harbor_url=payload["harbor_url"],
    )
    return {"status": "linked"}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
