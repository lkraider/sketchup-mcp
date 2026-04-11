# Ralph Fix Plan — SketchUp MCP Overhaul

## Phase 1: Connection + Async (reliability foundation)

### Ruby side (su_mcp/su_mcp/main.rb)
- [x] 1.1 Add @client and @buffer instance variables to Server#initialize
- [x] 1.2 Restructure timer callback: accept phase (if no client) + read phase (if client exists)
- [x] 1.3 Replace client.gets with @client.read_nonblock(65536) + buffer splitting on \n
- [x] 1.4 Remove client.close after each request (line 112 — root cause)
- [x] 1.5 Handle EOFError/ECONNRESET to detect disconnect, set @client = nil
- [x] 1.6 Reduce timer interval from 0.1 to 0.05

### Python side (src/sketchup_mcp/server.py)
- [x] 1.7 Add _recv_buffer to SketchupConnection, replace receive_full_response with NDJSON receive_message
- [x] 1.8 Remove sock.send(b'') health check in connect() (does nothing)
- [x] 1.9 Remove ping logic in get_sketchup_connection() (corrupts buffer)
- [x] 1.10 Clear _recv_buffer on disconnect/reconnect
- [x] 1.11 Convert all tool functions to async def with anyio.to_thread.run_sync()

## Phase 2: Ruby-side fixes (all main.rb changes)

- [x] 2.1 Wrap every tool method in start_operation/commit_operation with begin/rescue/abort
- [x] 2.2 Fix transform_component: use entity.transformation= for absolute positioning
- [x] 2.3 Fix boolean operations: use group.subtract(other_group) on Group objects, check manifold?
- [x] 2.4 Add get_scene_info handler (entityID, typename, name, bounds, position, material, manifold?)
- [x] 2.5 Add get_screenshot handler (view.write_image + base64 encode)
- [x] 2.6 Add get_scene_info and get_screenshot to handle_tool_call dispatch
- [x] 2.7 Always .to_f on Length objects before JSON serialization (in get_scene_info)

## Phase 3: Python MCP layer (tools, resources, prompts)

- [x] 3.1 Add instructions= to FastMCP() constructor (coordinate system, units, workflow)
- [x] 3.2 Reduce tools to 4 core: eval_ruby, get_scene_info, get_screenshot, get_selection
- [x] 3.3 Rewrite eval_ruby with Annotated[str, Field(description=...)] containing API cheat sheet
- [x] 3.4 Add ToolAnnotations (readOnlyHint, destructiveHint) to all tools
- [x] 3.5 Fix eval_ruby response parsing (replace unreadable one-liner)
- [x] 3.6 Remove old convenience tools (create_component, delete_component, etc.) — all handled by eval_ruby
- [x] 3.7 Add MCP Resources: sketchup://scene, sketchup://api-reference, skills://list, skills://{name} (styles://{name} deferred to Phase 4.5)
- [x] 3.8 Add MCP Prompts: build_in_style, create_table, create_room_layout

## Phase 4: Skills & Examples Library

- [x] 4.1 Create src/sketchup_mcp/skills/ directory structure (_primitives, _joints, _assemblies, furniture)
- [x] 4.2 Write primitive skills: box.rb, cylinder.rb, rounded_edge.rb, material_application.rb
- [x] 4.3 Write joint skills: mortise_tenon.rb, dovetail.rb, finger_joint.rb
- [x] 4.4 Write assembly skills: leg_assembly.rb, frame_and_panel.rb
- [x] 4.5 Create src/sketchup_mcp/styles/ with arts_and_crafts.json, shaker.json + styles:// resources
- [x] 4.6 Create src/sketchup_mcp/api_reference.md (curated SketchUp Ruby API cheat sheet)
- [x] 4.7 Wire up skill dependency resolver resource (skills://resolve/{name} + enhanced skills://list with metadata)

## Phase 5: Packaging & CI/CD

- [x] 5.1 Create Makefile (rbz build using zip, version from pyproject.toml)
- [x] 5.2 Consolidate versions: single source in pyproject.toml, use importlib.metadata
- [x] 5.3 Create .github/workflows/release.yml + ci.yml (test, build, publish PyPI, attach rbz)
- [x] 5.4 Create server.json for MCP Registry
- [x] 5.5 Clean up stale files: su_mcp copy.rb, tracked .rbz artifacts, .DS_Store
- [x] 5.6 Fix pyproject.toml placeholder author/URLs
- [x] 5.7 Update README.md for new tool set and install instructions

## Phase 6: Testing

- [x] 6.1 Create tests/ directory structure with conftest.py fixtures
- [x] 6.2 Create MockSketchUp TCP server class (tests/mock_sketchup.py)
- [x] 6.3 Write smoke tests: server bootstrap, tool listing, schema validation
- [x] 6.4 Write connection tests: retry logic, timeout, malformed JSON, connection refused
- [x] 6.5 Write MCP tool tests via mock backend (_send_tool_command + MockSketchUp)
- [ ] 6.6 Write integration test scripts for live SketchUp testing
- [x] 6.7 Add pytest config to pyproject.toml

## Completed
- [x] Project analyzed and architecture documented
- [x] 7 research agents completed (connection, Ruby API, MCP design, testing, visual MCPs, packaging, skills)
- [x] Master plan created and stored in memory
- [x] Ralph enabled
- [x] Phase 1 complete: persistent connection, NDJSON protocol, async tools
- [x] Phase 2 complete: undo wrapping, transform fix, boolean fix, scene info, screenshot
- [x] Phase 3 partial: core tools rewritten, old tools removed, descriptions done
- [x] Phase 5 partial: Makefile, version consolidation, file cleanup

## Notes
- Phases 1-3 core work is DONE — connection reliable, tools rewritten, async
- Remaining: resources/prompts (3.7-3.8), skills library (Phase 4), CI/CD (5.3-5.7), testing (Phase 6)
- Ready for live testing with SketchUp once extension is reinstalled
- eval_ruby is the PRIMARY tool — other structured tools are being removed
- Three-layer feedback loop: get_scene_info (data) + eval_ruby (execute) + get_screenshot (visual)
- Full research details in .claude/projects/-Users-aa-repos-sketchup-mcp/memory/master_plan.md
