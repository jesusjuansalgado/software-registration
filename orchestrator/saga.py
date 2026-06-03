"""
Saga coordinator for the software-registration workflow.

Each public method runs a choreography of steps against the metadata
and artifact services.  On any failure the saga executes its
compensation log to leave both services in a consistent state.
"""
from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager
from typing import Any

import httpx

from models import RegisterRequest, UpdateRequest

log = logging.getLogger(__name__)

METADATA_BASE = "http://metadata-service:8001"
ARTIFACT_BASE = "http://artifact-service:8002"


class ServiceError(Exception):
    def __init__(self, service: str, status: int, body: dict[str, Any]) -> None:
        self.service = service
        self.status = status
        self.body = body
        super().__init__(f"{service} returned {status}: {body}")


@asynccontextmanager
async def _client():
    async with httpx.AsyncClient(timeout=30.0) as c:
        yield c


def _raise(service: str, r: httpx.Response) -> None:
    try:
        body = r.json()
    except Exception:
        body = {"raw": r.text}
    raise ServiceError(service, r.status_code, body)


class RegistrationSaga:
    # ------------------------------------------------------------------ #
    # Register                                                             #
    # ------------------------------------------------------------------ #

    async def register(self, req: RegisterRequest) -> dict[str, Any]:
        registration_id = str(uuid.uuid4())
        metadata_id: str | None = None

        async with _client() as c:
            # Step 1 – validate metadata
            r = await c.post(f"{METADATA_BASE}/validate", json=req.metadata.model_dump())
            if r.status_code != 200:
                _raise("metadata-service", r)

            # Step 2 – validate artifact
            r = await c.post(
                f"{ARTIFACT_BASE}/validate",
                json={
                    "artifact_reference": req.artifact_reference,
                    "artifact_type": req.artifact_type,
                    "project": req.project,
                },
            )
            if r.status_code != 200:
                _raise("artifact-service", r)

            # Step 3 – ingest metadata (compensable)
            r = await c.post(f"{METADATA_BASE}/ingest", json=req.metadata.model_dump())
            if r.status_code not in (200, 201):
                _raise("metadata-service", r)
            metadata_id = r.json()["metadata_id"]

            # Step 4 – import artifact (compensable); pass registration_id so the
            # artifact service can store it and be addressed by it on update/delete.
            try:
                r = await c.post(
                    f"{ARTIFACT_BASE}/import",
                    json={
                        "registration_id": registration_id,
                        "artifact_reference": req.artifact_reference,
                        "artifact_type": req.artifact_type,
                        "project": req.project,
                        "metadata": req.metadata.model_dump(),
                    },
                )
                if r.status_code not in (200, 201):
                    _raise("artifact-service", r)
                artifact_digest = r.json()["digest"]
                harbor_url = r.json()["harbor_url"]
            except Exception:
                # Compensate: delete the already-ingested metadata
                await self._delete_metadata(c, metadata_id)
                raise

            # Step 5 – link artifact info back into the metadata record
            await c.patch(
                f"{METADATA_BASE}/internal/{metadata_id}/link",
                json={
                    "registration_id": registration_id,
                    "artifact_reference": req.artifact_reference,
                    "artifact_type": req.artifact_type,
                    "project": req.project,
                    "artifact_digest": artifact_digest,
                    "harbor_url": harbor_url,
                },
            )

            return {
                "registration_id": registration_id,
                "metadata_id": metadata_id,
                "artifact_digest": artifact_digest,
                "harbor_url": harbor_url,
            }

    # ------------------------------------------------------------------ #
    # Update                                                               #
    # ------------------------------------------------------------------ #

    async def update(self, registration_id: str, req: UpdateRequest) -> dict[str, Any]:
        async with _client() as c:
            # Fetch current state so we can roll back artifact if needed
            r = await c.get(f"{METADATA_BASE}/registrations/{registration_id}")
            if r.status_code == 404:
                raise ServiceError("metadata-service", 404, {"message": "registration not found"})
            if r.status_code != 200:
                _raise("metadata-service", r)
            current = r.json()
            old_metadata = current["metadata"]

            # Step 1 – validate new metadata
            r = await c.post(f"{METADATA_BASE}/validate", json=req.metadata.model_dump())
            if r.status_code != 200:
                _raise("metadata-service", r)

            # Step 2 – update artifact (if a new reference is supplied)
            new_digest: str | None = None
            new_harbor_url: str | None = None
            if req.artifact_reference:
                r = await c.put(
                    f"{ARTIFACT_BASE}/update/{registration_id}",
                    json={
                        "artifact_reference": req.artifact_reference,
                        "artifact_type": current.get("artifact_type", "docker"),
                        "project": req.project,
                        "metadata": req.metadata.model_dump(),
                    },
                )
                if r.status_code != 200:
                    _raise("artifact-service", r)
                new_digest = r.json()["digest"]
                new_harbor_url = r.json()["harbor_url"]

            # Step 3 – update metadata (compensable)
            try:
                r = await c.put(
                    f"{METADATA_BASE}/registrations/{registration_id}",
                    json=req.metadata.model_dump(),
                )
                if r.status_code != 200:
                    _raise("metadata-service", r)
            except Exception:
                # Compensate: restore old artifact if we changed it
                if req.artifact_reference:
                    await self._restore_artifact(c, registration_id, old_metadata, current)
                raise

            return {
                "metadata_id": current["metadata_id"],
                "artifact_digest": new_digest or current.get("artifact_digest"),
                "harbor_url": new_harbor_url or current.get("harbor_url"),
            }

    # ------------------------------------------------------------------ #
    # Delete                                                               #
    # ------------------------------------------------------------------ #

    async def delete(self, registration_id: str) -> None:
        async with _client() as c:
            # Fetch current state for compensation
            r = await c.get(f"{METADATA_BASE}/registrations/{registration_id}")
            if r.status_code == 404:
                raise ServiceError("metadata-service", 404, {"message": "registration not found"})
            if r.status_code != 200:
                _raise("metadata-service", r)
            current = r.json()

            # Step 1 – delete artifact (compensable)
            r = await c.delete(f"{ARTIFACT_BASE}/delete/{registration_id}")
            if r.status_code not in (200, 204):
                _raise("artifact-service", r)

            # Step 2 – delete metadata
            try:
                r = await c.delete(f"{METADATA_BASE}/registrations/{registration_id}")
                if r.status_code not in (200, 204):
                    _raise("metadata-service", r)
            except Exception:
                # Compensate: re-import artifact
                await self._restore_artifact_from_current(c, registration_id, current)
                raise

    # ------------------------------------------------------------------ #
    # Compensation helpers                                                 #
    # ------------------------------------------------------------------ #

    async def _delete_metadata(self, c: httpx.AsyncClient, metadata_id: str) -> None:
        try:
            await c.delete(f"{METADATA_BASE}/internal/{metadata_id}")
        except Exception:
            log.exception("Compensation failed: could not delete metadata %s", metadata_id)

    async def _restore_artifact(
        self,
        c: httpx.AsyncClient,
        registration_id: str,
        old_metadata: dict[str, Any],
        current: dict[str, Any],
    ) -> None:
        try:
            await c.put(
                f"{ARTIFACT_BASE}/update/{registration_id}",
                json={
                    "artifact_reference": current.get("artifact_reference"),
                    "artifact_type": current.get("artifact_type", "docker"),
                    "project": current.get("project"),
                    "metadata": old_metadata,
                },
            )
        except Exception:
            log.exception("Compensation failed: could not restore artifact for %s", registration_id)

    async def _restore_artifact_from_current(
        self,
        c: httpx.AsyncClient,
        registration_id: str,
        current: dict[str, Any],
    ) -> None:
        try:
            await c.post(
                f"{ARTIFACT_BASE}/import",
                json={
                    "artifact_reference": current.get("artifact_reference"),
                    "artifact_type": current.get("artifact_type", "docker"),
                    "project": current.get("project"),
                    "metadata": current.get("metadata", {}),
                },
            )
        except Exception:
            log.exception("Compensation failed: could not restore artifact for %s", registration_id)
