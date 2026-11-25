#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Boot tools - bootpkg, boot0, openwrt_makefile

import os
from .base import ToolBase, act_parse_bootpkg, act_boot0, act_openwrt_makefile


class BootTools(ToolBase):

    def modify_bootpkg(self, item: str, value: str = None, operation: str = "set",
                       pkg_type: str = "default") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        bootpkg_path = env.get('bootpkg_nor_path' if pkg_type == 'nor' else 'bootpkg_path')
        if not bootpkg_path or not os.path.exists(bootpkg_path):
            return {"error": f"Boot package config not found for type '{pkg_type}'"}
        try:
            act = act_parse_bootpkg(bootpkg_path)
            if operation == "set":
                if value is None:
                    return {"error": "value required for 'set' operation"}
                act.set_bootpkg('set', item, value)
                return {"success": True, "message": f"Set bootpkg item '{item}' = '{value}'"}
            elif operation == "enable":
                act.set_bootpkg('enable', item)
                return {"success": True, "message": f"Enabled bootpkg item '{item}'"}
            elif operation == "disable":
                act.set_bootpkg('disable', item)
                return {"success": True, "message": f"Disabled bootpkg item '{item}'"}
            else:
                return {"error": f"Unknown operation: {operation}"}
        except Exception as e:
            return {"error": str(e)}

    def modify_bootpkg_batch(self, config: dict, pkg_type: str = "default") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        bootpkg_path = env.get('bootpkg_nor_path' if pkg_type == 'nor' else 'bootpkg_path')
        if not bootpkg_path or not os.path.exists(bootpkg_path):
            return {"error": f"Boot package config not found for type '{pkg_type}'"}
        try:
            act = act_parse_bootpkg(bootpkg_path)
            act.parse_bootpkg(config)
            return {"success": True, "message": f"Batch modified bootpkg with {len(config)} items"}
        except Exception as e:
            return {"error": str(e)}

    def modify_boot0_config(self, config: dict) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        boot0_path = env.get('boot0_path')
        if not boot0_path:
            return {"error": "Boot0 config directory not found"}
        try:
            act = act_boot0(boot0_path)
            act.parse_boot0_config(config)
            return {"success": True, "message": f"Modified boot0 config in {list(config.keys())}"}
        except Exception as e:
            return {"error": str(e)}

    def modify_openwrt_makefile(self, config: dict) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        makefile_path = env.get('openwrt_board_makefile')
        if not makefile_path:
            return {"error": "OpenWrt board Makefile not found"}
        try:
            act = act_openwrt_makefile(makefile_path)
            act.parse_openwrt_board_makefile(config)
            return {"success": True, "message": f"Modified OpenWrt Makefile with {len(config)} keys"}
        except Exception as e:
            return {"error": str(e)}


TOOL_DEFS = [
    {
        "name": "modify_bootpkg",
        "description": "Modify boot_package.cfg - set, enable, or disable items",
        "input_schema": {
            "type": "object",
            "properties": {
                "item": {"type": "string", "description": "Boot package item name"},
                "value": {"type": "string", "description": "New value (for 'set' operation)"},
                "operation": {"type": "string", "description": "Operation: 'set', 'enable', 'disable'", "default": "set"},
                "pkg_type": {"type": "string", "description": "Type: 'default' or 'nor'", "default": "default"}
            },
            "required": ["item"]
        },
        "handler": "modify_bootpkg",
    },
    {
        "name": "modify_bootpkg_batch",
        "description": "Batch modify boot_package.cfg. Format: {item_name: val} or {item_name-enable: 0/1}",
        "input_schema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "Dict with item_name: val or item_name-enable: 0/1"},
                "pkg_type": {"type": "string", "description": "Type: 'default' or 'nor'", "default": "default"}
            },
            "required": ["config"]
        },
        "handler": "modify_bootpkg_batch",
    },
    {
        "name": "modify_boot0_config",
        "description": "Modify boot0 configuration files. Format: {filename: {key: value}} where value can be string, bool, or null.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "Dict with filename -> {key: value}. Value: string=set, true=enable, false=disable, null=comment out"}
            },
            "required": ["config"]
        },
        "handler": "modify_boot0_config",
    },
    {
        "name": "modify_openwrt_makefile",
        "description": "Modify OpenWrt board Makefile key-value pairs (e.g. ARCH, CPU_TYPE)",
        "input_schema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "Dict of key-value pairs (e.g. {\"ARCH\": \"riscv\", \"CPU_TYPE\": \"xuantie\"})"}
            },
            "required": ["config"]
        },
        "handler": "modify_openwrt_makefile",
    },
]
