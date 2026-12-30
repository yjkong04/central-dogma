import pytest

import api.config


@pytest.fixture(autouse=True)
def fresh_settings():
    """Settings are cached, so a test that changes them would leak into later tests."""
    yield
    # Looked up each time: test_aurora_wiring reloads the module, which replaces the function.
    api.config.get_settings.cache_clear()
