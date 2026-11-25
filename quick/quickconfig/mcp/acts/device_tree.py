#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Device tree tools - query, modify, batch modify, bootargs

import os
from .base import ToolBase, act_device_tree


class DeviceTreeTools(ToolBase):

    def query_device_tree(self, node_name: str, property_name: str = None,
                          dts_type: str = "kernel") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        dts_path = self._resolve_dts_path(env, dts_type)
        if not dts_path or not os.path.exists(dts_path):
            return {"error": f"{dts_type} DTS file not found"}
        try:
            act = act_device_tree(dts_path)
            tree = act.parse_dts()
            from quickconfig.actuator.device_tree import dts_find_node
            linenum = dts_find_node(tree, node_name)
            if linenum == 0:
                return {"error": f"Node '{node_name}' not found"}
            node = tree[linenum]
            result = {"node": node_name, "start_line": node.get('start'), "end_line": node.get('end')}
            if property_name:
                props = node.get('property', {})
                if property_name not in props:
                    return {"error": f"Property '{property_name}' not found in node '{node_name}'"}
                result["property"] = property_name
                result["value"] = props[property_name].get('val')
            else:
                result["properties"] = {k: v.get('val') for k, v in node.get('property', {}).items()}
            return result
        except Exception as e:
            return {"error": str(e)}

    def generate_dts_base(self, nodes: list = None, nodes_with_subnodes: list = None,
                          dts_type: str = "kernel") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        dts_path = self._resolve_dts_path(env, dts_type)
        if not dts_path or not os.path.exists(dts_path):
            return {"error": f"{dts_type} DTS file not found"}
        try:
            act = act_device_tree(dts_path)
            v1 = {}
            if nodes:
                v1["nodes"] = nodes
            if nodes_with_subnodes:
                v1["nodes_with_subnodes"] = nodes_with_subnodes
            result = act.generate_device_tree_base(v1)
            return {"success": True, "data": result}
        except Exception as e:
            return {"error": str(e)}

    def modify_device_tree(self, node_name: str, property_name: str = None,
                           property_value: str = None, operation: str = "set",
                           parent_node: str = "", dts_type: str = "kernel",
                           with_address: bool = False) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        dts_path = self._resolve_dts_path(env, dts_type)
        if not dts_path or not os.path.exists(dts_path):
            return {"error": f"{dts_type} DTS file not found"}
        try:
            act = act_device_tree(dts_path)
            if operation == "getprop":
                val = act.dts_property_query('getprop', node_name, property_name)
                if isinstance(val, int) and val == 0:
                    return {"error": f"Property '{property_name}' not found in node '{node_name}'"}
                return {"success": True, "node": node_name, "property": property_name, "value": val}
            elif operation == "set":
                if property_name is None:
                    return {"error": "property_name required for set operation"}
                act.dts_property_query('setprop', node_name, property_name, property_value, with_sign=with_address)
                return {"success": True, "message": f"Set {node_name}.{property_name} = {property_value}"}
            elif operation == "del":
                if property_name:
                    act.dts_property_query('delprop', node_name, property_name, property_value)
                    return {"success": True, "message": f"Deleted property {node_name}.{property_name}"}
                else:
                    act.dts_node_query('del', parent_node, node_name)
                    return {"success": True, "message": f"Deleted node {node_name}"}
            elif operation in ("add", "add_tail"):
                act.dts_node_query(operation, parent_node, node_name)
                return {"success": True, "message": f"Added node {node_name} under {parent_node or 'root'}"}
            else:
                return {"error": f"Unknown operation: {operation}"}
        except Exception as e:
            return {"error": str(e)}

    def modify_device_tree_batch(self, config: dict, dts_type: str = "kernel") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        dts_path = self._resolve_dts_path(env, dts_type)
        if not dts_path or not os.path.exists(dts_path):
            return {"error": f"{dts_type} DTS file not found"}
        try:
            act = act_device_tree(dts_path)
            act.parse_dts_cfg(config)
            return {"success": True, "message": f"Batch modified {dts_type} DTS with keys: {list(config.keys())}"}
        except Exception as e:
            return {"error": str(e)}

    def modify_bootargs(self, items: dict, dts_type: str = "kernel") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        dts_path = self._resolve_dts_path(env, dts_type)
        if not dts_path or not os.path.exists(dts_path):
            return {"error": f"{dts_type} DTS file not found"}
        try:
            act = act_device_tree(dts_path)
            ret = act.parse_dts_bootargs(items)
            if isinstance(ret, int) and ret < 0:
                return {"error": "Failed to modify bootargs"}
            return {"success": True, "message": f"Modified bootargs: {items}"}
        except Exception as e:
            return {"error": str(e)}


TOOL_DEFS = [
    {
        "name": "query_device_tree",
        "description": "Query device tree node properties. Returns node info and property values.",
        "input_schema": {
            "type": "object",
            "properties": {
                "node_name": {"type": "string", "description": "Node name to query"},
                "property_name": {"type": "string", "description": "Property name (optional, returns all properties if omitted)"},
                "dts_type": {"type": "string", "description": "DTS type: 'kernel', 'uboot', or 'spl'", "default": "kernel"}
            },
            "required": ["node_name"]
        },
        "handler": "query_device_tree",
    },
    {
        "name": "generate_dts_base",
        "description": "Generate device tree base information for specified nodes",
        "input_schema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array", "items": {"type": "string"}, "description": "List of node names to query"},
                "nodes_with_subnodes": {"type": "array", "items": {"type": "string"}, "description": "List of node names to query with subnodes"},
                "dts_type": {"type": "string", "description": "DTS type: 'kernel', 'uboot', or 'spl'", "default": "kernel"}
            },
            "required": []
        },
        "handler": "generate_dts_base",
    },
    {
        "name": "modify_device_tree",
        "description": "Modify device tree - add/del nodes, set/del/get properties",
        "input_schema": {
            "type": "object",
            "properties": {
                "node_name": {"type": "string", "description": "Node name to operate on"},
                "property_name": {"type": "string", "description": "Property name (for set/del/get operations)"},
                "property_value": {"type": "string", "description": "New property value"},
                "operation": {"type": "string", "description": "Operation: 'set', 'del', 'add', 'add_tail', 'getprop'", "default": "set"},
                "parent_node": {"type": "string", "description": "Parent node path for add/del node operations"},
                "dts_type": {"type": "string", "description": "DTS type: 'kernel', 'uboot', or 'spl'", "default": "kernel"},
                "with_address": {"type": "boolean", "description": "Update node sign address when setting 'reg' property", "default": False}
            },
            "required": ["node_name"]
        },
        "handler": "modify_device_tree",
    },
    {
        "name": "modify_device_tree_batch",
        "description": "Batch modify device tree using parse_dts_cfg format",
        "input_schema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "Dict with DTS modification keys (add_node, del_node, set_property, etc.)"},
                "dts_type": {"type": "string", "description": "DTS type: 'kernel', 'uboot', or 'spl'", "default": "kernel"}
            },
            "required": ["config"]
        },
        "handler": "modify_device_tree_batch",
    },
    {
        "name": "modify_bootargs",
        "description": "Modify bootargs in device tree chosen node. Pass key-value pairs, value=null to delete.",
        "input_schema": {
            "type": "object",
            "properties": {
                "items": {"type": "object", "description": "Dict of bootargs key-value pairs. Use null value to delete a key."},
                "dts_type": {"type": "string", "description": "DTS type: 'kernel', 'uboot', or 'spl'", "default": "kernel"}
            },
            "required": ["items"]
        },
        "handler": "modify_bootargs",
    },
]
