from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SoftwareMetadata(BaseModel):
    name: str
    version: str
    description: str | None = None
    vendor: str | None = None
    license: str | None = None
    tags: list[str] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)


class MetadataRecord(BaseModel):
    metadata_id: str
    registration_id: str | None = None
    artifact_reference: str | None = None
    artifact_type: str | None = None
    project: str | None = None
    artifact_digest: str | None = None
    harbor_url: str | None = None
    metadata: SoftwareMetadata


class ValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)


class IngestResult(BaseModel):
    metadata_id: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    detail: Any = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
