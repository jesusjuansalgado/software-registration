"""Metadata business logic — validates, persists, and mutates registration records."""
from __future__ import annotations

import json
import re
import uuid

import asyncpg

from db import get_pool
from models import MetadataRecord, SoftwareMetadata

SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?$"
)


def validate_metadata(meta: SoftwareMetadata) -> list[str]:
    errors: list[str] = []
    if not meta.name or len(meta.name.strip()) < 2:
        errors.append("'name' must be at least 2 characters")
    if not SEMVER_RE.match(meta.version):
        errors.append(f"'version' must be semver (got '{meta.version}')")
    if meta.vendor and len(meta.vendor) > 200:
        errors.append("'vendor' must be ≤ 200 characters")
    return errors


async def ingest_metadata(meta: SoftwareMetadata) -> str:
    pool = await get_pool()
    metadata_id = str(uuid.uuid4())
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO software_registrations
                (metadata_id, name, version, description, vendor, license, tags, extra)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            """,
            metadata_id,
            meta.name,
            meta.version,
            meta.description,
            meta.vendor,
            meta.license,
            meta.tags,
            json.dumps(meta.extra),
        )
    return metadata_id


async def get_registration(registration_id: str) -> MetadataRecord | None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM software_registrations WHERE registration_id = $1",
            registration_id,
        )
    if not row:
        return None
    return _row_to_record(row)


async def update_registration(registration_id: str, meta: SoftwareMetadata) -> MetadataRecord | None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE software_registrations
               SET name=$2, version=$3, description=$4, vendor=$5,
                   license=$6, tags=$7, extra=$8, updated_at=NOW()
             WHERE registration_id=$1
            RETURNING *
            """,
            registration_id,
            meta.name,
            meta.version,
            meta.description,
            meta.vendor,
            meta.license,
            meta.tags,
            json.dumps(meta.extra),
        )
    if not row:
        return None
    return _row_to_record(row)


async def delete_registration(registration_id: str) -> bool:
    pool = await get_pool()
    async with pool.acquire() as conn:
        result = await conn.execute(
            "DELETE FROM software_registrations WHERE registration_id = $1",
            registration_id,
        )
    return result != "DELETE 0"


async def delete_by_metadata_id(metadata_id: str) -> bool:
    """Compensation helper: undo an ingest by its internal ID."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        result = await conn.execute(
            "DELETE FROM software_registrations WHERE metadata_id = $1",
            metadata_id,
        )
    return result != "DELETE 0"


async def link_artifact(
    metadata_id: str,
    registration_id: str,
    artifact_reference: str,
    artifact_type: str,
    project: str,
    artifact_digest: str,
    harbor_url: str,
) -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE software_registrations
               SET registration_id=$2, artifact_reference=$3, artifact_type=$4,
                   project=$5, artifact_digest=$6, harbor_url=$7, updated_at=NOW()
             WHERE metadata_id=$1
            """,
            metadata_id,
            registration_id,
            artifact_reference,
            artifact_type,
            project,
            artifact_digest,
            harbor_url,
        )


def _row_to_record(row: asyncpg.Record) -> MetadataRecord:
    extra = row["extra"]
    if isinstance(extra, str):
        extra = json.loads(extra)
    return MetadataRecord(
        metadata_id=row["metadata_id"],
        registration_id=row["registration_id"],
        artifact_reference=row["artifact_reference"],
        artifact_type=row["artifact_type"],
        project=row["project"],
        artifact_digest=row["artifact_digest"],
        harbor_url=row["harbor_url"],
        metadata=SoftwareMetadata(
            name=row["name"],
            version=row["version"],
            description=row["description"],
            vendor=row["vendor"],
            license=row["license"],
            tags=list(row["tags"] or []),
            extra=extra or {},
        ),
    )
