"""Integration tests requiring a running SketchUp instance.

Run with: uv run pytest tests/test_integration.py -m integration -v

Prerequisites:
  1. SketchUp is open
  2. The SketchUp MCP extension is loaded (Extensions > SketchUp MCP > Start Server)
  3. The extension is listening on localhost:9876

These tests create and delete geometry in the active model. Run in an
empty model or one you don't mind modifying.
"""

import json
import pytest

from sketchup_mcp.server import SketchupConnection, _send_tool_command
import sketchup_mcp.server as server_module


pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def live_connection():
    """Connect to a real SketchUp instance on localhost:9876."""
    conn = SketchupConnection(host="localhost", port=9876)
    if not conn.connect():
        pytest.skip("SketchUp is not running on localhost:9876")
    old = server_module._sketchup_connection
    server_module._sketchup_connection = conn
    yield conn
    server_module._sketchup_connection = old
    conn.disconnect()


class TestLiveConnection:
    """Verify basic connectivity to SketchUp."""

    def test_connect(self, live_connection):
        assert live_connection.sock is not None

    def test_eval_ruby_simple(self, live_connection):
        result = _send_tool_command("eval_ruby", {"code": "1 + 1"})
        text = result["content"][0]["text"]
        assert text.strip() == "2"

    def test_eval_ruby_sketchup_version(self, live_connection):
        result = _send_tool_command("eval_ruby", {"code": "Sketchup.version"})
        text = result["content"][0]["text"]
        # Should be a version string like "24.0.553"
        assert "." in text


class TestLiveSceneInfo:
    """Test get_scene_info against a real SketchUp model."""

    def test_get_scene_info(self, live_connection):
        result = _send_tool_command("get_scene_info", {})
        text = result["content"][0]["text"]
        data = json.loads(text)
        assert "entities" in data or "entity_count" in data
        assert "sketchup_edition" in data
        assert "solid_tools_available" in data


class TestLiveGeometry:
    """Create and verify geometry in SketchUp."""

    def test_create_and_delete_box(self, live_connection):
        # Create a box
        create_code = """
model = Sketchup.active_model
model.start_operation('Test Box', true)
g = model.active_entities.add_group
f = g.entities.add_face([0,0,0],[10,0,0],[10,10,0],[0,10,0])
f.pushpull(5)
g.name = 'test_integration_box'
id = g.entityID
model.commit_operation
id
"""
        result = _send_tool_command("eval_ruby", {"code": create_code})
        entity_id = result["content"][0]["text"].strip()
        assert entity_id.isdigit(), f"Expected integer entityID, got: {entity_id}"

        # Verify it exists in scene
        scene = _send_tool_command("get_scene_info", {})
        scene_text = scene["content"][0]["text"]
        assert "test_integration_box" in scene_text

        # Clean up — delete the box
        delete_code = f"""
model = Sketchup.active_model
entity = model.find_entity_by_id({entity_id})
if entity
  model.start_operation('Delete Test Box', true)
  entity.erase!
  model.commit_operation
  'deleted'
else
  'not found'
end
"""
        result = _send_tool_command("eval_ruby", {"code": delete_code})
        assert "deleted" in result["content"][0]["text"]

    def test_undo_operation(self, live_connection):
        # Create something, then undo
        code = """
model = Sketchup.active_model
model.start_operation('Undo Test', true)
g = model.active_entities.add_group
g.entities.add_face([0,0,0],[5,0,0],[5,5,0],[0,5,0])
g.name = 'test_undo_target'
model.commit_operation
'created'
"""
        result = _send_tool_command("eval_ruby", {"code": code})
        assert "created" in result["content"][0]["text"]

        # Undo
        undo_result = _send_tool_command("eval_ruby", {"code": "Sketchup.undo; 'undone'"})
        assert "undone" in undo_result["content"][0]["text"]


class TestLiveScreenshot:
    """Test screenshot capture from a real SketchUp instance."""

    def test_get_screenshot(self, live_connection):
        result = _send_tool_command("get_screenshot", {"width": 640, "height": 480})
        text = result["content"][0]["text"]
        # Should be base64-encoded PNG data (starts with iVBOR for PNG)
        assert len(text) > 100, "Screenshot data seems too small"


class TestLiveSelection:
    """Test selection queries against a real SketchUp instance."""

    def test_get_selection(self, live_connection):
        # Clear selection first
        _send_tool_command("eval_ruby", {"code": "Sketchup.active_model.selection.clear; 'cleared'"})
        result = _send_tool_command("get_selection", {})
        text = result["content"][0]["text"]
        # Empty selection should return empty array or similar
        assert text is not None
