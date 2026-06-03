"""Database bootstrap and helpers for the metadata service."""
from __future__ import annotations

import os

import asyncpg

_pool: asyncpg.Pool | None = None

DSN = os.getenv(
    "DATABASE_URL",
    "postgresql://sreg:sreg@postgres:5432/software_registration",
)

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS software_registrations (
    metadata_id       TEXT PRIMARY KEY,
    registration_id   TEXT,
    name              TEXT NOT NULL,
    version           TEXT NOT NULL,
    description       TEXT,
    vendor            TEXT,
    license           TEXT,
    tags              TEXT[],
    extra             JSONB DEFAULT '{}',
    artifact_reference TEXT,
    artifact_type      TEXT,
    project           TEXT,
    artifact_digest   TEXT,
    harbor_url        TEXT,
    created_at        TIMESTAMPTZ DEFAULT NOW(),
    updated_at        TIMESTAMPTZ DEFAULT NOW()
);
"""


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(DSN)
        async with _pool.acquire() as conn:
            await conn.execute(CREATE_TABLE)
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
