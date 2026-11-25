#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Quick MCP Server - MCP service main entry

import os
import sys

# Add pylib paths FIRST before any other imports
script_dir = os.path.dirname(os.path.abspath(__file__))
pylib_path = os.path.abspath(os.path.join(script_dir, '../../pylib'))
sys.path.insert(0, os.path.join(pylib_path, 'json5-0.9.25'))
sys.path.insert(0, os.path.join(script_dir, '..'))

from quickconfig.mcp.sdk import FastMCP, Tool, Resource
from quickconfig.mcp.acts import ALL_TOOL_DEFS, get_tool_registry
from quickconfig.mcp.resources import MCPResources, RESOURCE_DEFINITIONS
from quickconfig.mcp.utils import find_buildconfig

# Create FastMCP server instance
mcp = FastMCP(name="quick-mcp", version="1.0.0")

# ========== Auto-register all tools from acts/ modules ==========
registry = get_tool_registry()
for tool_def in ALL_TOOL_DEFS:
    inst, method_name = registry[tool_def['name']]
    handler = getattr(inst, method_name)
    mcp.register_tool(
        Tool(name=tool_def['name'], description=tool_def['description'],
             input_schema=tool_def.get('input_schema', {"type": "object", "properties": {}, "required": []})),
        handler
    )

# ========== Register Resources ==========
resources_handler = MCPResources()

for rdef in RESOURCE_DEFINITIONS:
    uri = rdef["uri"]

    def _make_resource_handler(u):
        def handler():
            return resources_handler.read_resource(u)
        return handler

    mcp.register_resource(
        Resource(uri=uri, name=rdef["name"], description=rdef["description"],
                 mime_type=rdef.get("mimeType")),
        _make_resource_handler(uri)
    )

# ========== Server Entry Point ==========

def main():
    """Main entry point for MCP server"""
    print(f"[quick-mcp] cwd: {os.getcwd()}", file=sys.stderr)
    print(f"[quick-mcp] script: {os.path.abspath(__file__)}", file=sys.stderr)

    buildconfig_path = find_buildconfig()
    if buildconfig_path:
        print(f"[quick-mcp] Found buildconfig: {buildconfig_path}", file=sys.stderr)
    else:
        print("[quick-mcp] Warning: No .buildconfig file found", file=sys.stderr)

    print(f"[quick-mcp] Registered {len(ALL_TOOL_DEFS)} tools, {len(RESOURCE_DEFINITIONS)} resources", file=sys.stderr)
    mcp.run()


if __name__ == "__main__":
    main()
