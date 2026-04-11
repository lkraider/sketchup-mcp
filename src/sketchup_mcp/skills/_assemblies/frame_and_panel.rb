# SKILL: frame_and_panel
# LEVEL: assembly
# DEPENDS: box
# PARAMS: width, height, frame_width=2, frame_thickness=1, panel_thickness=0.5, panel_inset=0.25, position=[0,0,0], material=nil
# DESCRIPTION: Create a frame-and-panel assembly (common in cabinet doors, side panels).
#   The frame is four rails/stiles surrounding a thinner inset panel. The panel sits
#   in a groove (simulated by insetting it behind the frame face).
#
# Returns { frame_id: entityID, panel_id: entityID }.

model = Sketchup.active_model
entities = model.active_entities

w  = params["width"].to_f
h  = params["height"].to_f
fw = (params["frame_width"] || 2).to_f
ft = (params["frame_thickness"] || 1).to_f
pt = (params["panel_thickness"] || 0.5).to_f
pi = (params["panel_inset"] || 0.25).to_f
pos = (params["position"] || [0, 0, 0]).map(&:to_f)
mat = params["material"]

model.start_operation('Frame and Panel', true)
begin
  # Create frame as a group with a rectangular hole in the middle
  frame = entities.add_group

  # Outer rectangle
  outer = frame.entities.add_face(
    [0, 0, 0], [w, 0, 0], [w, 0, h], [0, 0, h]
  )

  # Inner rectangle (creates the hole)
  inner = frame.entities.add_face(
    [fw, 0, fw], [w - fw, 0, fw],
    [w - fw, 0, h - fw], [fw, 0, h - fw]
  )

  # Push the outer face (frame border) forward
  # The outer face is the one NOT inside the inner rectangle
  outer_face = frame.entities.grep(Sketchup::Face).find { |f|
    f.area > inner.area rescue false
  } || outer
  outer_face.pushpull(ft) if outer_face

  frame.name = "frame"

  # Create the inset panel
  panel = entities.add_group
  panel_w = w - 2 * fw + 2 * pi  # slightly overlaps into groove
  panel_h = h - 2 * fw + 2 * pi
  panel_x = fw - pi
  panel_z = fw - pi
  panel_y = (ft - pt) / 2.0  # centered in frame thickness

  face_p = panel.entities.add_face(
    [panel_x, panel_y, panel_z],
    [panel_x + panel_w, panel_y, panel_z],
    [panel_x + panel_w, panel_y, panel_z + panel_h],
    [panel_x, panel_y, panel_z + panel_h]
  )
  face_p.pushpull(pt) if face_p
  panel.name = "panel"

  # Apply material
  if mat
    [frame, panel].each do |grp|
      grp.entities.grep(Sketchup::Face).each { |f| f.material = mat }
    end
  end

  # Position
  if pos != [0, 0, 0]
    t = Geom::Transformation.new(pos)
    frame.transformation = t
    panel.transformation = t * panel.transformation
  end

  model.commit_operation
  { frame_id: frame.entityID, panel_id: panel.entityID }
rescue => e
  model.abort_operation
  raise e
end
