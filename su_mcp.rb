require 'sketchup.rb'
require 'extensions.rb'
require 'json'
require 'socket'

module SU_MCP
  unless file_loaded?(__FILE__)
    ex = SketchupExtension.new('AA SketchUp MCP', 'su_mcp/su_mcp/main')
    ex.description = 'MCP server for SketchUp that allows AI agents to control and manipulate scenes'
    ex.version     = '0.1.17'
    ex.copyright   = '2024-2026'
    Sketchup.register_extension(ex, true)
    file_loaded(__FILE__)
  end
end 