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
        "Read sketchup://workflow-guide for the Make-safe workflow and skill execution pattern. "
        "Use get_scene_info first; it reports what's in the model plus the current SketchUp edition and whether solid tools are available. "
        "When a skill is marked `make_safe: false`, treat it as Pro-only and do not use it in SketchUp Make. "
        "Use model.find_entity_by_id to recover prior entityIDs or GUIDs, and call selection.to_a before mutating a selection while iterating. "
        "Use get_screenshot to visually verify your work. "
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
            "- Runtime check: Sketchup.is_pro? (false in Make; solid tools are unavailable)\n"
            "- Find entity: model.find_entity_by_id(id_or_guid) or model.find_entity_by_id([id1, id2])\n"
            "- Make-safe workflows: faces, push/pull, transforms, materials, inspection, screenshots\n"
            "- Units are inches. Convert: 10.mm, 2.5.cm, 1.m, 3.feet\n"
            "- Selection: model.selection.to_a before mutating a selection or any iterated collection\n"
            "- Screenshot primitive: view = model.active_view; view.write_image(filename_or_hash, width, height, antialias, compression)\n"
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
    Returns entity IDs, types, names, positions, dimensions, materials, solid-status
    notes, and a runtime capability note (SketchUp edition / solid-tools availability).
    Call this to understand what's in the model before making changes."""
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

_API_REFERENCE_PATH = Path(__file__).parent / "api_reference.md"
API_REFERENCE = _API_REFERENCE_PATH.read_text(encoding="utf-8") if _API_REFERENCE_PATH.is_file() else "API reference file not found."
_WORKFLOW_GUIDE_PATH = Path(__file__).parent / "workflow_guide.md"
WORKFLOW_GUIDE = _WORKFLOW_GUIDE_PATH.read_text(encoding="utf-8") if _WORKFLOW_GUIDE_PATH.is_file() else "Workflow guide file not found."


@mcp.resource("sketchup://api-reference", name="api_reference",
              description="SketchUp Ruby API quick reference — essential methods, patterns, and conventions",
              mime_type="text/markdown")
def sketchup_api_reference() -> str:
    """Static API reference for the SketchUp Ruby API."""
    return API_REFERENCE


@mcp.resource("sketchup://workflow-guide", name="workflow_guide",
              description="Bundled guide for Make-safe modeling, skill execution, and verification loops",
              mime_type="text/markdown")
def sketchup_workflow_guide() -> str:
    """Workflow guide for deployed agents using SketchUp MCP."""
    return WORKFLOW_GUIDE


@mcp.resource("sketchup://scene", name="scene",
              description="Live scene information — all entities with IDs, types, positions, dimensions, materials, and runtime capability notes",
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


def _parse_skill_headers(text: str) -> dict:
    """Parse structured comment headers from a skill .rb file."""
    import re
    headers = {}
    for line in text.splitlines():
        m = re.match(r"^#\s+(SKILL|LEVEL|DEPENDS|PARAMS|DESCRIPTION|MAKE_SAFE):\s*(.*)", line)
        if m:
            key = m.group(1).lower()
            val = m.group(2).strip()
            if key == "depends":
                headers[key] = [d.strip() for d in val.split(",") if d.strip() and d.strip() != "none"]
            elif key == "params":
                headers[key] = [p.strip() for p in val.split(",") if p.strip()]
            elif key == "description":
                headers[key] = headers.get(key, "") + val
            elif key == "make_safe":
                headers[key] = val.lower() not in {"false", "0", "no", "off"}
            else:
                headers[key] = val
        elif line.startswith("#") and "description" in headers and not re.match(r"^#\s+\w+:", line):
            # Continuation of multi-line DESCRIPTION
            extra = line.lstrip("#").strip()
            if extra:
                headers["description"] += " " + extra
        elif not line.startswith("#"):
            break
    headers.setdefault("make_safe", True)
    return headers


def _build_skill_index() -> Dict[str, dict]:
    """Build an index of all skills with parsed metadata."""
    index = {}
    if not _SKILLS_DIR.is_dir():
        return index
    for rb_file in sorted(_SKILLS_DIR.rglob("*.rb")):
        rel = rb_file.relative_to(_SKILLS_DIR)
        category = str(rel.parent).lstrip("_") if str(rel.parent) != "." else "general"
        text = rb_file.read_text(encoding="utf-8")
        headers = _parse_skill_headers(text)
        name = headers.get("skill", rb_file.stem)
        index[name] = {
            "name": name,
            "category": category,
            "level": headers.get("level", "unknown"),
            "depends": headers.get("depends", []),
            "params": headers.get("params", []),
            "description": headers.get("description", ""),
            "make_safe": headers.get("make_safe", True),
            "path": str(rel),
            "file": str(rb_file),
        }
    return index


def _resolve_deps(skill_name: str, index: Dict[str, dict]) -> List[str]:
    """Topological sort: return skill_name and all transitive deps in load order."""
    visited = set()
    order = []

    def visit(name: str):
        if name in visited:
            return
        visited.add(name)
        if name in index:
            for dep in index[name]["depends"]:
                visit(dep)
        order.append(name)

    visit(skill_name)
    return order


@mcp.resource("skills://list", name="skills_list",
              description="List available SketchUp modeling skills with metadata (dependencies, params, level, make_safe)",
              mime_type="application/json")
def skills_list() -> str:
    """List all available skill files with parsed metadata."""
    index = _build_skill_index()
    if not index:
        return json.dumps({"skills": [], "note": "Skills directory not yet created. Use eval_ruby directly."})

    skills = []
    for info in index.values():
        skills.append({
            "name": info["name"],
            "category": info["category"],
            "level": info["level"],
            "depends": info["depends"],
            "params": info["params"],
            "description": info["description"],
            "make_safe": info["make_safe"],
            "path": info["path"],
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


@mcp.resource("skills://resolve/{skill_name}", name="skill_resolve",
              description="Resolve a skill with dependency context and executable target code",
              mime_type="application/json")
def skill_resolve(skill_name: str) -> str:
    """Resolve a skill's dependency tree and return executable target code.

    Skill files are executable recipes, not libraries. Dependencies are returned
    as context for planning, while execute_code contains the safe snippet to run
    with a params hash.
    """
    index = _build_skill_index()
    if skill_name not in index:
        available = list(index.keys())
        return json.dumps({"error": f"Skill '{skill_name}' not found", "available": available})

    load_order = _resolve_deps(skill_name, index)
    target_info = index[skill_name]
    target_code = Path(target_info["file"]).read_text(encoding="utf-8")
    resolved = []
    for name in load_order:
        if name not in index:
            resolved.append({"name": name, "error": "dependency not found"})
            continue
        info = index[name]
        code = Path(info["file"]).read_text(encoding="utf-8")
        resolved.append({
            "name": name,
            "level": info["level"],
            "params": info["params"],
            "description": info["description"],
            "make_safe": info["make_safe"],
            "execute": name == skill_name,
            "code": code,
        })

    return json.dumps({
        "skill": skill_name,
        "load_order": load_order,
        "target": {
            "name": target_info["name"],
            "level": target_info["level"],
            "params": target_info["params"],
            "description": target_info["description"],
            "make_safe": target_info["make_safe"],
        },
        "dependency_context": [
            {
                "name": index[name]["name"],
                "level": index[name]["level"],
                "params": index[name]["params"],
                "description": index[name]["description"],
                "make_safe": index[name]["make_safe"],
            }
            for name in load_order
            if name in index and name != skill_name
        ],
        "execute_code": target_code,
        "execution_note": "Prepend a Ruby params hash, then run execute_code. Bundled dependencies are planning context; do not concatenate and execute dependency recipes as setup code.",
        "resolved": resolved,
    })


# --- Styles Resources ---

_STYLES_DIR = Path(__file__).parent / "styles"


@mcp.resource("styles://list", name="styles_list",
              description="List available furniture styles with summaries",
              mime_type="application/json")
def styles_list() -> str:
    """List all available style definitions."""
    if not _STYLES_DIR.is_dir():
        return json.dumps({"styles": []})

    styles = []
    for json_file in sorted(_STYLES_DIR.glob("*.json")):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            styles.append({
                "id": json_file.stem,
                "name": data.get("name", json_file.stem),
                "description": data.get("description", ""),
            })
        except (json.JSONDecodeError, OSError):
            continue
    return json.dumps({"styles": styles})


@mcp.resource("styles://{style_id}", name="style",
              description="Get full style definition by ID (e.g. 'arts_and_crafts', 'shaker') — includes proportions, joinery, materials, and dimensions",
              mime_type="application/json")
def style_detail(style_id: str) -> str:
    """Read a specific style definition."""
    clean = Path(style_id)
    if ".." in clean.parts:
        return json.dumps({"error": "invalid style id"})

    target = _STYLES_DIR / f"{clean}.json"
    if target.is_file() and target.is_relative_to(_STYLES_DIR):
        return target.read_text(encoding="utf-8")

    available = [f.stem for f in _STYLES_DIR.glob("*.json")] if _STYLES_DIR.is_dir() else []
    return json.dumps({"error": f"Style '{style_id}' not found", "available": available})


# --- MCP Prompts ---

@mcp.prompt()
def build_in_style(
    description: Annotated[str, Field(description="What to build (e.g. 'a dining table')")],
    style: Annotated[str, Field(description="Furniture style (e.g. 'Arts & Crafts', 'Shaker', 'Mid-Century Modern', 'Industrial')")] = "Arts & Crafts",
) -> str:
    """Guide the assistant to build a piece of furniture in a specific style."""
    return (
        f"Build the following in SketchUp: {description}\n\n"
        f"Style: {style}\n\n"
        "## Workflow\n"
        "1. Read `styles://list` to find the matching style ID, then load `styles://<style_id>` "
        "for proportions, joinery, materials, and dimensions appropriate to this style.\n"
        "2. Call get_scene_info to see what's already in the model and whether the runtime reports SketchUp Make or Pro.\n"
        "3. If `get_scene_info` reports `sketchup_edition: make`, only use skills with `make_safe: true` and avoid solid booleans or Pro-only joinery helpers.\n"
        "4. Plan the piece — list the major components, joinery, and proportions "
        f"appropriate for the **{style}** style and the detected runtime.\n"
        "5. Build each component step-by-step using eval_ruby. After each major step, "
        "call get_screenshot to visually verify before continuing.\n"
        "6. Apply materials and colors consistent with the style.\n"
        "7. Do a final get_screenshot and describe the finished result.\n\n"
        "## Rules\n"
        "- Use inches for all dimensions (SketchUp default).\n"
        "- Wrap every geometry change in start_operation/commit_operation.\n"
        "- Return entityIDs so you can reference parts later.\n"
        "- Keep groups/components named descriptively.\n"
        "- Treat solid booleans as Pro-only; do not use them in SketchUp Make.\n"
    )


@mcp.prompt()
def create_table(
    width: Annotated[str, Field(description="Table width in inches (e.g. '60')")] = "60",
    depth: Annotated[str, Field(description="Table depth in inches (e.g. '36')")] = "36",
    height: Annotated[str, Field(description="Table height in inches (e.g. '30')")] = "30",
    style: Annotated[str, Field(description="Table style")] = "simple",
) -> str:
    """Guide the assistant through building a table with specific dimensions."""
    return (
        f"Build a **{style}** table in SketchUp with these dimensions:\n"
        f"- Width: {width} inches\n"
        f"- Depth: {depth} inches\n"
        f"- Height: {height} inches\n\n"
        "## Steps\n"
        "1. get_scene_info — check the current model state.\n"
        "2. Build the tabletop as a group:\n"
        f"   - Rectangle {width}×{depth} inches, 1 inch thick\n"
        f"   - Position so top surface is at Z={height}\n"
        "3. Build four legs as separate groups:\n"
        f"   - Each leg: 2×2 inches cross-section, {float(height)-1} inches tall\n"
        "   - Inset 2 inches from each corner\n"
        "4. Add aprons (stretchers) connecting the legs under the tabletop:\n"
        "   - 1×3 inch cross-section, flush under the tabletop\n"
        "5. Apply a wood-tone material to all parts.\n"
        "6. get_screenshot — verify the result.\n\n"
        "Name each group descriptively (e.g. 'tabletop', 'leg_front_left'). "
        "Return all entityIDs at the end.\n"
    )


@mcp.prompt()
def create_room_layout(
    width: Annotated[str, Field(description="Room width in feet (e.g. '12')")] = "12",
    depth: Annotated[str, Field(description="Room depth in feet (e.g. '14')")] = "14",
    height: Annotated[str, Field(description="Ceiling height in feet (e.g. '9')")] = "9",
) -> str:
    """Guide the assistant to create a room shell and lay out furniture."""
    w_in = float(width) * 12
    d_in = float(depth) * 12
    h_in = float(height) * 12
    return (
        f"Create a room in SketchUp and lay out basic furniture.\n\n"
        f"## Room Dimensions\n"
        f"- {width}ft × {depth}ft × {height}ft ({w_in}×{d_in}×{h_in} inches)\n\n"
        "## Steps\n"
        "1. get_scene_info — check the current model.\n"
        "2. Build the room shell:\n"
        f"   - Floor: {w_in}×{d_in} inch rectangle at Z=0\n"
        f"   - Four walls: {h_in} inches tall, 6 inches thick\n"
        "   - Leave one wall open or add a door opening (36×80 inches)\n"
        "   - No ceiling (so you can see inside)\n"
        "3. Add basic furniture placeholders:\n"
        "   - A table (60×36×30 inches) centered in the room\n"
        "   - 4 chairs around the table (18×18×36 inches each)\n"
        "4. Apply materials: floor gets a wood material, walls get a light color.\n"
        "5. Set the camera with `view.zoom_extents` then get_screenshot.\n\n"
        "Name every group. Return all entityIDs at the end.\n"
    )


def main():
    mcp.run()


if __name__ == "__main__":
    main()
