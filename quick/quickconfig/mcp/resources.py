#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Quick MCP Resources - MCP resource definitions

"""
MCP Resources Implementation
- buildconfig://current - Current build configuration
- device://info - Device information
- quickconfig://entries - Configuration entries
- files://supported - Supported files list
"""

import os
import sys
import json

# Add paths for imports
script_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, script_dir)

from quickconfig.mcp.utils import (
    find_buildconfig,
    load_buildconfig,
    get_device_info,
    get_supported_files,
    get_quick_config_entries_info,
    load_quick_config_json,
    get_supported_config_types,
)


# Resource definitions for MCP registration
RESOURCE_DEFINITIONS = [
    {
        "uri": "buildconfig://current",
        "name": "Current Build Configuration",
        "description": "Current buildconfig data from .buildconfig file",
        "mimeType": "application/json"
    },
    {
        "uri": "device://info",
        "name": "Device Information",
        "description": "Current device information (IC, Board, LinuxDev, etc.)",
        "mimeType": "application/json"
    },
    {
        "uri": "quickconfig://entries",
        "name": "Quick Config Entries",
        "description": "Available quick_config entries list",
        "mimeType": "application/json"
    },
    {
        "uri": "files://supported",
        "name": "Supported Configuration Files",
        "description": "List of supported configuration files with paths",
        "mimeType": "application/json"
    },
    {
        "uri": "configtypes://supported",
        "name": "Supported Config Types",
        "description": "Supported quick_config item types with descriptions",
        "mimeType": "application/json"
    },
    {
        "uri": "quickconfig://content",
        "name": "Quick Config Content",
        "description": "Current device's quick_config.json content",
        "mimeType": "application/json"
    },
]


class MCPResources:
    """MCP Resources handler class"""

    def __init__(self):
        self._buildconfig_path = None

    def _get_buildconfig_path(self) -> str:
        """Get or discover buildconfig path"""
        if self._buildconfig_path is None:
            self._buildconfig_path = find_buildconfig()
        return self._buildconfig_path

    def read_resource(self, uri: str) -> dict:
        """
        Read resource content by URI

        Args:
            uri: Resource URI

        Returns:
            Resource content as dict/string
        """
        if uri == "buildconfig://current":
            return self._get_buildconfig_resource()

        elif uri == "device://info":
            return self._get_device_info_resource()

        elif uri == "quickconfig://entries":
            return self._get_quickconfig_entries_resource()

        elif uri == "files://supported":
            return self._get_supported_files_resource()

        elif uri == "configtypes://supported":
            return self._get_config_types_resource()

        elif uri == "quickconfig://content":
            return self._get_quickconfig_content_resource()

        else:
            return {"error": f"Unknown resource URI: {uri}"}

    def _get_buildconfig_resource(self) -> dict:
        """Get buildconfig resource content"""
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {"error": "No .buildconfig file found", "path": None}

        configs = load_buildconfig(buildconfig_path)
        return {
            "path": buildconfig_path,
            "data": configs
        }

    def _get_device_info_resource(self) -> dict:
        """Get device info resource content"""
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {"error": "No .buildconfig file found"}

        return get_device_info(buildconfig_path)

    def _get_quickconfig_entries_resource(self) -> list:
        """Get quick_config entries resource content"""
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return [{"error": "No .buildconfig file found"}]

        return get_quick_config_entries_info(buildconfig_path)

    def _get_supported_files_resource(self) -> dict:
        """Get supported files resource content"""
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {"error": "No .buildconfig file found"}

        return get_supported_files(buildconfig_path)

    def _get_config_types_resource(self) -> dict:
        """Get supported config types resource content"""
        return get_supported_config_types()

    def _get_quickconfig_content_resource(self) -> dict:
        """Get quick_config.json content resource"""
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {"error": "No .buildconfig file found"}

        return load_quick_config_json(buildconfig_path)


def create_resources_instance() -> MCPResources:
    """Create MCP resources handler instance"""
    return MCPResources()