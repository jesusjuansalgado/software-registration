"""Unit tests for metadata-service — no DB required."""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../metadata-service")))

import pytest
from service import validate_metadata
from models import SoftwareMetadata


def meta(**kwargs) -> SoftwareMetadata:
    defaults = dict(name="my-app", version="1.2.3")
    defaults.update(kwargs)
    return SoftwareMetadata(**defaults)


def test_valid_metadata():
    assert validate_metadata(meta()) == []


def test_name_too_short():
    errors = validate_metadata(meta(name="x"))
    assert any("name" in e for e in errors)


def test_invalid_semver():
    errors = validate_metadata(meta(version="not-a-version"))
    assert any("version" in e for e in errors)


def test_vendor_too_long():
    errors = validate_metadata(meta(vendor="x" * 201))
    assert any("vendor" in e for e in errors)


def test_prerelease_semver_ok():
    assert validate_metadata(meta(version="2.0.0-alpha.1")) == []
