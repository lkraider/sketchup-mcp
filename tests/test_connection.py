"""Connection tests: connect, disconnect, send/receive, error handling."""

import json
import pytest
from sketchup_mcp.server import SketchupConnection
from tests.mock_sketchup import MockSketchUp


class TestConnection:
    """Test SketchupConnection against MockSketchUp."""

    def test_connect_and_disconnect(self, mock_sketchup, connection):
        assert connection.sock is not None
        connection.disconnect()
        assert connection.sock is None

    def test_connect_refused(self):
        conn = SketchupConnection(host="localhost", port=1)
        assert conn.connect() is False
        assert conn.sock is None

    def test_send_eval_ruby(self, mock_sketchup, connection):
        result = connection.send_command(
            "tools/call",
            {"name": "eval_ruby", "arguments": {"code": "1+1"}},
            request_id=1,
        )
        assert "content" in result
        assert result["content"][0]["text"] == "2"

    def test_send_get_scene_info(self, mock_sketchup, connection):
        result = connection.send_command(
            "tools/call",
            {"name": "get_scene_info", "arguments": {}},
            request_id=2,
        )
        assert "content" in result
        data = json.loads(result["content"][0]["text"])
        assert "entities" in data

    def test_send_unknown_tool(self, mock_sketchup, connection):
        with pytest.raises(Exception, match="Unknown tool"):
            connection.send_command(
                "tools/call",
                {"name": "nonexistent_tool", "arguments": {}},
                request_id=3,
            )

    def test_custom_handler(self, mock_sketchup, connection):
        mock_sketchup.set_handler("eval_ruby", lambda args: {
            "content": [{"type": "text", "text": f"echo: {args.get('code', '')}"}]
        })
        result = connection.send_command(
            "tools/call",
            {"name": "eval_ruby", "arguments": {"code": "hello"}},
            request_id=4,
        )
        assert result["content"][0]["text"] == "echo: hello"

    def test_reconnect_after_disconnect(self, mock_sketchup):
        conn = SketchupConnection(host="localhost", port=mock_sketchup.port)
        assert conn.connect()
        conn.disconnect()
        assert conn.sock is None
        # Reconnect
        assert conn.connect()
        result = conn.send_command(
            "tools/call",
            {"name": "eval_ruby", "arguments": {"code": "2+2"}},
            request_id=5,
        )
        assert "content" in result
        conn.disconnect()

    def test_buffer_cleared_on_disconnect(self, mock_sketchup, connection):
        connection._recv_buffer = b"leftover data"
        connection.disconnect()
        assert connection._recv_buffer == b""

    def test_idempotent_connect(self, mock_sketchup, connection):
        """Calling connect() when already connected returns True without reconnecting."""
        original_sock = connection.sock
        assert connection.connect() is True
        assert connection.sock is original_sock
