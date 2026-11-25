#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Defconfig tools - kernel, kernel_recovery, uboot, openwrt, rtos

import os
from .base import (
    ToolBase, act_kernel_defconfig, act_common_defconfig,
    act_uboot_defconfig, act_openwrt_defconfig, act_rtos_defconfig,
)


class DefconfigTools(ToolBase):

    def modify_kernel_defconfig(self, config_items: list) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        if not env.get('kernel_defconf') or not os.path.exists(env['kernel_defconf']):
            return {"error": "Kernel defconfig not found"}
        try:
            act = act_kernel_defconfig(self._build_actuator_env(env))
            act.parse_kernel_defconfig(config_items)
            return {"success": True, "message": f"Modified kernel defconfig with {len(config_items)} items"}
        except Exception as e:
            return {"error": str(e)}

    def modify_kernel_recovery_defconfig(self, config_items: list) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        defconf = env.get('kernel_recovery_defconf')
        if not defconf:
            return {"error": "Kernel recovery defconfig not found"}
        try:
            act = act_common_defconfig(defconf, self._build_actuator_env(env))
            act.parse_common_defconfig(config_items)
            return {"success": True, "message": f"Modified kernel recovery defconfig with {len(config_items)} items"}
        except Exception as e:
            return {"error": str(e)}

    def modify_uboot_defconfig(self, config_items: list, defconfig_type: str = "uboot") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        uboot_path = env.get(f'{defconfig_type}_defconfig_path')
        if not uboot_path:
            return {"error": f"U-Boot defconfig not found for type '{defconfig_type}'"}
        try:
            act = act_uboot_defconfig(uboot_path, self._build_actuator_env(env))
            act.parse_uboot_defconfig(config_items)
            return {"success": True, "message": f"Modified {defconfig_type} defconfig with {len(config_items)} items"}
        except Exception as e:
            return {"error": str(e)}

    def modify_openwrt_defconfig(self, config_items: list) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        defconfig = env.get('openwrt_defconfig')
        if not defconfig:
            return {"error": "OpenWrt defconfig not found"}
        try:
            act = act_openwrt_defconfig(defconfig, self._build_actuator_env(env))
            act.parse_openwrt_defconfig(env.get('openwrt_search_path', []), env.get('openwrt_dir', ''), config_items)
            return {"success": True, "message": f"Modified OpenWrt defconfig with {len(config_items)} items"}
        except Exception as e:
            return {"error": str(e)}

    def modify_rtos_defconfig(self, config_items: list) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        rtos_path = env.get('rtos_defconfig_path')
        if not rtos_path:
            return {"error": "RTOS project not found or defconfig not available"}
        try:
            act = act_rtos_defconfig(rtos_path, self._build_actuator_env(env))
            act.parse_rtos_defconfig(config_items)
            return {"success": True, "message": f"Modified RTOS defconfig with {len(config_items)} items"}
        except Exception as e:
            return {"error": str(e)}


TOOL_DEFS = [
    {
        "name": "modify_kernel_defconfig",
        "description": "Modify kernel defconfig. Accepts config strings or fragment filenames.",
        "input_schema": {
            "type": "object",
            "properties": {"config_items": {"type": "array", "items": {"type": "string"}, "description": "List of config strings or fragment filenames"}},
            "required": ["config_items"]
        },
        "handler": "modify_kernel_defconfig",
    },
    {
        "name": "modify_kernel_recovery_defconfig",
        "description": "Modify kernel recovery defconfig. Accepts config strings or fragment filenames.",
        "input_schema": {
            "type": "object",
            "properties": {"config_items": {"type": "array", "items": {"type": "string"}, "description": "List of config strings or fragment filenames"}},
            "required": ["config_items"]
        },
        "handler": "modify_kernel_recovery_defconfig",
    },
    {
        "name": "modify_uboot_defconfig",
        "description": "Modify U-Boot defconfig. Accepts config strings or fragment filenames.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config_items": {"type": "array", "items": {"type": "string"}, "description": "List of config strings or fragment filenames"},
                "defconfig_type": {"type": "string", "description": "Type: 'uboot', 'uboot_nor', or 'uboot_efex'", "default": "uboot"}
            },
            "required": ["config_items"]
        },
        "handler": "modify_uboot_defconfig",
    },
    {
        "name": "modify_openwrt_defconfig",
        "description": "Modify OpenWrt defconfig. Accepts config strings or fragment filenames.",
        "input_schema": {
            "type": "object",
            "properties": {"config_items": {"type": "array", "items": {"type": "string"}, "description": "List of config strings or fragment filenames"}},
            "required": ["config_items"]
        },
        "handler": "modify_openwrt_defconfig",
    },
    {
        "name": "modify_rtos_defconfig",
        "description": "Modify RTOS defconfig. Accepts config strings or fragment filenames.",
        "input_schema": {
            "type": "object",
            "properties": {"config_items": {"type": "array", "items": {"type": "string"}, "description": "List of config strings or fragment filenames"}},
            "required": ["config_items"]
        },
        "handler": "modify_rtos_defconfig",
    },
]
