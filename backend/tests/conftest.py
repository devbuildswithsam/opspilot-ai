"""Shared pytest fixtures.

A fixture is a helper pytest passes into any test that names it as a
parameter. Here, `client` gives each test a fresh app it can send requests to,
without starting a real server.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as test_client:
        yield test_client
