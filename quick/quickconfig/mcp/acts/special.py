#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Special tools - amp_reserved_memory, sync_nand_map, execute_quick_config_item

import os
from .base import (
    ToolBase, act_device_tree, act_sys_partition, act_nand_map,
    act_rtos_reserved_memory, act_kernel_defconfig, act_rtos_defconfig,
    PARSER_AVAILABLE, TinaLinuxParser,
)
from quickconfig.mcp.utils import (
    load_buildconfig, quick_config_json_missing, QUICK_CONFIG_MISSING_HINT,
)


class SpecialTools(ToolBase):

    def modify_amp_reserved_memory(self, config: dict) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        kernel_dts_path = env.get('kernel_dts_path')
        if not kernel_dts_path:
            return {"error": "Kernel DTS not found"}
        rtos_path = env.get('rtos_defconfig_path')
        if not rtos_path:
            return {"error": "RTOS project not found"}
        try:
            act = act_rtos_reserved_memory(kernel_dts_path)
            act.update_reserved_memory_layout(config)
            dts_config = act.get_update_reserved_memory_layout_quick_config()
            act_dts = act_device_tree(kernel_dts_path)
            act_dts.parse_dts_cfg(dts_config)
            kernel_lines = act.get_update_reserved_memory_layout_kernel_link_config(config)
            if kernel_lines:
                act_kernel = act_kernel_defconfig(self._build_actuator_env(env))
                act_kernel.parse_kernel_defconfig(kernel_lines)
            rtos_lines = act.get_update_reserved_memory_layout_rtos_link_config(config)
            if rtos_lines:
                act_rtos = act_rtos_defconfig(rtos_path, self._build_actuator_env(env))
                act_rtos.parse_rtos_defconfig(rtos_lines)
            return {"success": True, "message": "Updated AMP reserved memory layout"}
        except Exception as e:
            return {"error": str(e)}

    def sync_nand_map(self, config: dict) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        uboot_dts_path = env.get('uboot_dts_path')
        kernel_dts_path = env.get('kernel_dts_path')
        partition_path = env.get('partition_path')
        if not uboot_dts_path or not kernel_dts_path or not partition_path:
            return {"error": "Required files (uboot DTS, kernel DTS, partition) not found"}
        try:
            act_part = act_sys_partition(partition_path, env)
            items_dict = act_part._get_partition_info()
            act_map = act_nand_map(uboot_dts_path, items_dict)
            nand_info_bootargs = act_map.update_nand_mtdparts(config)
            act_dts = act_device_tree(kernel_dts_path)
            act_dts.parse_dts_cfg(nand_info_bootargs)
            return {"success": True, "message": "Synced NAND map to device tree"}
        except Exception as e:
            return {"error": str(e)}

    def execute_quick_config_item(self, config_name: str, force: bool = False) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        if not PARSER_AVAILABLE:
            return {"error": "Parser not available - import failed"}
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {"error": "No .buildconfig file found"}
        if quick_config_json_missing(buildconfig_path):
            return {"error": QUICK_CONFIG_MISSING_HINT, "config_name": config_name}
        configs = load_buildconfig(buildconfig_path)
        try:
            import argparse
            args = argparse.Namespace(config=config_name, force=force, include=None, gen_dts_base=False)
            parser = TinaLinuxParser(args, configs)
            return {"success": True, "message": f"Executed quick_config item '{config_name}'", "config_name": config_name}
        except SystemExit as e:
            return {"error": f"Execution failed with exit code {e.code}", "config_name": config_name}
        except Exception as e:
            return {"error": str(e), "config_name": config_name}


TOOL_DEFS = [
    {
        "name": "modify_amp_reserved_memory",
        "description": "Modify AMP reserved memory layout. Updates DTS, kernel defconfig, and RTOS defconfig.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "Dict with 'memory_regions' list and optional 'kernel_config_link'/'rtos_config_link'"}
            },
            "required": ["config"]
        },
        "handler": "modify_amp_reserved_memory",
    },
    {
        "name": "sync_nand_map",
        "description": "Sync NAND partition map to device tree bootargs",
        "input_schema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "NAND map configuration (ro_parts data)"}
            },
            "required": ["config"]
        },
        "handler": "sync_nand_map",
    },
    {
        "name": "execute_quick_config_item",
        "description": "Execute a quick_config item by name - WARNING: high-risk operation that modifies multiple SDK files",
        "input_schema": {
            "type": "object",
            "properties": {
                "config_name": {"type": "string", "description": "Name of the quick_config entry to execute"},
                "force": {"type": "boolean", "description": "Force execution without interactive prompts", "default": False}
            },
            "required": ["config_name"]
        },
        "handler": "execute_quick_config_item",
    },
]
