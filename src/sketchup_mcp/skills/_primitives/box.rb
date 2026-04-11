# SKILL: box
# LEVEL: primitive
# DEPENDS: none
# PARAMS: width, depth, height, position=[0,0,0], material=nil
# DESCRIPTION: Create a solid box (rectangular prism) as a group.
#
# Returns the entityID of the created group.

model = Sketchup.active_model
entities = model.active_entities

width  = params["width"].to_f
depth  = params["depth"].to_f
height = params["height"].to_f
pos    = params["position"] || [0, 0, 0]
mat    = params["material"]

model.start_operation('Create Box', true)
begin
  group = entities.add_group
  face = group.entities.add_face(
    [0, 0, 0], [width, 0, 0],
    [width, depth, 0], [0, depth, 0]
  )
  face.pushpull(height)

  if pos != [0, 0, 0]
    group.transformation = Geom::Transformation.new(pos.map(&:to_f))
  end

  if mat
    group.entities.grep(Sketchup::Face).each { |f| f.material = mat }
  end

  group.name = "box_#{group.entityID}"
  model.commit_operation
  group.entityID
rescue => e
  model.abort_operation
  raise e
end
