"""Unit tests for artifact-service — no Harbor required.

Run in isolation to avoid sys.modules collisions with other service tests.
"""
import importlib.util, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SVCDIR = os.path.join(ROOT, "artifact-service")


def _load_module(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# Load artifact-service modules under unique names so they don't shadow
# metadata-service modules that may already be in sys.modules.
# Also add SVCDIR to sys.path so transitive imports (harbor_client, store) resolve.
if SVCDIR not in sys.path:
    sys.path.insert(0, SVCDIR)

_models = _load_module("artifact_models", os.path.join(SVCDIR, "models.py"))
# Alias so artifact-service/service.py's `from models import ...` resolves correctly
sys.modules["models"] = _models
_harbor = _load_module("harbor_client", os.path.join(SVCDIR, "harbor_client.py"))
_store = _load_module("store", os.path.join(SVCDIR, "store.py"))
_svc = _load_module("artifact_service", os.path.join(SVCDIR, "service.py"))

ArtifactType = _models.ArtifactType
validate_reference = _svc.validate_reference


def test_valid_docker_reference():
    assert validate_reference("myimage:1.0.0", ArtifactType.docker) == []


def test_docker_reference_missing_tag():
    errors = validate_reference("myimage", ArtifactType.docker)
    assert any("tag" in e for e in errors)


def test_empty_reference():
    errors = validate_reference("", ArtifactType.docker)
    assert errors


def test_helm_reference_no_tag_required():
    assert validate_reference("oci://registry.example.com/charts/mychart", ArtifactType.helm) == []
