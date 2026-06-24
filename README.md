# SketchUp MCP

Control SketchUp from AI assistants through the [Model Context Protocol](https://modelcontextprotocol.io/).

Write Ruby code, inspect scenes, capture screenshots, and use reusable modeling skills -- all from Claude, Cursor, or any MCP client.

Big shoutout to [Blender MCP](https://github.com/ahujasid/blender-mcp) for the inspiration and structure.

## How it works

```
Claude / MCP Client  <-->  MCP Server (Python)  <-->  SketchUp Extension (Ruby, TCP)
```

The MCP server translates tool calls into commands sent over a persistent TCP socket to a SketchUp extension running inside the app.

## Installation

### Prerequisites

- [SketchUp](https://www.sketchup.com/) 2017 Make or later for the core MCP surface
- SketchUp Pro if you want solid boolean workflows or the Pro-only joint helpers
- Python 3.10+ with [uv](https://docs.astral.sh/uv/) (`brew install uv`)

### Compatibility

The core tools (`eval_ruby`, `get_scene_info`, `get_screenshot`, `get_selection`) are designed to work in SketchUp 2017 Make.
`get_scene_info` reports the detected SketchUp edition and whether solid tools are available.
Solid booleans are Pro-only, and the AI-facing prompts and API reference avoid promoting them for Make workflows.

### 1. Install the SketchUp extension

Download the latest `.rbz` from [Releases](https://github.com/mhyrr/sketchup-mcp/releases) (or build with `make rbz`), then:

1. In SketchUp, go to **Window > Extension Manager**
2. Click **Install Extension** and select the `.rbz` file
3. Restart SketchUp

### 2. Configure your MCP client

Add this to your Claude Desktop, Cursor, or other MCP client config:

```json
{
  "mcpServers": {
    "sketchup": {
      "command": "uvx",
      "args": ["sketchup-mcp"]
    }
  }
}
```

This pulls the [latest release from PyPI](https://pypi.org/project/sketchup-mcp/).

For local development, use:

```json
{
  "mcpServers": {
    "sketchup": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/sketchup-mcp", "sketchup-mcp"]
    }
  }
}
```

### 3. Connect

1. In SketchUp: **Extensions > SketchUp MCP > Start Server** (listens on port 9876)
2. Start your MCP client -- it connects automatically

## Tools

| Tool | Description |
|------|-------------|
| `eval_ruby` | Execute Ruby code in SketchUp. Primary tool for Make-safe modeling -- creating geometry, transforms, materials, inspection helpers, and screenshots. Includes an inline API cheat sheet. |
| `get_scene_info` | Get all entities in the scene with IDs, types, positions, dimensions, materials, solid status, and a capability note. |
| `get_screenshot` | Capture the current viewport as a PNG image. |
| `get_selection` | Get currently selected entities with IDs and types. |

The design philosophy is **one powerful tool** (`eval_ruby`) backed by inspection tools. The AI writes Ruby code directly against the SketchUp API rather than going through a limited set of wrapper functions.

## Resources

MCP resources provide context to the AI without using tool calls:

| Resource | Description |
|----------|-------------|
| `sketchup://api-reference` | SketchUp Ruby API quick reference |
| `sketchup://workflow-guide` | Make-safe modeling workflow, skill execution pattern, and verification loop |
| `sketchup://scene` | Live scene data (entities, positions, materials, edition/capabilities) |
| `skills://list` | Available modeling skills with metadata, including `make_safe` |
| `skills://{path}` | Ruby code for a specific skill |
| `skills://resolve/{name}` | Skill target metadata, dependency context, and executable `execute_code` |
| `styles://list` | Available furniture style definitions |
| `styles://{id}` | Full style definition (proportions, joinery, materials) |

## Skills

Skills are reusable Ruby code recipes organized by complexity:

- **Make-safe primitives**: `box`, `cylinder`, `rounded_edge`, `material_application`
- **Make-safe assemblies**: `leg_assembly`, `frame_and_panel`
- **Pro-only joint helpers**: `mortise_tenon`, `dovetail`, `finger_joint` (marked `make_safe: false`)

Skills declare dependencies as planning context (e.g., `mortise_tenon` depends on box-like solid geometry concepts).
Use `skills://resolve/{name}` to get the target skill's `execute_code`, target metadata, and dependency context.
The `skills://list` resource exposes a `make_safe` flag so Make users can ignore Pro-only helpers.
Skill files are executable Ruby recipes. Read `sketchup://workflow-guide` before running them: prepend a `params` hash and execute the resolved skill's `execute_code`. Treat dependency entries as planning context unless a future skill explicitly defines reusable functions.

## Prompts

Built-in prompts guide the AI through common workflows:

- **`build_in_style`** -- Build furniture in a specific style (Arts & Crafts, Shaker, etc.)
- **`create_table`** -- Step-by-step table construction with dimensions
- **`create_room_layout`** -- Create a room shell and lay out furniture

## Example prompts

- "Build me an Arts & Crafts dining table, 72 inches long"
- "Show me what's in the current model"
- "Create a visual Make-safe mortise-and-tenon representation between these two pieces"
- "Add four Shaker-style chairs around the table"
- "Take a screenshot so I can see the current state"

## Development

```bash
# Install dependencies
uv sync

# Run tests
uv run pytest tests/ -m "not integration" -v

# Build the SketchUp extension
make rbz

# Run the server directly
uv run sketchup-mcp
```

## Troubleshooting

- **"Could not connect to SketchUp"** -- Make sure the SketchUp extension server is running (Extensions > SketchUp MCP > Start Server)
- **Timeout errors** -- Break complex operations into smaller steps; verify each step with `get_screenshot`
- **Ruby errors** -- Check the Ruby Console in SketchUp (Window > Ruby Console) for stack traces
- **Connection drops** -- The server auto-reconnects; if persistent, restart both the extension and MCP server

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for a detailed summary of the April 2026 architectural overhaul -- connection reliability fixes, tool consolidation, skills library, CI/CD, and more.

## License

MIT
