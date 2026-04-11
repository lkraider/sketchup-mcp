# SKILL: leg_assembly
# LEVEL: assembly
# DEPENDS: box
# PARAMS: leg_width, leg_depth, leg_height, apron_height=3, apron_thickness=1, inset=0, position=[0,0,0], material=nil
# DESCRIPTION: Create a single table/chair leg with attached apron stubs on two sides.
#   The apron stubs extend in the +X and +Y directions, ready to connect to rails.
#   Use four of these (mirrored) to form a complete leg-and-apron subframe.
#
# Returns { leg_id: entityID, apron_x_id: entityID, apron_y_id: entityID }.

model = Sketchup.active_model
entities = model.active_entities

lw = params["leg_width"].to_f
ld = params["leg_depth"].to_f
lh = params["leg_height"].to_f
ah = (params["apron_height"] || 3).to_f
at = (params["apron_thickness"] || 1).to_f
inset = (params["inset"] || 0).to_f
pos = (params["position"] || [0, 0, 0]).map(&:to_f)
mat = params["material"]

model.start_operation('Leg Assembly', true)
begin
  # Create the leg
  leg = entities.add_group
  face = leg.entities.add_face(
    [0, 0, 0], [lw, 0, 0], [lw, ld, 0], [0, ld, 0]
  )
  face.pushpull(lh)
  leg.name = "leg"

  # Create apron stub in X direction (attached to leg top)
  apron_x = entities.add_group
  apron_z = lh - ah - inset  # top of apron sits below tabletop
  face_x = apron_x.entities.add_face(
    [lw, 0, apron_z], [lw + 6, 0, apron_z],
    [lw + 6, at, apron_z], [lw, at, apron_z]
  )
  face_x.pushpull(ah) if face_x
  apron_x.name = "apron_stub_x"

  # Create apron stub in Y direction
  apron_y = entities.add_group
  face_y = apron_y.entities.add_face(
    [0, ld, apron_z], [at, ld, apron_z],
    [at, ld + 6, apron_z], [0, ld + 6, apron_z]
  )
  face_y.pushpull(ah) if face_y
  apron_y.name = "apron_stub_y"

  # Apply material
  if mat
    [leg, apron_x, apron_y].each do |grp|
      grp.entities.grep(Sketchup::Face).each { |f| f.material = mat }
    end
  end

  # Position the whole assembly
  if pos != [0, 0, 0]
    t = Geom::Transformation.new(pos)
    [leg, apron_x, apron_y].each { |grp| grp.transformation = t * grp.transformation }
  end

  model.commit_operation
  { leg_id: leg.entityID, apron_x_id: apron_x.entityID, apron_y_id: apron_y.entityID }
rescue => e
  model.abort_operation
  raise e
end
