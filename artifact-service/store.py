"""
In-memory store that tracks which registration_id owns which (project, digest) pair.

In production this would be a real database table.  It exists here so the
artifact service can answer rollback / compensation requests from the orchestrator
without having to re-derive the artifact location from the Harbor API.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ArtifactEntry:
    registration_id: str
    project: str
    digest: str
    harbor_url: str
    artifact_reference: str
    artifact_type: str


_store: dict[str, ArtifactEntry] = {}


def save(entry: ArtifactEntry) -> None:
    _store[entry.registration_id] = entry


def get(registration_id: str) -> ArtifactEntry | None:
    return _store.get(registration_id)


def delete(registration_id: str) -> bool:
    return _store.pop(registration_id, None) is not None
