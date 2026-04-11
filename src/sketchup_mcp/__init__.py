"""Sketchup integration through Model Context Protocol"""

try:
    from importlib.metadata import version
    __version__ = version("sketchup-mcp")
except Exception:
    __version__ = "0.1.17"

from .server import mcp
