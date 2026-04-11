# SKILL: rounded_edge
# LEVEL: primitive
# DEPENDS: none
# PARAMS: group_id, edge_index, radius, segments=8
# DESCRIPTION: Apply a rounded (chamfered) profile along an edge of an existing group
#   using Follow Me. Works on straight edges of solid groups.
#
# Returns the entityID of the modified group.

model = Sketchup.active_model

group_id = params["group_id"].to_i
radius   = params["radius"].to_f
segments = (params["segments"] || 8).to_i
edge_idx = (params["edge_index"] || 0).to_i

entity = model.find_entity_by_id(group_id)
raise "Entity #{group_id} not found" unless entity

model.start_operation('Round Edge', true)
begin
  edges = entity.entities.grep(Sketchup::Edge)
  raise "Edge index #{edge_idx} out of range (#{edges.length} edges)" if edge_idx >= edges.length

  target_edge = edges[edge_idx]

  # Create arc profile perpendicular to edge at its start point
  start_pt = target_edge.start.position
  edge_vec = target_edge.line[1].normalize

  # Build a small arc profile at the edge start
  # The arc is in the plane perpendicular to the edge direction
  perp1 = edge_vec.axes[0]
  perp2 = edge_vec.axes[1]

  arc_center = start_pt.offset(perp1, -radius)
  arc_edges = entity.entities.add_arc(
    arc_center, perp1, edge_vec, radius,
    0, Math::PI / 2, segments
  )
  # Close the profile
  profile_face = nil
  arc_start = arc_edges.first.start.position
  arc_end = arc_edges.last.end.position
  entity.entities.add_line(arc_end, arc_center)
  entity.entities.add_line(arc_center, arc_start)

  # Find the profile face
  profile_face = arc_edges.first.faces.find { |f| f.edges.length > 2 }
  raise "Could not create profile face for rounding" unless profile_face

  profile_face.followme([target_edge])

  model.commit_operation
  entity.entityID
rescue => e
  model.abort_operation
  raise e
end
