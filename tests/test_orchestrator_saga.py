"""Integration-style saga tests using httpx mock transport."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../orchestrator"))

import json
import uuid
import pytest
import httpx
from unittest.mock import AsyncMock, patch

from models import RegisterRequest, SoftwareMetadata, ArtifactType


GOOD_META = SoftwareMetadata(name="my-app", version="1.0.0", vendor="Acme")
GOOD_REQ = RegisterRequest(
    metadata=GOOD_META,
    artifact_type=ArtifactType.docker,
    artifact_reference="myimage:1.0.0",
    project="myproject",
)


class MockTransport(httpx.AsyncBaseTransport):
    """Programmable mock transport that routes by URL prefix."""

    def __init__(self, routes: dict) -> None:
        self._routes = routes  # (method, url_substring) -> (status, body)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        for (method, path), (status, body) in self._routes.items():
            if request.method == method and path in str(request.url):
                return httpx.Response(status, json=body)
        return httpx.Response(500, json={"error": {"message": "unmocked route"}})


@pytest.mark.asyncio
async def test_register_saga_happy_path():
    registration_id = str(uuid.uuid4())
    metadata_id = str(uuid.uuid4())
    digest = "sha256:abc123"

    routes = {
        ("POST", "/validate"): (200, {"valid": True}),
        ("POST", "/ingest"): (201, {"metadata_id": metadata_id}),
        ("POST", "/import"): (201, {"digest": digest, "harbor_url": "https://harbor/proj/img"}),
        ("PATCH", "/internal"): (200, {"status": "linked"}),
    }

    with patch("saga.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_cls.return_value.__aenter__.return_value = mock_client

        def make_response(status, body):
            r = AsyncMock()
            r.status_code = status
            r.json.return_value = body
            return r

        call_log = []

        async def post(url, **kwargs):
            call_log.append(("POST", url))
            if "/validate" in url:
                return make_response(200, {"valid": True})
            if "/ingest" in url:
                return make_response(201, {"metadata_id": metadata_id})
            if "/import" in url:
                return make_response(201, {"digest": digest, "harbor_url": "https://harbor/x"})
            return make_response(500, {})

        async def patch(url, **kwargs):
            return make_response(200, {"status": "linked"})

        mock_client.post = post
        mock_client.patch = patch

        from saga import RegistrationSaga
        saga = RegistrationSaga()
        result = await saga.register(GOOD_REQ)

    assert result["metadata_id"] == metadata_id
    assert result["artifact_digest"] == digest


@pytest.mark.asyncio
async def test_register_saga_artifact_failure_rolls_back_metadata():
    metadata_id = str(uuid.uuid4())
    compensation_called = []

    async def post(url, **kwargs):
        r = AsyncMock()
        if "/validate" in url:
            r.status_code = 200
            r.json.return_value = {"valid": True}
        elif "/ingest" in url:
            r.status_code = 201
            r.json.return_value = {"metadata_id": metadata_id}
        elif "/import" in url:
            r.status_code = 502
            r.json.return_value = {"error": {"message": "Harbor unreachable"}}
        return r

    async def delete(url, **kwargs):
        compensation_called.append(url)
        r = AsyncMock()
        r.status_code = 204
        return r

    with patch("saga.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_cls.return_value.__aenter__.return_value = mock_client
        mock_client.post = post
        mock_client.delete = delete

        from saga import RegistrationSaga, ServiceError
        saga = RegistrationSaga()
        with pytest.raises(ServiceError) as exc_info:
            await saga.register(GOOD_REQ)

    assert exc_info.value.service == "artifact-service"
    assert any("internal" in url and metadata_id in url for url in compensation_called)
