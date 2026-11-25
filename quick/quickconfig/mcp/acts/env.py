#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Env cfg tools - modify and batch modify

from .base import ToolBase, act_env


class EnvCfgTools(ToolBase):

    def modify_env_cfg(self, name: str, value: str = None, method: str = "add",
                       env_type: str = "default") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        env_path = env.get('env_nor_cfg_path' if env_type == 'nor' else 'env_cfg_path')
        if not env_path:
            return {"error": f"env.cfg not found for type '{env_type}'"}
        try:
            val = [{"name": name, "method": method}]
            if method != "del":
                val[0]["val"] = value or ""
            act = act_env(env_path)
            act.parse_env_cfg(val)
            return {"success": True, "message": f"{method} env variable '{name}'"}
        except Exception as e:
            return {"error": str(e)}

    def modify_env_cfg_batch(self, items: list, env_type: str = "default") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        env_path = env.get('env_nor_cfg_path' if env_type == 'nor' else 'env_cfg_path')
        if not env_path:
            return {"error": f"env.cfg not found for type '{env_type}'"}
        try:
            act = act_env(env_path)
            act.parse_env_cfg(items)
            return {"success": True, "message": f"Batch modified env.cfg with {len(items)} items"}
        except Exception as e:
            return {"error": str(e)}


TOOL_DEFS = [
    {
        "name": "modify_env_cfg",
        "description": "Modify env.cfg - add, delete, or append environment variables",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Environment variable name"},
                "value": {"type": "string", "description": "New value (not needed for 'del' method)"},
                "method": {"type": "string", "description": "Method: 'add', 'del', or 'append'", "default": "add"},
                "env_type": {"type": "string", "description": "Type: 'default' or 'nor'", "default": "default"}
            },
            "required": ["name"]
        },
        "handler": "modify_env_cfg",
    },
    {
        "name": "modify_env_cfg_batch",
        "description": "Batch modify env.cfg. Each item has 'name', 'method', and optional 'val'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}, "description": "List of {name, method, val?} dicts"},
                "env_type": {"type": "string", "description": "Type: 'default' or 'nor'", "default": "default"}
            },
            "required": ["items"]
        },
        "handler": "modify_env_cfg_batch",
    },
]
