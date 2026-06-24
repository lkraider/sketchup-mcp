# SketchUp Ruby API Quick Reference

## SketchUp Runtime
- `Sketchup.is_pro?` — `true` in Pro, `false` in Make
- `Sketchup.version` — current SketchUp version string

## Compatibility Note
This quick reference targets SketchUp 2017 Make for the core MCP surface.
Use the sections below for geometry, transforms, materials, inspection, and screenshots.
Solid Tools (`subtract`, `union`, `intersect`, `trim`, `split`) are Pro-only and should not be used in Make workflows.

## Model & Entities
- `model = Sketchup.active_model`
- `entities = model.active_entities`
- `model.entities` — top-level model entities collection
- `model.active_entities` — current edit-context entities collection
- `model.find_entity_by_id(id_or_guid)` — find entity by entityID or GUID; arrays are allowed
- `model.selection` — current selection (Array-like); use `selection.to_a` before mutating it while iterating
- `model.definitions` — component definitions collection
- `model.active_path` — current editing context (nil if at top level)
- `model.axes` — current model drawing axes; `model.axes.transformation` rebases points to that coordinate system

## Operations (always wrap geometry changes)
```ruby
model.start_operation('Name', true)
# ... geometry changes ...
model.commit_operation
```
Use `model.abort_operation` in rescue blocks. The `disable_ui` flag is recommended as `true`; the other flags exist for advanced observer workflows.

## Groups & Components
- `group = entities.add_group` — create empty group
- `group.entities.add_face(pt1, pt2, pt3, pt4)` — add face to group
- `face.pushpull(distance)` — extrude face
- `group.copy` — duplicate group
- `group.explode` — explode group into loose geometry
- `group.entityID` — unique integer ID (use to reference later)
- `group.name = "descriptive_name"` — name a group
- `group.entities.count` — number of child entities
- `group.bounds` — bounding box (Geom::BoundingBox)

### Components
- `defn = model.definitions.add("Name")` — create component definition
- `instance = entities.add_instance(defn, transformation)` — place instance
- `instance.definition` — get the definition of an instance
- `defn.instances` — all instances of a definition
- `group.to_component` — convert group to component instance

## Transformations
- `group.transformation = Geom::Transformation.new([x,y,z])` — set absolute position
- `group.transform!(transformation)` — apply relative transform
- `Geom::Transformation.rotation(center, axis, angle_radians)` — rotation
- `Geom::Transformation.scaling(factor)` — uniform scale
- `Geom::Transformation.scaling(xscale, yscale, zscale)` — non-uniform scale
- Combine transforms: `t1 * t2` (applied right-to-left)
- Identity: `Geom::Transformation.new` or `IDENTITY`

## Faces & Edges
- `face.area` — face area (in square inches)
- `face.normal` — face normal vector
- `face.vertices` — array of vertices
- `face.edges` — array of edges
- `face.back_material = color` — set back face material
- `face.followme(path_edges)` — follow-me extrusion along path
- `edge.length` — edge length
- `edge.start.position` / `edge.end.position` — endpoints
- `entities.add_edges(pt1, pt2, ...)` — add connected edges

## Materials
- `face.material = 'Red'` — named color
- `face.material = Sketchup::Color.new(r, g, b)` — RGB (0-255)
- `face.material = Sketchup::Color.new(r, g, b, a)` — RGBA
- `mat = model.materials.add('name')` — create named material
- `mat.color = Sketchup::Color.new(r, g, b)` — set material color
- `mat.alpha = 0.5` — set transparency (0.0–1.0)
- `mat.texture = "/path/to/image.jpg"` — apply texture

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
- `entities.add_curve(pt1, pt2, pt3, ...)` — add curve through points
- `pt1.distance(pt2)` — distance between points
- `vector.length` — vector magnitude
- `vector.normalize` — unit vector

## Scene & View
- `model.pages` — scenes/pages collection
- `view = model.active_view`
- `view.zoom_extents` — zoom to fit all
- `camera = view.camera`
- `camera.set(eye, target, up)` — position camera
- `camera.eye` — camera position (Point3d)
- `camera.target` — look-at point (Point3d)
- `view.write_image(filename_or_hash, width, height, antialias, compression)` — export the active view image
- `view.write_image` width and height are capped at 16000 pixels

## Layers/Tags
- `model.layers` — layers collection
- `model.layers.add('name')` — create layer/tag
- `entity.layer = model.layers['name']` — assign layer
- `layer.visible = false` — hide layer

## Construction Geometry
- `entities.add_cpoint(point)` — construction point
- `entities.add_cline(point, vector)` — construction line
- `model.axes` — model axes

## Text & Dimensions
- `entities.add_text("label", point)` — 3D text annotation
- `entities.add_dimension_linear(start, end, offset_vector)` — linear dimension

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

```ruby
# Create a cylinder
model.start_operation('Create Cylinder', true)
g = model.active_entities.add_group
circle = g.entities.add_circle([0,0,0], [0,0,1], radius, 24)
face = circle.first.faces.first
face.pushpull(height)
model.commit_operation
g.entityID
```

```ruby
# Apply rotation then position
t_rotate = Geom::Transformation.rotation(ORIGIN, Z_AXIS, 45.degrees)
t_move = Geom::Transformation.new([x, y, z])
group.transformation = t_move * t_rotate
```

```ruby
# Iterate all groups in model
model.active_entities.grep(Sketchup::Group).each do |g|
  puts "#{g.name}: #{g.entityID}"
end
```

## Important Notes
- Always call `.to_f` on Length values before putting them in JSON
- Entity IDs are integers — return them to reference geometry later
- Nested groups: access inner geometry via `group.entities`
- Use `.degrees` to convert degrees to radians: `45.degrees`
- `ORIGIN`, `X_AXIS`, `Y_AXIS`, `Z_AXIS` are predefined constants
