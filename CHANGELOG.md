# SketchUp MCP Overhaul Summary

Summary of the architectural overhaul performed in April 2026, based on research from seven specialized agents covering connection architecture, SketchUp Ruby API, MCP tool design, testing, visual/design MCP survey (20+ servers), packaging, and skills patterns.

## What Changed

### Connection Layer (Phase 1)

**Problem**: The Ruby side closed the TCP client after every request, but the Python side tried to reuse the socket. A broken ping that never read its response corrupted the buffer. Health checks via `sock.send(b'')` did nothing.

**Fix**:
- Ruby: persistent client connection with `@buffer` for NDJSON framing, `accept_nonblock`/`read_nonblock` in timer callback, removed `client.close` after each request
- Python: buffered `receive_message()` that splits on `\n`, passive failure detection instead of active pinging, removed broken ping and no-op health check
- All tool functions converted to `async def` with `anyio.to_thread.run_sync()` (FastMCP does not auto-thread sync functions)

### Ruby Extension (Phase 2)

- All geometry operations wrapped in `model.start_operation('name', true)` / `model.commit_operation` with `abort_operation` on error
- Fixed `transform_component` to use absolute positioning (`entity.transformation=`) instead of relative
- Fixed boolean operations to call methods on Group objects (`group.subtract()`, `group.union()`, `group.intersect()`) with `manifold?` validation
- Added `get_scene_info` handler returning entity IDs, types, names, bounds, positions, materials, solid status
- Added `get_screenshot` handler using `view.write_image` with base64 encoding
- All Length values converted with `.to_f` before JSON serialization

### Python MCP Layer (Phase 3)

**Tool reduction**: Collapsed ~20 individual wrapper tools down to 4:

| Tool | Purpose |
|------|---------|
| `eval_ruby` | Execute arbitrary Ruby code in SketchUp (primary tool) |
| `get_scene_info` | Structured scene introspection |
| `get_screenshot` | Viewport capture as PNG |
| `get_selection` | Currently selected entities |

This follows the Blender MCP pattern (code execution + introspection + visual verification) and Anthropic's published finding of 98.7% token reduction when the LLM writes code vs. individual tool calls.

**Other improvements**:
- Rich `instructions=` parameter on the FastMCP constructor guiding LLM behavior
- `Annotated[type, Field(description=...)]` for per-parameter descriptions with inline API cheat sheet on `eval_ruby`
- `ToolAnnotations` (readOnlyHint, destructiveHint) on all tools
- MCP Resources: `sketchup://api-reference`, `sketchup://scene`, `skills://list`, `skills://{path}`, `skills://resolve/{name}`, `styles://list`, `styles://{id}`
- MCP Prompts: `build_in_style`, `create_table`, `create_room_layout`

### Skills & Styles Library (Phase 4)

Reusable Ruby code recipes organized in three tiers:

- **Primitives**: `box`, `cylinder`, `rounded_edge`, `material_application`
- **Joints**: `mortise_tenon`, `dovetail`, `finger_joint`
- **Assemblies**: `leg_assembly`, `frame_and_panel`

Each skill file has metadata headers (`SKILL`, `LEVEL`, `DEPENDS`, `PARAMS`, `DESCRIPTION`) enabling automatic dependency resolution via `skills://resolve/{name}`.

Furniture style definitions (Arts & Crafts, Shaker, Mid-Century Modern) as JSON with joinery rules, proportions, wood species, and explicit design constraints.

### Packaging & CI/CD (Phase 5)

- Replaced `package.rb` with a `Makefile` using plain `zip`
- Single version source of truth in `pyproject.toml`, derived via `importlib.metadata.version()`
- Fixed placeholder author/URLs in `pyproject.toml`
- Added `server.json` for MCP Registry discovery
- Added GitHub Actions workflows for CI (test matrix across Python 3.10/3.11/3.12) and release (build .rbz, publish PyPI via Trusted Publishers, attach .rbz to GitHub Release)
- Cleaned up tracked `.rbz` and `.tar.gz` artifacts from git, updated `.gitignore`
- Removed `.DS_Store` files
- Expanded standalone `api_reference.md`

### Testing (Phase 6)

- **Mock server**: `MockSketchUp` configurable TCP server with canned responses, delay simulation, and disconnect modes
- **Smoke tests**: tool listing, schema validation, server startup -- no SketchUp needed
- **Connection tests**: buffered receive, reconnection, error handling via mock TCP
- **MCP tool tests**: in-memory transport using `create_connected_server_and_client_session`
- **Integration tests**: full lifecycle against live SketchUp (create, query, transform, delete)
- pytest configured with `asyncio_mode = "auto"`, markers for `integration` and `responses`

## Design Philosophy

The overhaul was guided by surveying 20+ visual/design MCP servers. The key insight from the top-performing ones (Blender MCP at 17.8k stars, Figma MCP at 14.2k stars):

> **Three-layer feedback loop**: structured introspection (`get_scene_info`) + code execution (`eval_ruby`) + visual verification (`get_screenshot`)

Instead of building dozens of narrow tools, give the LLM one powerful code execution tool with good API documentation and let it write the code. This is more flexible, dramatically reduces token consumption, and lets the LLM handle edge cases the tool author never anticipated.

## Commits

| Commit | Description |
|--------|-------------|
| `349df50` | Add integration tests for live SketchUp testing |
| `369c1c0` | Add MCP tool tests with mock SketchUp backend |
| `82bd937` | Add test infrastructure: mock server, smoke tests, connection tests |
| `0cd26b2` | Rewrite README for new 4-tool architecture |
| `f92b54b` | Add CI and release GitHub Actions workflows |
| `05f5d87` | Add server.json for MCP Registry discovery |
| `dc2f173` | Fix pyproject.toml placeholder author and URLs |
| `d5f0887` | Add skill dependency resolver and enhanced skills metadata |
| `1ea7093` | Extract and expand API reference to standalone markdown file |
| `0fbfb24` | Add furniture style definitions and styles:// MCP resources |
| `b7c2805` | Add MCP resources: api-reference, live scene, skills library |
| `3c32b8a` | Generic eval API allows way more complicated stuff |
| `cfa624a` | Remove .rbz and .tar.gz files from git tracking |
