"""
Harbor API client stub.

Replace the _simulate_* methods with real Harbor API calls when integrating
against a live Harbor instance.  All public methods raise HarborError on
failure so callers get a uniform exception type.

Environment variables:
  HARBOR_URL      Base URL of Harbor, e.g. https://harbor.example.com
  HARBOR_USERNAME Robot-account username
  HARBOR_PASSWORD Robot-account secret / token
"""
from __future__ import annotations

import hashlib
import logging
import os

import httpx

log = logging.getLogger(__name__)

HARBOR_URL = os.getenv("HARBOR_URL", "https://harbor.example.com")
HARBOR_USER = os.getenv("HARBOR_USERNAME", "robot$sreg")
HARBOR_PASS = os.getenv("HARBOR_PASSWORD", "changeme")


class HarborError(Exception):
    def __init__(self, message: str, status: int = 500) -> None:
        self.message = message
        self.status = status
        super().__init__(message)


class HarborClient:
    def __init__(self) -> None:
        self._base = HARBOR_URL.rstrip("/")
        self._auth = (HARBOR_USER, HARBOR_PASS)

    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    async def check_artifact(self, project: str, reference: str) -> dict[str, str]:
        """Verify the artifact is reachable and return its digest."""
        return await self._simulate_check(project, reference)

    async def copy_artifact(
        self,
        project: str,
        source_reference: str,
        metadata_labels: dict[str, str],
    ) -> dict[str, str]:
        """Copy/pull the artifact into Harbor and attach metadata labels."""
        return await self._simulate_copy(project, source_reference, metadata_labels)

    async def delete_artifact(self, project: str, digest: str) -> None:
        """Remove an artifact from Harbor by digest."""
        await self._simulate_delete(project, digest)

    async def update_artifact_labels(
        self,
        project: str,
        digest: str,
        metadata_labels: dict[str, str],
    ) -> dict[str, str]:
        """Update Harbor artifact labels (metadata) without re-pulling."""
        return await self._simulate_update_labels(project, digest, metadata_labels)

    async def scan_artifact(self, project: str, digest: str) -> dict[str, str]:
        """Trigger a security scan and return the scan status."""
        return await self._simulate_scan(project, digest)

    # ------------------------------------------------------------------ #
    # Stubs — swap for real httpx calls against Harbor API v2             #
    # ------------------------------------------------------------------ #

    async def _simulate_check(self, project: str, reference: str) -> dict[str, str]:
        log.info("[harbor-stub] check_artifact project=%s ref=%s", project, reference)
        if not reference or "/" not in reference:
            raise HarborError(f"Invalid artifact reference: '{reference}'", status=422)
        digest = "sha256:" + hashlib.sha256(reference.encode()).hexdigest()
        return {"digest": digest, "status": "reachable"}

    async def _simulate_copy(
        self, project: str, source: str, labels: dict[str, str]
    ) -> dict[str, str]:
        log.info("[harbor-stub] copy_artifact project=%s source=%s labels=%s", project, source, labels)
        digest = "sha256:" + hashlib.sha256(f"{project}/{source}".encode()).hexdigest()
        harbor_url = f"{self._base}/harbor/projects/{project}/repositories/{source.replace(':', '/')}/artifacts/{digest}"
        return {"digest": digest, "harbor_url": harbor_url}

    async def _simulate_delete(self, project: str, digest: str) -> None:
        log.info("[harbor-stub] delete_artifact project=%s digest=%s", project, digest)

    async def _simulate_update_labels(
        self, project: str, digest: str, labels: dict[str, str]
    ) -> dict[str, str]:
        log.info("[harbor-stub] update_labels project=%s digest=%s", project, digest)
        harbor_url = f"{self._base}/harbor/projects/{project}/artifacts/{digest}"
        return {"digest": digest, "harbor_url": harbor_url}

    async def _simulate_scan(self, project: str, digest: str) -> dict[str, str]:
        log.info("[harbor-stub] scan project=%s digest=%s", project, digest)
        return {"status": "Success", "severity": "None"}
