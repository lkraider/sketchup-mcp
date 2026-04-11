# SKILL: material_application
# LEVEL: primitive
# DEPENDS: none
# PARAMS: group_id, material (color name, hex, or [r,g,b]), opacity=1.0, name=nil
# DESCRIPTION: Apply a material/color to all faces of a group. Supports named colors
#   ('Red', 'Oak'), hex strings ('#8B4513'), or RGB arrays ([139,69,19]).
#
# Returns the material name applied.

model = Sketchup.active_model

group_id = params["group_id"].to_i
mat_spec = params["material"]
opacity  = (params["opacity"] || 1.0).to_f
mat_name = params["name"]

entity = model.find_entity_by_id(group_id)
raise "Entity #{group_id} not found" unless entity

model.start_operation('Apply Material', true)
begin
  # Create or find the material
  if mat_spec.is_a?(Array) && mat_spec.length >= 3
    # RGB array
    mat_name ||= "custom_#{mat_spec.join('_')}"
    material = model.materials.add(mat_name)
    material.color = Sketchup::Color.new(mat_spec[0].to_i, mat_spec[1].to_i, mat_spec[2].to_i)
  elsif mat_spec.is_a?(String) && mat_spec.start_with?('#')
    # Hex color
    mat_name ||= "hex_#{mat_spec.gsub('#', '')}"
    material = model.materials.add(mat_name)
    r = mat_spec[1..2].to_i(16)
    g = mat_spec[3..4].to_i(16)
    b = mat_spec[5..6].to_i(16)
    material.color = Sketchup::Color.new(r, g, b)
  else
    # Named color or existing material name
    material = model.materials[mat_spec] || mat_spec
  end

  # Apply opacity if not 1.0
  if material.is_a?(Sketchup::Material) && opacity < 1.0
    material.alpha = opacity
  end

  # Apply to all faces in the group
  faces = entity.entities.grep(Sketchup::Face)
  faces.each do |face|
    face.material = material
    face.back_material = material
  end

  model.commit_operation
  material.is_a?(Sketchup::Material) ? material.display_name : material.to_s
rescue => e
  model.abort_operation
  raise e
end
