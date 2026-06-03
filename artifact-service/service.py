"""Artifact business logic — delegates to HarborClient, manages local store."""
from __future__ import annotations

import logging
from typing import Any

from harbor_client import HarborClient, HarborError
from models import ArtifactType
from store import ArtifactEntry, delete, get, save

log = logging.getLogger(__name__)
_harbor = HarborClient()

BLOCKED_SEVERITIES = {"Critical", "High"}


def _metadata_labels(meta: dict[str, Any]) -> dict[str, str]:
    return {
        "sreg.name": str(meta.get("name", "")),
        "sreg.version": str(meta.get("version", "")),
        "sreg.vendor": str(meta.get("vendor", "")),
    }


def validate_reference(reference: str, artifact_type: ArtifactType) -> list[str]:
    errors: list[str] = []
    if not reference:
        errors.append("artifact_reference must not be empty")
        return errors
    if artifact_type == ArtifactType.docker and ":" not in reference:
        errors.append("Docker reference must include a tag (name:tag)")
    return errors


async def check_reachable(project: str, reference: str) -> list[str]:
    errors: list[str] = []
    try:
        await _harbor.check_artifact(project, reference)
    except HarborError as exc:
        errors.append(f"Harbor check failed: {exc.message}")
    return errors


async def import_artifact(
    registration_id: str,
    project: str,
    reference: str,
    artifact_type: ArtifactType,
    metadata: dict[str, Any],
) -> ArtifactEntry:
    labels = _metadata_labels(metadata)
    result = await _harbor.copy_artifact(project, reference, labels)

    # Security scan
    scan = await _harbor.scan_artifact(project, result["digest"])
    if scan.get("severity") in BLOCKED_SEVERITIES:
        await _harbor.delete_artifact(project, result["digest"])
        raise HarborError(
            f"Security scan failed — severity {scan['severity']}", status=422
        )

    entry = ArtifactEntry(
        registration_id=registration_id,
        project=project,
        digest=result["digest"],
        harbor_url=result["harbor_url"],
        artifact_reference=reference,
        artifact_type=artifact_type.value,
    )
    save(entry)
    return entry


async def update_artifact(
    registration_id: str,
    project: str,
    reference: str,
    artifact_type: ArtifactType,
    metadata: dict[str, Any],
) -> ArtifactEntry:
    existing = get(registration_id)

    # If a new reference is given, pull the new image; otherwise just update labels
    if existing and existing.artifact_reference == reference:
        labels = _metadata_labels(metadata)
        result = await _harbor.update_artifact_labels(project, existing.digest, labels)
        entry = ArtifactEntry(
            registration_id=registration_id,
            project=project,
            digest=result["digest"],
            harbor_url=result["harbor_url"],
            artifact_reference=reference,
            artifact_type=artifact_type.value,
        )
    else:
        # New artifact: copy then optionally delete old
        labels = _metadata_labels(metadata)
        result = await _harbor.copy_artifact(project, reference, labels)
        scan = await _harbor.scan_artifact(project, result["digest"])
        if scan.get("severity") in BLOCKED_SEVERITIES:
            await _harbor.delete_artifact(project, result["digest"])
            raise HarborError(
                f"Security scan failed — severity {scan['severity']}", status=422
            )
        if existing:
            try:
                await _harbor.delete_artifact(existing.project, existing.digest)
            except HarborError:
                log.warning("Could not delete old artifact %s", existing.digest)
        entry = ArtifactEntry(
            registration_id=registration_id,
            project=project,
            digest=result["digest"],
            harbor_url=result["harbor_url"],
            artifact_reference=reference,
            artifact_type=artifact_type.value,
        )

    save(entry)
    return entry


async def delete_artifact(registration_id: str) -> None:
    entry = get(registration_id)
    if not entry:
        raise HarborError(f"No artifact found for registration {registration_id}", status=404)
    await _harbor.delete_artifact(entry.project, entry.digest)
    delete(registration_id)
