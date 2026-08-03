from __future__ import annotations

import pytest

from magent.config import get_settings


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    """`get_settings` is `lru_cache`d for production efficiency, but tests
    that set env vars via `monkeypatch` need a fresh read each time."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def tmp_chroma_dir(tmp_path):
    return str(tmp_path / "chroma")
