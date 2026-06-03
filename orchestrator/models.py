from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ArtifactType(str, Enum):
    docker = "docker"
    helm = "helm"
    generic = "generic"


class SoftwareMetadata(BaseModel):
    name: str = Field(..., description="Software name")
    version: str = Field(..., description="Semantic version string")
    description: str | None = None
    vendor: str | None = None
    license: str | None = None
    tags: list[str] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)


class RegisterRequest(BaseModel):
    metadata: SoftwareMetadata
    artifact_type: ArtifactType = ArtifactType.docker
    artifact_reference: str = Field(
        ...,
        description="Source artifact ref (e.g. docker.io/myimage:1.0.0)",
    )
    project: str = Field(..., description="Harbor project / namespace")


class UpdateRequest(BaseModel):
    metadata: SoftwareMetadata
    artifact_reference: str | None = Field(
        None, description="New artifact ref; omit to keep existing"
    )
    project: str


class RegisterResponse(BaseModel):
    registration_id: str
    metadata_id: str
    artifact_digest: str
    harbor_url: str
    status: str = "registered"


class UpdateResponse(BaseModel):
    registration_id: str
    metadata_id: str
    artifact_digest: str | None
    status: str = "updated"


class DeleteResponse(BaseModel):
    registration_id: str
    status: str = "deleted"


class ErrorDetail(BaseModel):
    code: str
    message: str
    service: str | None = None
    detail: Any = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
