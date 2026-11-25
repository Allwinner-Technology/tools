#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Partition tools - modify and batch modify

import os
from .base import ToolBase, act_sys_partition, act_device_tree


class PartitionTools(ToolBase):

    def modify_partition(self, partition_name: str, size: str = None,
                         operation: str = "add", partition_type: str = "default",
                         properties: dict = None) -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        part_path = env.get('partition_nor_path' if partition_type == 'nor' else 'partition_path')
        if not part_path or not os.path.exists(part_path):
            return {"error": f"Partition file not found for type '{partition_type}'"}
        try:
            act = act_sys_partition(part_path, env)
            if operation == "del_all":
                act.del_all_sys_partition()
                return {"success": True, "message": "Deleted all partitions"}
            part_config = {"name": partition_name}
            if size:
                part_config["size"] = size
            if properties:
                part_config.update(properties)
            if operation == "del":
                part_config["del"] = True
            elif operation not in ("modify", "add"):
                return {"error": f"Unknown operation: {operation}"}
            act.parse_sys_partition([part_config])
            item_dict = act._get_partition_info()
            kernel_dts_path = env.get('kernel_dts_path')
            if kernel_dts_path and os.path.exists(kernel_dts_path):
                act_dts = act_device_tree(kernel_dts_path)
                act_dts.update_bootargs_by_partitions(item_dict, env.get('lichee_flash', 'default'))
            return {"success": True, "message": f"Partition '{partition_name}' {operation}d"}
        except Exception as e:
            return {"error": str(e)}

    def modify_partition_batch(self, partitions: list, partition_type: str = "default") -> dict:
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err
        env = self._get_env()
        part_path = env.get('partition_nor_path' if partition_type == 'nor' else 'partition_path')
        if not part_path or not os.path.exists(part_path):
            return {"error": f"Partition file not found for type '{partition_type}'"}
        try:
            act = act_sys_partition(part_path, env)
            act.parse_sys_partition(partitions)
            item_dict = act._get_partition_info()
            kernel_dts_path = env.get('kernel_dts_path')
            if kernel_dts_path and os.path.exists(kernel_dts_path):
                act_dts = act_device_tree(kernel_dts_path)
                act_dts.update_bootargs_by_partitions(item_dict, env.get('lichee_flash', 'default'))
            return {"success": True, "message": f"Batch modified {len(partitions)} partitions"}
        except Exception as e:
            return {"error": str(e)}


TOOL_DEFS = [
    {
        "name": "modify_partition",
        "description": "Modify partition configuration (sys_partition.fex). Supports add, del, modify, del_all operations.",
        "input_schema": {
            "type": "object",
            "properties": {
                "partition_name": {"type": "string", "description": "Partition name"},
                "size": {"type": "string", "description": "Partition size (e.g. '16384k')"},
                "operation": {"type": "string", "description": "Operation: 'add', 'del', 'modify', 'del_all'", "default": "add"},
                "partition_type": {"type": "string", "description": "Type: 'default' or 'nor'", "default": "default"},
                "properties": {"type": "object", "description": "Additional partition properties (e.g. {\"downloadfile\": \"xxx\"})"}
            },
            "required": ["partition_name"]
        },
        "handler": "modify_partition",
    },
    {
        "name": "modify_partition_batch",
        "description": "Batch modify partition configuration. Each item is a dict with 'name' and optional properties.",
        "input_schema": {
            "type": "object",
            "properties": {
                "partitions": {"type": "array", "items": {"type": "object"}, "description": "List of partition config dicts"},
                "partition_type": {"type": "string", "description": "Type: 'default' or 'nor'", "default": "default"}
            },
            "required": ["partitions"]
        },
        "handler": "modify_partition_batch",
    },
]
