from __future__ import annotations

import pytest

import helpers


@pytest.fixture
def cfg_path(tmp_path):
    return helpers.write_config(tmp_path / "cal")


@pytest.fixture
def cfg(cfg_path):
    from calgen.config import load_config
    return load_config(cfg_path)


class FakeFaceEngine:
    """Stands in for the insightface engine: finds no faces, loads nothing."""
    def __init__(self, *a, **k):
        pass

    def faces(self, im):
        return []


@pytest.fixture
def no_face_model(monkeypatch):
    import calgen.scanner
    monkeypatch.setattr(calgen.scanner, "FaceEngine", FakeFaceEngine)
    return FakeFaceEngine
