# SKILL: finger_joint
# LEVEL: joint
# DEPENDS: box
# MAKE_SAFE: false
# PARAMS: group_id, finger_count, board_thickness, board_width, axis="y"
# DESCRIPTION: Cut box/finger joints along the end of a board. Creates alternating
#   rectangular fingers and slots. Simpler than dovetails but very strong.
#   Axis parameter controls which direction the fingers run (y or z).
#
# Requires SketchUp Pro solid tools; not supported in SketchUp 2017 Make.
# Returns the entityID of the modified group.

model = Sketchup.active_model
entities = model.active_entities

group_id     = params["group_id"].to_i
finger_count = (params["finger_count"] || 5).to_i
thickness    = params["board_thickness"].to_f
width        = params["board_width"].to_f
axis         = params["axis"] || "y"

group = model.find_entity_by_id(group_id)
raise "Group #{group_id} not found" unless group

finger_width = width / (finger_count * 2 + 1)

model.start_operation('Cut Finger Joints', true)
begin
  finger_count.times do |i|
    # Cut every other slot (the gaps between fingers)
    slot_offset = finger_width * (2 * i + 1)

    cutter = entities.add_group
    if axis == "z"
      face = cutter.entities.add_face(
        [0, 0, slot_offset],
        [thickness, 0, slot_offset],
        [thickness, 0, slot_offset + finger_width],
        [0, 0, slot_offset + finger_width]
      )
      face.pushpull(thickness) if face
    else
      face = cutter.entities.add_face(
        [0, slot_offset, 0],
        [thickness, slot_offset, 0],
        [thickness, slot_offset + finger_width, 0],
        [0, slot_offset + finger_width, 0]
      )
      face.pushpull(thickness) if face
    end

    if group.manifold? && cutter.manifold?
      group = group.subtract(cutter)
    else
      cutter.erase!
    end
  end

  model.commit_operation
  group.entityID
rescue => e
  model.abort_operation
  raise e
end
