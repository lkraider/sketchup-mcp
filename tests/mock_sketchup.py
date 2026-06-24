"""Mock SketchUp TCP server for testing.

Simulates the SketchUp extension's TCP socket server, responding to
JSON-RPC tool calls with canned responses. Used by tests that need
a real TCP connection without a running SketchUp instance.
"""

import json
import socket
import threading
from typing import Any, Callable, Dict, Optional


class MockSketchUp:
    """A fake SketchUp TCP server that responds to JSON-RPC requests.

    Usage:
        with MockSketchUp(port=0) as mock:
            # mock.port is the actual bound port
            conn = SketchupConnection("localhost", mock.port)
            conn.connect()
            result = conn.send_command("tools/call", {"name": "eval_ruby", "arguments": {"code": "1+1"}})
    """

    def __init__(self, port: int = 0):
        self._port = port
        self._server_sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._handlers: Dict[str, Callable] = {}
        self._default_responses: Dict[str, Any] = {
            "eval_ruby": {
                "content": [{"type": "text", "text": "2"}]
            },
            "get_scene_info": {
                "content": [{"type": "text", "text": json.dumps({
                    "sketchup_edition": "mock",
                    "solid_tools_available": False,
                    "entities": [],
                    "entity_count": 0,
                })}]
            },
            "get_screenshot": {
                "content": [{"type": "text", "text": "iVBORw0KGgo="}]
            },
            "get_selection": {
                "content": [{"type": "text", "text": "[]"}]
            },
        }

    @property
    def port(self) -> int:
        return self._port

    def set_response(self, tool_name: str, response: Any):
        """Set a canned response for a specific tool."""
        self._default_responses[tool_name] = response

    def set_handler(self, tool_name: str, handler: Callable):
        """Set a custom handler function for a tool. Receives (arguments) -> response."""
        self._handlers[tool_name] = handler

    def _handle_request(self, request: dict) -> dict:
        """Process a JSON-RPC request and return a response."""
        req_id = request.get("id")
        params = request.get("params", {})
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})

        # Check for custom handler first
        if tool_name in self._handlers:
            result = self._handlers[tool_name](arguments)
            return {"jsonrpc": "2.0", "id": req_id, "result": result}

        # Use canned response
        if tool_name in self._default_responses:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": self._default_responses[tool_name],
            }

        # Unknown tool
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
        }

    def _serve_client(self, client: socket.socket):
        """Handle a single client connection."""
        buffer = b""
        try:
            while self._running:
                client.settimeout(1.0)
                try:
                    data = client.recv(65536)
                except socket.timeout:
                    continue
                if not data:
                    break
                buffer += data

                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    try:
                        request = json.loads(line.decode("utf-8"))
                        response = self._handle_request(request)
                        response_bytes = json.dumps(response).encode("utf-8") + b"\n"
                        client.sendall(response_bytes)
                    except json.JSONDecodeError:
                        error_resp = {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32700, "message": "Parse error"},
                        }
                        client.sendall(json.dumps(error_resp).encode("utf-8") + b"\n")
        except (ConnectionResetError, BrokenPipeError, OSError):
            pass
        finally:
            try:
                client.close()
            except OSError:
                pass

    def _run(self):
        """Main server loop."""
        self._server_sock.settimeout(1.0)
        while self._running:
            try:
                client, _ = self._server_sock.accept()
                # Handle one client at a time (sufficient for tests)
                threading.Thread(target=self._serve_client, args=(client,), daemon=True).start()
            except socket.timeout:
                continue
            except OSError:
                break

    def start(self):
        """Start the mock server."""
        self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_sock.bind(("localhost", self._port))
        self._server_sock.listen(1)
        self._port = self._server_sock.getsockname()[1]
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the mock server."""
        self._running = False
        if self._server_sock:
            try:
                self._server_sock.close()
            except OSError:
                pass
        if self._thread:
            self._thread.join(timeout=5)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *args):
        self.stop()
