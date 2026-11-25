#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# BoardConfig tools - modify, batch modify, item modify

import os
from .base import ToolBase, act_board_config


class BoardConfigTools(ToolBase):

    def modify_board_config(self, key: str, value: str = None, operation: str = "set",
                            config_type: str = "BoardConfig") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        bc_path = env.get('boardconfig_nor_path' if config_type == 'BoardConfig_nor' else 'boardconfig_path')
        if not bc_path or not os.path.exists(bc_path):
            return {"error": f"BoardConfig not found for type '{config_type}'"}
        try:
            act = act_board_config(bc_path)
            act.parse_board_cfg({key: value})
            if value is None or operation == "del":
                return {"success": True, "message": f"Deleted {key} from {config_type}"}
            return {"success": True, "message": f"Set {key} = {value} in {config_type}"}
        except Exception as e:
            return {"error": str(e)}

    def modify_board_config_batch(self, config: dict, config_type: str = "BoardConfig") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        bc_path = env.get('boardconfig_nor_path' if config_type == 'BoardConfig_nor' else 'boardconfig_path')
        if not bc_path or not os.path.exists(bc_path):
            return {"error": f"BoardConfig not found for type '{config_type}'"}
        try:
            act = act_board_config(bc_path)
            act.parse_board_cfg(config)
            return {"success": True, "message": f"Batch modified {config_type} with {len(config)} keys"}
        except Exception as e:
            return {"error": str(e)}

    def modify_board_config_item(self, key: str, items: dict,
                                 config_type: str = "BoardConfigItem") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        bc_path = env.get('boardconfig_nor_path' if config_type == 'BoardConfigItem_nor' else 'boardconfig_path')
        if not bc_path or not os.path.exists(bc_path):
            return {"error": f"BoardConfig not found for type '{config_type}'"}
        try:
            act = act_board_config(bc_path)
            act.parse_board_multi_string_cfg({key: items})
            return {"success": True, "message": f"Modified BoardConfigItem '{key}'"}
        except Exception as e:
            return {"error": str(e)}


TOOL_DEFS = [
    {
        "name": "modify_board_config",
        "description": "Modify BoardConfig.mk - set or delete a configuration key",
        "input_schema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Configuration key (e.g. 'LICHEE_FLASH')"},
                "value": {"type": "string", "description": "New value (omit or null to delete)"},
                "operation": {"type": "string", "description": "Operation: 'set' or 'del'", "default": "set"},
                "config_type": {"type": "string", "description": "Type: 'BoardConfig' or 'BoardConfig_nor'", "default": "BoardConfig"}
            },
            "required": ["key"]
        },
        "handler": "modify_board_config",
    },
    {
        "name": "modify_board_config_batch",
        "description": "Batch modify BoardConfig.mk. Value=null to delete key.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "Dict of key-value pairs. Use null value to delete."},
                "config_type": {"type": "string", "description": "Type: 'BoardConfig' or 'BoardConfig_nor'", "default": "BoardConfig"}
            },
            "required": ["config"]
        },
        "handler": "modify_board_config_batch",
    },
    {
        "name": "modify_board_config_item",
        "description": "Modify BoardConfig multi-string item (add/remove sub-items from a key's value)",
        "input_schema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Board config key (e.g. 'LICHEE_SPL_BOARD_MK')"},
                "items": {"type": "object", "description": "Dict of sub-item: true to add, null to remove"},
                "config_type": {"type": "string", "description": "Type: 'BoardConfigItem' or 'BoardConfigItem_nor'", "default": "BoardConfigItem"}
            },
            "required": ["key", "items"]
        },
        "handler": "modify_board_config_item",
    },
]
