from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ArtifactType(str, Enum):
    docker = "docker"
    helm = "helm"
    generic = "generic"


class ValidateRequest(BaseModel):
    artifact_reference: str
    artifact_type: ArtifactType
    project: str


class ImportRequest(BaseModel):
    registration_id: str
    artifact_reference: str
    artifact_type: ArtifactType
    project: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class UpdateRequest(BaseModel):
    artifact_reference: str
    artifact_type: ArtifactType
    project: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class ArtifactResult(BaseModel):
    registration_id: str
    digest: str
    harbor_url: str
    status: str


class ValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)


class ErrorDetail(BaseModel):
    code: str
    message: str
    detail: Any = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
