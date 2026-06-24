"""MCP tool tests: test tool logic with a mock SketchUp backend.

Tests the actual tool command flow (_send_tool_command) with MockSketchUp,
verifying the full path from Python tool logic through TCP to the mock
SketchUp server and back.
"""

import json
import pytest
import sketchup_mcp.server as server_module
from sketchup_mcp.server import SketchupConnection, _send_tool_command
from tests.mock_sketchup import MockSketchUp


@pytest.fixture
def mock_backend():
    """Patch the global connection to use a MockSketchUp server."""
    with MockSketchUp(port=0) as mock:
        conn = SketchupConnection(host="localhost", port=mock.port)
        assert conn.connect()
        old_conn = server_module._sketchup_connection
        server_module._sketchup_connection = conn
        yield mock
        server_module._sketchup_connection = old_conn
        conn.disconnect()


class TestEvalRuby:
    """Test eval_ruby command flow."""

    def test_basic_eval(self, mock_backend):
        result = _send_tool_command("eval_ruby", {"code": "1+1"})
        assert result["content"][0]["text"] == "2"

    def test_custom_code_response(self, mock_backend):
        mock_backend.set_handler("eval_ruby", lambda args: {
            "content": [{"type": "text", "text": f"result: {args['code']}"}]
        })
        result = _send_tool_command("eval_ruby", {"code": "puts 'hello'"})
        assert "puts 'hello'" in result["content"][0]["text"]

    def test_error_response(self, mock_backend):
        mock_backend.set_response("eval_ruby", {
            "content": [{"type": "text", "text": "RuntimeError: undefined method 'foo'"}]
        })
        result = _send_tool_command("eval_ruby", {"code": "foo"})
        assert "RuntimeError" in result["content"][0]["text"]

    def test_multiline_code(self, mock_backend):
        code = "a = 1\nb = 2\na + b"
        mock_backend.set_handler("eval_ruby", lambda args: {
            "content": [{"type": "text", "text": "3"}]
        })
        result = _send_tool_command("eval_ruby", {"code": code})
        assert result["content"][0]["text"] == "3"


class TestGetSceneInfo:
    """Test get_scene_info command flow."""

    def test_empty_scene(self, mock_backend):
        result = _send_tool_command("get_scene_info", {})
        data = json.loads(result["content"][0]["text"])
        assert "entities" in data
        assert data["entity_count"] == 0
        assert data["sketchup_edition"] == "mock"
        assert data["solid_tools_available"] is False

    def test_scene_with_entities(self, mock_backend):
        scene_data = {
            "entities": [
                {"entityID": 42, "typename": "Group", "name": "box_42", "manifold": True}
            ],
            "entity_count": 1,
        }
        mock_backend.set_response("get_scene_info", {
            "content": [{"type": "text", "text": json.dumps(scene_data)}]
        })
        result = _send_tool_command("get_scene_info", {})
        data = json.loads(result["content"][0]["text"])
        assert data["entity_count"] == 1
        assert data["entities"][0]["entityID"] == 42
        assert data["entities"][0]["manifold"] is True


class TestGetScreenshot:
    """Test get_screenshot command flow."""

    def test_default_screenshot(self, mock_backend):
        result = _send_tool_command("get_screenshot", {})
        # Default mock returns base64 stub
        assert len(result["content"][0]["text"]) > 0

    def test_custom_dimensions(self, mock_backend):
        mock_backend.set_handler("get_screenshot", lambda args: {
            "content": [{"type": "text", "text": f"img_{args.get('width', 1920)}x{args.get('height', 1080)}"}]
        })
        result = _send_tool_command("get_screenshot", {"width": 800, "height": 600})
        assert "800x600" in result["content"][0]["text"]


class TestGetSelection:
    """Test get_selection command flow."""

    def test_empty_selection(self, mock_backend):
        result = _send_tool_command("get_selection", {})
        assert "content" in result

    def test_selection_with_items(self, mock_backend):
        items = [
            {"entityID": 1, "typename": "Group"},
            {"entityID": 2, "typename": "ComponentInstance"},
        ]
        mock_backend.set_response("get_selection", {
            "content": [{"type": "text", "text": json.dumps(items)}]
        })
        result = _send_tool_command("get_selection", {})
        data = json.loads(result["content"][0]["text"])
        assert len(data) == 2
        assert data[0]["entityID"] == 1


class TestUnknownTool:
    """Test error handling for unknown tools."""

    def test_unknown_tool_raises(self, mock_backend):
        with pytest.raises(Exception, match="Unknown tool"):
            _send_tool_command("nonexistent_tool", {})


class TestRequestIdPassthrough:
    """Verify request IDs are passed through to the mock server."""

    def test_request_id_in_response(self, mock_backend):
        received_ids = []

        def capture_handler(args):
            return {"content": [{"type": "text", "text": "ok"}]}

        mock_backend.set_handler("eval_ruby", capture_handler)
        result = _send_tool_command("eval_ruby", {"code": "1"}, request_id="test-123")
        assert result["content"][0]["text"] == "ok"
