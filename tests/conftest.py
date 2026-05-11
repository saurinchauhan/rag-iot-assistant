import os

# Set before any backend imports so Settings() can construct without a .env
os.environ.setdefault("OPENAI_API_KEY", "sk-test-placeholder")

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.logging import configure_logging
from backend.api.main import app

# Configure structlog once for the entire test session so modules that call
# log.info() don't hit the default processors (which expect a stdlib Logger).
configure_logging("WARNING")


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
