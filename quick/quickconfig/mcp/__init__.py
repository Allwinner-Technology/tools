#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Quick MCP Package

from .server import main, mcp
from .acts import ALL_TOOL_DEFS, get_tool_registry
from .resources import MCPResources, RESOURCE_DEFINITIONS
from .utils import (
    find_buildconfig,
    load_buildconfig,
    get_device_info,
    get_supported_files,
    get_quick_config_entries_info,
    load_quick_config_json,
)

__all__ = [
    "main",
    "mcp",
    "ALL_TOOL_DEFS",
    "get_tool_registry",
    "MCPResources",
    "RESOURCE_DEFINITIONS",
    "find_buildconfig",
    "load_buildconfig",
    "get_device_info",
    "get_supported_files",
    "get_quick_config_entries_info",
    "load_quick_config_json",
]
