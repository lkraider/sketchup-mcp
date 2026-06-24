# SKILL: mortise_tenon
# LEVEL: joint
# DEPENDS: box
# MAKE_SAFE: false
# PARAMS: mortise_group_id, tenon_group_id, width, height, depth, position
# DESCRIPTION: Create a mortise-and-tenon joint between two groups. Cuts a mortise
#   (rectangular hole) in the first group and adds a tenon (rectangular protrusion)
#   to the second group. Both groups must be manifold solids.
#
# The position parameter specifies where the joint center is on the mortise group face.
# Requires SketchUp Pro solid tools; not supported in SketchUp 2017 Make.
# Returns { mortise_id: entityID, tenon_id: entityID }.

model = Sketchup.active_model
entities = model.active_entities

mortise_id = params["mortise_group_id"].to_i
tenon_id   = params["tenon_group_id"].to_i
jw = params["width"].to_f     # joint width
jh = params["height"].to_f    # joint height
jd = params["depth"].to_f     # joint depth (penetration)
pos = params["position"].map(&:to_f)  # [x, y, z] center of joint

mortise_group = model.find_entity_by_id(mortise_id)
tenon_group   = model.find_entity_by_id(tenon_id)
raise "Mortise group #{mortise_id} not found" unless mortise_group
raise "Tenon group #{tenon_id} not found" unless tenon_group

model.start_operation('Mortise & Tenon Joint', true)
begin
  # Create the mortise (hole) — a cutting box subtracted from the mortise group
  half_w = jw / 2.0
  half_h = jh / 2.0

  cutter = entities.add_group
  face = cutter.entities.add_face(
    [pos[0] - half_w, pos[1], pos[2] - half_h],
    [pos[0] + half_w, pos[1], pos[2] - half_h],
    [pos[0] + half_w, pos[1], pos[2] + half_h],
    [pos[0] - half_w, pos[1], pos[2] + half_h]
  )
  face.pushpull(-jd)

  # Subtract from mortise group (creates the hole)
  raise "Mortise group is not manifold" unless mortise_group.manifold?
  raise "Cutter is not manifold" unless cutter.manifold?
  mortise_group.subtract(cutter)

  # Create the tenon (protrusion) — a box added to the tenon group
  tenon_block = entities.add_group
  face2 = tenon_block.entities.add_face(
    [pos[0] - half_w, pos[1], pos[2] - half_h],
    [pos[0] + half_w, pos[1], pos[2] - half_h],
    [pos[0] + half_w, pos[1], pos[2] + half_h],
    [pos[0] - half_w, pos[1], pos[2] + half_h]
  )
  face2.pushpull(jd)

  raise "Tenon group is not manifold" unless tenon_group.manifold?
  raise "Tenon block is not manifold" unless tenon_block.manifold?
  tenon_group.union(tenon_block)

  model.commit_operation
  { mortise_id: mortise_group.entityID, tenon_id: tenon_group.entityID }
rescue => e
  model.abort_operation
  raise e
end
