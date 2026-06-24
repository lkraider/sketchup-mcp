"""Smoke tests: server imports, tool listing, resource listing, skill parsing."""

import json
from pathlib import Path
import pytest
from sketchup_mcp.server import (
    mcp,
    API_REFERENCE,
    WORKFLOW_GUIDE,
    sketchup_workflow_guide,
    skills_list,
    styles_list,
    style_detail,
    skill_resolve,
    _parse_skill_headers,
    _build_skill_index,
)


class TestServerBootstrap:
    """Verify the MCP server initializes correctly."""

    def test_server_name(self):
        assert mcp.name == "SketchupMCP"

    def test_server_has_instructions(self):
        assert mcp.instructions is not None
        assert "Ruby" in mcp.instructions
        assert "make_safe" in mcp.instructions
        assert "find_entity_by_id" in mcp.instructions
        assert "selection.to_a" in mcp.instructions
        assert "sketchup://workflow-guide" in mcp.instructions

    def test_api_reference_loaded(self):
        assert len(API_REFERENCE) > 1000
        assert "SketchUp Ruby API" in API_REFERENCE
        assert "SketchUp 2017 Make" in API_REFERENCE
        assert "Sketchup.is_pro?" in API_REFERENCE
        assert "find_entity_by_id" in API_REFERENCE
        assert "selection.to_a" in API_REFERENCE
        assert "active_entities" in API_REFERENCE
        assert "model.axes" in API_REFERENCE
        assert "disable_ui" in API_REFERENCE
        assert "write_image" in API_REFERENCE
        assert "model.start_operation" in API_REFERENCE
        assert "manifold?" not in API_REFERENCE

    def test_workflow_guide_loaded(self):
        assert len(WORKFLOW_GUIDE) > 1000
        assert "SketchUp 2017 Make Rules" in WORKFLOW_GUIDE
        assert "Editing Context" in WORKFLOW_GUIDE
        assert "Axes And Transforms" in WORKFLOW_GUIDE
        assert "execute_code" in WORKFLOW_GUIDE
        assert "params" in WORKFLOW_GUIDE
        assert "group.to_component" in WORKFLOW_GUIDE
        assert "16000" in WORKFLOW_GUIDE
        assert sketchup_workflow_guide() == WORKFLOW_GUIDE

    def test_package_data_includes_bundled_docs(self):
        pyproject = Path("pyproject.toml").read_text(encoding="utf-8")
        assert "[tool.setuptools.package-data]" in pyproject
        assert "api_reference.md" in pyproject
        assert "workflow_guide.md" in pyproject
        assert "skills/*/*.rb" in pyproject
        assert "styles/*.json" in pyproject


class TestToolSchemas:
    """Verify all 4 tools are registered with correct schemas."""

    def test_four_tools_registered(self):
        tools = mcp._tool_manager._tools
        expected = {"eval_ruby", "get_scene_info", "get_screenshot", "get_selection"}
        assert set(tools.keys()) == expected

    def test_eval_ruby_has_code_param(self):
        tool = mcp._tool_manager._tools["eval_ruby"]
        schema = tool.parameters
        assert "code" in schema.get("properties", {}) or "code" in str(schema)

    def test_get_screenshot_has_dimensions(self):
        tool = mcp._tool_manager._tools["get_screenshot"]
        schema = tool.parameters
        props = schema.get("properties", {})
        assert "width" in props
        assert "height" in props


class TestResources:
    """Verify MCP resources work correctly."""

    def test_skills_list_returns_json(self):
        result = json.loads(skills_list())
        assert "skills" in result
        assert len(result["skills"]) > 0

    def test_skills_list_has_metadata(self):
        result = json.loads(skills_list())
        skill = next(s for s in result["skills"] if s["name"] == "mortise_tenon")
        assert "name" in skill
        assert "level" in skill
        assert "depends" in skill
        assert "description" in skill
        assert "make_safe" in skill
        assert skill["make_safe"] is False

    def test_styles_list(self):
        result = json.loads(styles_list())
        assert "styles" in result
        names = [s["name"] for s in result["styles"]]
        assert "Arts & Crafts" in names
        assert "Shaker" in names

    def test_style_detail_valid(self):
        result = json.loads(style_detail("arts_and_crafts"))
        assert result["name"] == "Arts & Crafts"
        assert "joinery" in result
        assert "materials" in result

    def test_style_detail_missing(self):
        result = json.loads(style_detail("nonexistent"))
        assert "error" in result

    def test_skill_resolve_with_deps(self):
        result = json.loads(skill_resolve("mortise_tenon"))
        assert result["load_order"] == ["box", "mortise_tenon"]
        assert result["target"]["name"] == "mortise_tenon"
        assert result["target"]["make_safe"] is False
        assert result["dependency_context"][0]["name"] == "box"
        assert result["execute_code"] == result["resolved"][1]["code"]
        assert "params" in result["execute_code"]
        assert "do not concatenate" in result["execution_note"]
        assert len(result["resolved"]) == 2
        assert result["resolved"][0]["name"] == "box"
        assert result["resolved"][0]["execute"] is False
        assert result["resolved"][1]["execute"] is True
        assert result["resolved"][1]["make_safe"] is False

    def test_skill_resolve_no_deps(self):
        result = json.loads(skill_resolve("box"))
        assert result["load_order"] == ["box"]

    def test_skill_resolve_missing(self):
        result = json.loads(skill_resolve("nonexistent"))
        assert "error" in result


class TestSkillParsing:
    """Verify skill header parsing logic."""

    def test_parse_headers(self):
        text = (
            "# SKILL: test_skill\n"
            "# LEVEL: primitive\n"
            "# DEPENDS: box, cylinder\n"
            "# PARAMS: width, height\n"
            "# DESCRIPTION: A test skill.\n"
            "\n"
            "code here\n"
        )
        headers = _parse_skill_headers(text)
        assert headers["skill"] == "test_skill"
        assert headers["level"] == "primitive"
        assert headers["depends"] == ["box", "cylinder"]
        assert headers["params"] == ["width", "height"]
        assert "test skill" in headers["description"].lower()

    def test_parse_no_deps(self):
        text = "# SKILL: solo\n# LEVEL: primitive\n# DEPENDS: none\n"
        headers = _parse_skill_headers(text)
        assert headers["depends"] == []

    def test_build_skill_index(self):
        index = _build_skill_index()
        assert "box" in index
        assert "mortise_tenon" in index
        assert index["mortise_tenon"]["depends"] == ["box"]
        assert index["box"]["make_safe"] is True
        assert index["mortise_tenon"]["make_safe"] is False


class TestRubyExtensionContract:
    """Static checks for the Ruby extension JSON payload shape."""

    def test_extension_loader_points_at_installed_main_file(self):
        source = Path("su_mcp.rb").read_text(encoding="utf-8")
        assert "SketchupExtension.new('AA SketchUp MCP', 'su_mcp/main')" in source
        assert "su_mcp/su_mcp/main" not in source

    def test_get_selection_returns_json_result(self):
        source = Path("su_mcp/su_mcp/main.rb").read_text(encoding="utf-8")
        assert "{ success: true, result: selected_entities.to_json }" in source
        assert "'entityID' => entity.entityID" in source
        assert "'typename' => entity.typename" in source

    def test_scene_info_has_id_aliases(self):
        source = Path("su_mcp/su_mcp/main.rb").read_text(encoding="utf-8")
        assert "'id' => entity.entityID" in source
        assert "'entityID' => entity.entityID" in source
        assert "'entity_id' => entity.entityID" in source

    def test_rbz_packaging_keeps_root_loader(self):
        makefile = Path("Makefile").read_text(encoding="utf-8")
        assert "zip -r ../dist/su_mcp_v$(VERSION).rbz su_mcp/ extension.json" in makefile
        assert "zip -j dist/su_mcp_v$(VERSION).rbz su_mcp.rb" in makefile
        assert "../su_mcp.rb" not in makefile
