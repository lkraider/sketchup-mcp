from mcp.server.fastmcp import FastMCP, Context
from mcp.server.fastmcp.server import ToolAnnotations
import socket
import json
import asyncio
import anyio
import logging
from pathlib import Path
from dataclasses import dataclass, field
from contextlib import asynccontextmanager
from typing import AsyncIterator, Dict, Any, List, Annotated
from pydantic import Field

# Configure logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("SketchupMCPServer")

try:
    from importlib.metadata import version as pkg_version
    __version__ = pkg_version("sketchup-mcp")
except Exception:
    __version__ = "0.1.17"

logger.info(f"SketchupMCP Server version {__version__} starting up")


@dataclass
class SketchupConnection:
    host: str
    port: int
    sock: socket.socket = None
    _recv_buffer: bytes = field(default=b"", repr=False)

    def connect(self) -> bool:
        """Connect to the SketchUp extension socket server."""
        if self.sock:
            return True

        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.connect((self.host, self.port))
            self._recv_buffer = b""
            logger.info(f"Connected to SketchUp at {self.host}:{self.port}")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to SketchUp: {e}")
            self.sock = None
            return False

    def disconnect(self):
        """Disconnect from the SketchUp extension."""
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            finally:
                self.sock = None
                self._recv_buffer = b""

    def receive_message(self) -> dict:
        """Receive one complete NDJSON message (newline-delimited JSON)."""
        self.sock.settimeout(30.0)
        while b"\n" not in self._recv_buffer:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("Connection closed by SketchUp")
            self._recv_buffer += chunk

        line, self._recv_buffer = self._recv_buffer.split(b"\n", 1)
        return json.loads(line.decode("utf-8"))

    def send_command(self, method: str, params: Dict[str, Any] = None, request_id: Any = None) -> Dict[str, Any]:
        """Send a JSON-RPC request to SketchUp and return the response."""
        if not self.sock and not self.connect():
            raise ConnectionError("Not connected to SketchUp")

        # Build JSON-RPC request
        if method == "tools/call" and params and "name" in params:
            request = {
                "jsonrpc": "2.0",
                "method": method,
                "params": params,
                "id": request_id
            }
        else:
            request = {
                "jsonrpc": "2.0",
                "method": "tools/call",
                "params": {
                    "name": method,
                    "arguments": params or {}
                },
                "id": request_id
            }

        max_retries = 1
        for attempt in range(max_retries + 1):
            try:
                request_bytes = json.dumps(request).encode("utf-8") + b"\n"
                self.sock.sendall(request_bytes)

                response = self.receive_message()

                if "error" in response:
                    error = response["error"]
                    raise Exception(error.get("message", "Unknown error from SketchUp"))

                return response.get("result", {})

            except (socket.timeout, ConnectionError, BrokenPipeError, ConnectionResetError, OSError) as e:
                logger.warning(f"Connection error (attempt {attempt + 1}/{max_retries + 1}): {e}")
                self.disconnect()
                if attempt < max_retries:
                    if not self.connect():
                        raise ConnectionError("Failed to reconnect to SketchUp")
                else:
                    raise ConnectionError(f"Connection to SketchUp lost after {max_retries + 1} attempts: {e}")

            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON response from SketchUp: {e}")
                raise Exception(f"Invalid response from SketchUp: {e}")


# Global connection management
_sketchup_connection = None


def get_sketchup_connection():
    """Get or create a persistent SketchUp connection."""
    global _sketchup_connection

    if _sketchup_connection is not None and _sketchup_connection.sock is not None:
        return _sketchup_connection

    _sketchup_connection = SketchupConnection(host="localhost", port=9876)
    if not _sketchup_connection.connect():
        _sketchup_connection = None
        raise Exception("Could not connect to SketchUp. Make sure the SketchUp extension is running.")
    return _sketchup_connection


def _send_tool_command(tool_name: str, arguments: dict, request_id: Any = None) -> dict:
    """Blocking helper: send a tool command to SketchUp and return result."""
    sketchup = get_sketchup_connection()
    return sketchup.send_command(
        method="tools/call",
        params={"name": tool_name, "arguments": arguments},
        request_id=request_id,
    )


@asynccontextmanager
async def server_lifespan(server: FastMCP) -> AsyncIterator[Dict[str, Any]]:
    """Manage server startup and shutdown lifecycle."""
    try:
        logger.info("SketchupMCP server starting up")
        try:
            get_sketchup_connection()
            logger.info("Successfully connected to SketchUp on startup")
        except Exception as e:
            logger.warning(f"Could not connect to SketchUp on startup: {e}")
            logger.warning("Make sure the SketchUp extension is running")
        yield {}
    finally:
        global _sketchup_connection
        if _sketchup_connection:
            logger.info("Disconnecting from SketchUp")
            _sketchup_connection.disconnect()
            _sketchup_connection = None
        logger.info("SketchupMCP server shut down")


# Create MCP server
mcp = FastMCP(
    "SketchupMCP",
    instructions=(
        "You control SketchUp through Ruby code execution. "
        "SketchUp uses inches as default units. "
        "Coordinate system: X=red (right), Y=green (into screen), Z=blue (up). "
        "Always wrap geometry changes in model.start_operation('name', true) / model.commit_operation. "
        "Use get_scene_info to see what's in the model. Use get_screenshot to visually verify your work. "
        "Break complex models into steps, verifying each step before proceeding. "
        "Return entityID values from eval_ruby to reference created geometry in subsequent calls."
    ),
    lifespan=server_lifespan,
)


# --- Core Tools (4 tools) ---

@mcp.tool(annotations=ToolAnnotations(destructiveHint=True))
async def eval_ruby(
    ctx: Context,
    code: Annotated[str, Field(
        description=(
            "Ruby code to execute in SketchUp's Ruby console. "
            "Has full access to the SketchUp Ruby API. "
            "The return value of the last expression becomes the result.\n\n"
            "## Essential API patterns:\n"
            "- model = Sketchup.active_model\n"
            "- entities = model.active_entities\n"
            "- Wrap changes: model.start_operation('name', true) ... model.commit_operation\n"
            "- Create group: group = entities.add_group\n"
            "- Create face: face = group.entities.add_face([0,0,0], [w,0,0], [w,d,0], [0,d,0])\n"
            "- Extrude: face.pushpull(height)\n"
            "- Position (absolute): group.transformation = Geom::Transformation.new([x,y,z])\n"
            "- Rotate: Geom::Transformation.rotation(center_pt, axis_vector, angle_radians)\n"
            "- Material: face.material = 'Red' or Sketchup::Color.new(r,g,b)\n"
            "- Find entity: model.find_entity_by_id(integer_id)\n"
            "- Boolean subtract: solid_group.subtract(other_solid_group) — both must be manifold\n"
            "- Boolean union: solid_group.union(other_solid_group)\n"
            "- Check solid: group.manifold?\n"
            "- Units are inches. Convert: 10.mm, 2.5.cm, 1.m, 3.feet\n"
            "- Selection: model.selection.to_a\n"
            "- Delete: entity.erase!\n\n"
            "Return entity IDs (group.entityID) to reference geometry in subsequent calls. "
            "Always use .to_f on Length values before including in JSON strings."
        )
    )]
) -> str:
    """Execute Ruby code in SketchUp. This is the primary tool for all modeling operations —
    creating geometry, modifying objects, applying materials, managing components, and any
    other SketchUp operation. Use get_scene_info first to understand what's in the model."""
    try:
        logger.info(f"eval_ruby called with code length: {len(code)}")

        def _blocking():
            return _send_tool_command("eval_ruby", {"code": code}, ctx.request_id)

        result = await anyio.to_thread.run_sync(_blocking)

        # Parse response — preserve actual return value
        if isinstance(result.get("content"), list) and result["content"]:
            text = result["content"][0].get("text", "")
        else:
            text = result.get("result", str(result))

        return json.dumps({"success": True, "result": text})
    except Exception as e:
        logger.error(f"Error in eval_ruby: {e}")
        return json.dumps({"success": False, "error": str(e)})


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def get_scene_info(ctx: Context) -> str:
    """Get complete information about all entities in the current SketchUp scene.
    Returns entity IDs, types, names, positions, dimensions, materials, and whether
    entities are solid. Call this to understand what's in the model before making changes."""
    try:
        def _blocking():
            return _send_tool_command("get_scene_info", {}, ctx.request_id)

        result = await anyio.to_thread.run_sync(_blocking)

        if isinstance(result.get("content"), list) and result["content"]:
            text = result["content"][0].get("text", "")
        else:
            text = result.get("result", str(result))

        return json.dumps({"success": True, "result": text})
    except Exception as e:
        logger.error(f"Error in get_scene_info: {e}")
        return json.dumps({"success": False, "error": str(e)})


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def get_screenshot(
    ctx: Context,
    width: Annotated[int, Field(description="Image width in pixels")] = 1920,
    height: Annotated[int, Field(description="Image height in pixels")] = 1080,
) -> str:
    """Capture the current SketchUp viewport as a PNG screenshot.
    Returns base64-encoded image data. Use this to visually verify your work
    after making changes with eval_ruby."""
    try:
        def _blocking():
            return _send_tool_command(
                "get_screenshot",
                {"width": width, "height": height},
                ctx.request_id,
            )

        result = await anyio.to_thread.run_sync(_blocking)

        if isinstance(result.get("content"), list) and result["content"]:
            text = result["content"][0].get("text", "")
        else:
            text = result.get("result", str(result))

        return json.dumps({"success": True, "result": text, "format": "png"})
    except Exception as e:
        logger.error(f"Error in get_screenshot: {e}")
        return json.dumps({"success": False, "error": str(e)})


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def get_selection(ctx: Context) -> str:
    """Get currently selected entities in SketchUp with their IDs and types.
    Use this for quick selection checks. For full scene details, use get_scene_info instead."""
    try:
        def _blocking():
            return _send_tool_command("get_selection", {}, ctx.request_id)

        result = await anyio.to_thread.run_sync(_blocking)
        return json.dumps(result)
    except Exception as e:
        logger.error(f"Error getting selection: {e}")
        return json.dumps({"success": False, "error": str(e)})


# --- MCP Resources ---

API_REFERENCE = """\
# SketchUp Ruby API Quick Reference

## Model & Entities
- `model = Sketchup.active_model`
- `entities = model.active_entities`
- `model.find_entity_by_id(integer_id)` — find entity by ID
- `model.selection` — current selection (Array-like)

## Operations (always wrap geometry changes)
```ruby
model.start_operation('Name', true)
# ... geometry changes ...
model.commit_operation
```
Use `model.abort_operation` in rescue blocks.

## Groups & Components
- `group = entities.add_group` — create empty group
- `group.entities.add_face(pt1, pt2, pt3, pt4)` — add face to group
- `face.pushpull(distance)` — extrude face
- `group.copy` — duplicate group
- `group.explode` — explode group into loose geometry
- `group.manifold?` — check if group is a solid
- `group.entityID` — unique integer ID (use to reference later)

## Transformations
- `group.transformation = Geom::Transformation.new([x,y,z])` — set absolute position
- `group.transform!(transformation)` — apply relative transform
- `Geom::Transformation.rotation(center, axis, angle_radians)` — rotation
- `Geom::Transformation.scaling(factor)` — uniform scale
- `Geom::Transformation.scaling(xscale, yscale, zscale)` — non-uniform scale

## Boolean Operations (both groups must be manifold/solid)
- `group.subtract(other_group)` — subtract
- `group.union(other_group)` — union
- `group.intersect(other_group)` — intersect
- `group.trim(other_group)` — trim
- `group.split(other_group)` — split

## Materials
- `face.material = 'Red'` — named color
- `face.material = Sketchup::Color.new(r, g, b)` — RGB
- `face.material = Sketchup::Color.new(r, g, b, a)` — RGBA
- `model.materials.add('name')` — create named material

## Units
SketchUp uses **inches** internally. Convert with:
- `10.mm` → millimeters to inches
- `2.5.cm` → centimeters to inches
- `1.m` → meters to inches
- `3.feet` → feet to inches

## Coordinate System
- **X** (red) = right
- **Y** (green) = into screen (depth)
- **Z** (blue) = up (height)

## Geometry Helpers
- `Geom::Point3d.new(x, y, z)`
- `Geom::Vector3d.new(x, y, z)`
- `entities.add_line(pt1, pt2)` — add edge
- `entities.add_circle(center, normal, radius, segments)` — add circle edges
- `entities.add_arc(center, xaxis, normal, radius, start_angle, end_angle)` — add arc

## Scene & View
- `model.pages` — scenes/pages collection
- `view = model.active_view`
- `view.zoom_extents` — zoom to fit all
- `camera = view.camera`
- `camera.set(eye, target, up)` — position camera

## Layers/Tags
- `model.layers` — layers collection
- `model.layers.add('name')` — create layer
- `entity.layer = model.layers['name']` — assign layer

## Common Patterns
```ruby
# Create a box at position
model.start_operation('Create Box', true)
g = model.active_entities.add_group
f = g.entities.add_face([0,0,0],[w,0,0],[w,d,0],[0,d,0])
f.pushpull(h)
g.transformation = Geom::Transformation.new([x,y,z])
id = g.entityID
model.commit_operation
id  # return ID for later reference
```

## Important Notes
- Always call `.to_f` on Length values before putting them in JSON
- Entity IDs are integers — return them to reference geometry later
- Check `manifold?` before boolean operations
- Nested groups: access inner geometry via `group.entities`
"""


@mcp.resource("sketchup://api-reference", name="api_reference",
              description="SketchUp Ruby API quick reference — essential methods, patterns, and conventions",
              mime_type="text/markdown")
def sketchup_api_reference() -> str:
    """Static API reference for the SketchUp Ruby API."""
    return API_REFERENCE


@mcp.resource("sketchup://scene", name="scene",
              description="Live scene information — all entities with IDs, types, positions, dimensions, materials",
              mime_type="application/json")
async def sketchup_scene() -> str:
    """Fetch live scene info from SketchUp."""
    try:
        def _blocking():
            return _send_tool_command("get_scene_info", {})

        result = await anyio.to_thread.run_sync(_blocking)

        if isinstance(result.get("content"), list) and result["content"]:
            text = result["content"][0].get("text", "")
        else:
            text = result.get("result", str(result))

        return text
    except Exception as e:
        return json.dumps({"error": str(e)})


# Skills resource — reads .rb files from the skills directory when it exists
_SKILLS_DIR = Path(__file__).parent / "skills"


@mcp.resource("skills://list", name="skills_list",
              description="List available SketchUp modeling skills (reusable Ruby code recipes)",
              mime_type="application/json")
def skills_list() -> str:
    """List all available skill files."""
    if not _SKILLS_DIR.is_dir():
        return json.dumps({"skills": [], "note": "Skills directory not yet created. Use eval_ruby directly."})

    skills = []
    for rb_file in sorted(_SKILLS_DIR.rglob("*.rb")):
        rel = rb_file.relative_to(_SKILLS_DIR)
        # Category is parent dir name, skill name is stem
        category = str(rel.parent) if str(rel.parent) != "." else "general"
        skills.append({
            "name": rb_file.stem,
            "category": category,
            "path": str(rel),
        })
    return json.dumps({"skills": skills})


@mcp.resource("skills://{skill_path}", name="skill",
              description="Get the Ruby code for a specific skill by path (e.g. 'primitives/box')",
              mime_type="text/x-ruby")
def skill_detail(skill_path: str) -> str:
    """Read a specific skill file."""
    # Sanitize path to prevent directory traversal
    clean = Path(skill_path)
    if ".." in clean.parts:
        return "# Error: invalid skill path"

    # Try with .rb extension
    target = _SKILLS_DIR / f"{clean}.rb"
    if target.is_file() and target.is_relative_to(_SKILLS_DIR):
        return target.read_text(encoding="utf-8")

    # Try exact path
    target = _SKILLS_DIR / clean
    if target.is_file() and target.is_relative_to(_SKILLS_DIR):
        return target.read_text(encoding="utf-8")

    available = []
    if _SKILLS_DIR.is_dir():
        available = [str(f.relative_to(_SKILLS_DIR)) for f in _SKILLS_DIR.rglob("*.rb")]
    return f"# Skill '{skill_path}' not found.\n# Available: {', '.join(available) or 'none (skills dir empty)'}"


def main():
    mcp.run()


if __name__ == "__main__":
    main()
