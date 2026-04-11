# SKILL: cylinder
# LEVEL: primitive
# DEPENDS: none
# PARAMS: radius, height, segments=24, position=[0,0,0], material=nil
# DESCRIPTION: Create a solid cylinder as a group.
#
# Returns the entityID of the created group.

model = Sketchup.active_model
entities = model.active_entities

radius   = params["radius"].to_f
height   = params["height"].to_f
segments = (params["segments"] || 24).to_i
pos      = params["position"] || [0, 0, 0]
mat      = params["material"]

model.start_operation('Create Cylinder', true)
begin
  group = entities.add_group
  center = Geom::Point3d.new(0, 0, 0)
  normal = Geom::Vector3d.new(0, 0, 1)

  circle_edges = group.entities.add_circle(center, normal, radius, segments)
  face = circle_edges.first.faces.first
  face.pushpull(height)

  if pos != [0, 0, 0]
    group.transformation = Geom::Transformation.new(pos.map(&:to_f))
  end

  if mat
    group.entities.grep(Sketchup::Face).each { |f| f.material = mat }
  end

  group.name = "cylinder_#{group.entityID}"
  model.commit_operation
  group.entityID
rescue => e
  model.abort_operation
  raise e
end
