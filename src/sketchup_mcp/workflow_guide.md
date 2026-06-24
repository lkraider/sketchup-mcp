# SketchUp MCP Workflow Guide

This guide is bundled with the MCP package so deployed agents can work productively without external docs.

## First Steps
- Call `get_scene_info` before changing geometry.
- If `sketchup_edition` is `make` or `solid_tools_available` is `false`, use only Make-safe workflows.
- Read `sketchup://api-reference` for SketchUp 2017 Make API patterns.
- Use `get_screenshot` after each meaningful modeling step.

## Editing Context
- `model.active_entities` is the current edit context. Use it when the user is editing inside a group or component.
- `model.entities` is the top-level model collection. Use it only when you intentionally want to work at the root.
- `model.active_path` tells you whether the user is inside nested component or group editing.

## SketchUp 2017 Make Rules
- Make supports face creation, push/pull, transforms, groups, components, materials, scene inspection, selection, and screenshots.
- Solid booleans are Pro-only: avoid `subtract`, `union`, `intersect`, `trim`, and `split`.
- Skills with `make_safe: false` are Pro-only helpers and should not be executed in Make.
- Prefer visual approximations for joinery in Make, such as raised tenon blocks, inset panels, grooves represented by darker materials, or grouped placeholder cutters that are not subtracted.

## Axes And Transforms
- `Sketchup.active_model.axes.transformation` can rebase points into the model drawing axes.
- `Geom::Transformation.axes(origin, xaxis, yaxis, zaxis)` builds a coordinate-system transform when you need an oriented part or fixture.
- Keep geometry aligned to the model axes unless the user explicitly wants an angled placement.

## Using Skills
Skills are executable Ruby recipes. They expect a Ruby variable named `params` to exist.

1. Read `skills://list`.
2. Choose a skill with `make_safe: true` when running SketchUp Make.
3. Read `skills://resolve/<skill_name>`.
4. Execute the returned `execute_code` with a `params` hash prepended.

Example:

```ruby
params = {
  "width" => 24,
  "depth" => 12,
  "height" => 3,
  "position" => [0, 0, 0],
  "material" => "Burlywood"
}

# Paste execute_code from skills://resolve/box below this line.
```

Dependency entries in `dependency_context` are context for planning. The bundled skills are self-contained recipes, so do not concatenate and run every dependency as setup code unless a future skill explicitly says it defines reusable functions.

## Make-Safe Modeling Patterns
- Create a group for each logical part: legs, rails, panels, shelves, walls.
- Draw a face with `entities.add_face`, then extrude with `face.pushpull`.
- Position parts with `Geom::Transformation.new([x, y, z])`.
- Rotate parts with `Geom::Transformation.rotation(center, axis, angle)`.
- Use `group.to_component` only when you need reusable instances; groups are simpler for one-off parts.
- Store and return `entityID` values for later edits.
- Recover existing entities with `model.find_entity_by_id(entity_id)`.
- When iterating and mutating collections, iterate over `collection.to_a`.
- Wrap each atomic modeling step in `model.start_operation('Name', true)` and `model.commit_operation`.

## Output Shape
Return JSON-friendly hashes or arrays from `eval_ruby` snippets. Convert `Length` values with `.to_f` before including them in JSON.

Good final expression:

```ruby
{
  success: true,
  parts: {
    top_id: tabletop.entityID,
    leg_ids: legs.map(&:entityID)
  }
}.to_json
```

## Verification Loop
- Build one or two groups.
- Return their IDs.
- Call `get_scene_info` to confirm names, bounds, and IDs.
- Call `get_screenshot` to inspect visually.
- Continue with the next batch.
- If you need a screenshot from raw Ruby, `view.write_image` supports a hash form and caps width and height at 16000 pixels.
