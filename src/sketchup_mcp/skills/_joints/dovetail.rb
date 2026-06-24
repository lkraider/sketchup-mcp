# SKILL: dovetail
# LEVEL: joint
# DEPENDS: box
# MAKE_SAFE: false
# PARAMS: board_group_id, tail_count, board_thickness, board_width, pin_angle=14
# DESCRIPTION: Cut dovetail pins into a board end. Creates the classic trapezoidal
#   interlocking pattern used in drawer construction. The tail_count determines how
#   many tails are cut. Pin angle is in degrees (traditionally 14° for hardwood,
#   8° for softwood).
#
# Requires SketchUp Pro solid tools; not supported in SketchUp 2017 Make.
# Returns the entityID of the modified group.

model = Sketchup.active_model
entities = model.active_entities

board_id  = params["board_group_id"].to_i
num_tails = (params["tail_count"] || 3).to_i
thickness = params["board_thickness"].to_f
width     = params["board_width"].to_f
angle_deg = (params["pin_angle"] || 14).to_f

board = model.find_entity_by_id(board_id)
raise "Board group #{board_id} not found" unless board

angle_rad = angle_deg * Math::PI / 180.0
slope = Math.tan(angle_rad)

model.start_operation('Cut Dovetails', true)
begin
  # Calculate tail spacing
  # Each tail has width at narrow end + slope on each side
  total_pins = num_tails + 1  # half-pins at each end
  tail_width = width / (num_tails + total_pins * 0.5)
  pin_width = tail_width * 0.5

  y_offset = 0.0
  cutters = []

  num_tails.times do |i|
    # Position of each tail gap (the waste between tails = the pins on the mating board)
    pin_center_y = pin_width / 2.0 + i * (tail_width + pin_width)

    # Each pin is trapezoidal when viewed from the end
    narrow = pin_width
    wide = pin_width + 2 * thickness * slope

    half_narrow = narrow / 2.0
    half_wide = wide / 2.0
    cy = pin_center_y + pin_width  # skip the half-pin at start

    # Create a trapezoidal cutter
    cutter = entities.add_group
    pts = [
      [0,           cy - half_narrow, 0],
      [thickness,   cy - half_wide,   0],
      [thickness,   cy + half_wide,   0],
      [0,           cy + half_narrow, 0]
    ]
    face = cutter.entities.add_face(pts)
    face.pushpull(thickness) if face

    cutters << cutter
  end

  # Subtract each cutter from the board
  cutters.each do |c|
    if board.manifold? && c.manifold?
      board = board.subtract(c)
    else
      c.erase!
    end
  end

  model.commit_operation
  board.entityID
rescue => e
  model.abort_operation
  raise e
end
