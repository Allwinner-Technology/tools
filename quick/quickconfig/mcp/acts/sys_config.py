#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# sys_config tools - modify and batch modify

import os
from .base import ToolBase, act_sys_config


class SysConfigTools(ToolBase):

    def modify_sys_config(self, mainkey: str, subkey: str, value: str = "",
                          operation: str = "set", config_type: str = "sysconfig") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        if config_type == 'rtos_sysconfig':
            sysconfig_path = env.get('rtos_sysconfig_path')
            if not sysconfig_path:
                return {"error": "RTOS sys_config.fex not found"}
        else:
            sysconfig_path = env.get('sysconfig_path')
        if not sysconfig_path or not os.path.exists(sysconfig_path):
            return {"error": f"sys_config.fex not found at {sysconfig_path}"}
        try:
            act = act_sys_config(sysconfig_path)
            if operation == "set":
                act.set_config_value(mainkey, subkey, value)
                return {"success": True, "message": f"Set {mainkey}.{subkey} = {value}"}
            elif operation == "del":
                act.del_config_value(mainkey, subkey)
                return {"success": True, "message": f"Deleted {mainkey}.{subkey}"}
            else:
                return {"error": f"Unknown operation: {operation}"}
        except Exception as e:
            return {"error": str(e)}

    def modify_sys_config_batch(self, config: dict, config_type: str = "sysconfig") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        if config_type == 'rtos_sysconfig':
            sysconfig_path = env.get('rtos_sysconfig_path')
            if not sysconfig_path:
                return {"error": "RTOS sys_config.fex not found"}
        else:
            sysconfig_path = env.get('sysconfig_path')
        if not sysconfig_path or not os.path.exists(sysconfig_path):
            return {"error": f"sys_config.fex not found at {sysconfig_path}"}
        try:
            act = act_sys_config(sysconfig_path)
            act.parse_sysconfig(config)
            return {"success": True, "message": f"Batch modified sys_config with {len(config)} sections"}
        except Exception as e:
            return {"error": str(e)}


TOOL_DEFS = [
    {
        "name": "modify_sys_config",
        "description": "Modify sys_config.fex file - set or delete a single configuration value",
        "input_schema": {
            "type": "object",
            "properties": {
                "mainkey": {"type": "string", "description": "Main key (section name, e.g. 'uart0')"},
                "subkey": {"type": "string", "description": "Sub key (parameter name, e.g. 'uart_used')"},
                "value": {"type": "string", "description": "New value to set"},
                "operation": {"type": "string", "description": "Operation: 'set' or 'del'", "default": "set"},
                "config_type": {"type": "string", "description": "Config type: 'sysconfig' or 'rtos_sysconfig'", "default": "sysconfig"}
            },
            "required": ["mainkey", "subkey"]
        },
        "handler": "modify_sys_config",
    },
    {
        "name": "modify_sys_config_batch",
        "description": "Batch modify sys_config.fex using parse_sysconfig format. Supports del_property key.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "Dict with mainkey -> {subkey: val} format. Use 'del_property' key for deletions."},
                "config_type": {"type": "string", "description": "Config type: 'sysconfig' or 'rtos_sysconfig'", "default": "sysconfig"}
            },
            "required": ["config"]
        },
        "handler": "modify_sys_config_batch",
    },
]
