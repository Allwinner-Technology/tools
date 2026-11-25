#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Query tools - device info, buildconfig, quick_config entries, files, config types

from .base import ToolBase
from quickconfig.mcp.utils import (
    load_buildconfig, get_device_info, get_supported_files,
    get_quick_config_entries_info, load_quick_config_json, get_supported_config_types,
    quick_config_json_missing, QUICK_CONFIG_MISSING_HINT,
)


class QueryTools(ToolBase):

    def get_current_device(self) -> dict:
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {"error": "No .buildconfig file found"}
        return get_device_info(buildconfig_path)

    def get_buildconfig_data(self, key: str = None) -> dict:
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {"error": "No .buildconfig file found"}
        configs = load_buildconfig(buildconfig_path)
        if key:
            value = configs.get(key)
            if value is None:
                return {"error": f"Key '{key}' not found"}
            return {"key": key, "value": value}
        return configs

    def get_quick_config_entries(self) -> list:
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return [{"error": "No .buildconfig file found"}]
        if quick_config_json_missing(buildconfig_path):
            return [{"error": QUICK_CONFIG_MISSING_HINT}]
        return get_quick_config_entries_info(buildconfig_path)

    def get_supported_files(self) -> dict:
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {"error": "No .buildconfig file found"}
        return get_supported_files(buildconfig_path)

    def get_quick_config_content(self) -> dict:
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {"error": "No .buildconfig file found"}
        if quick_config_json_missing(buildconfig_path):
            return {"error": QUICK_CONFIG_MISSING_HINT}
        return load_quick_config_json(buildconfig_path)

    def get_supported_config_types(self) -> dict:
        return get_supported_config_types()


TOOL_DEFS = [
    {
        "name": "get_current_device",
        "description": "Get current device information from buildconfig (IC, Board, LinuxDev, etc.)",
        "input_schema": {"type": "object", "properties": {}, "required": []},
        "handler": "get_current_device",
    },
    {
        "name": "get_buildconfig_data",
        "description": "Get buildconfig configuration data, optionally for a specific key",
        "input_schema": {
            "type": "object",
            "properties": {"key": {"type": "string", "description": "Optional specific key to retrieve"}},
            "required": []
        },
        "handler": "get_buildconfig_data",
    },
    {
        "name": "get_quick_config_entries",
        "description": "Get available quick_config entries with descriptions",
        "input_schema": {"type": "object", "properties": {}, "required": []},
        "handler": "get_quick_config_entries",
    },
    {
        "name": "get_supported_files",
        "description": "Get supported configuration files with their current paths",
        "input_schema": {"type": "object", "properties": {}, "required": []},
        "handler": "get_supported_files",
    },
    {
        "name": "get_quick_config_content",
        "description": "Get current device's quick_config.json content",
        "input_schema": {"type": "object", "properties": {}, "required": []},
        "handler": "get_quick_config_content",
    },
    {
        "name": "get_supported_config_types",
        "description": "Get supported quick_config item types with descriptions",
        "input_schema": {"type": "object", "properties": {}, "required": []},
        "handler": "get_supported_config_types",
    },
]
