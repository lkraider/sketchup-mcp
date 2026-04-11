"""Shared pytest fixtures for sketchup-mcp tests."""

import pytest
from tests.mock_sketchup import MockSketchUp
from sketchup_mcp.server import SketchupConnection


@pytest.fixture
def mock_sketchup():
    """Provide a running MockSketchUp server, cleaned up after test."""
    with MockSketchUp(port=0) as mock:
        yield mock


@pytest.fixture
def connection(mock_sketchup):
    """Provide a connected SketchupConnection to the mock server."""
    conn = SketchupConnection(host="localhost", port=mock_sketchup.port)
    assert conn.connect()
    yield conn
    conn.disconnect()
