#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Quick MCP Tools - MCP tool definitions

"""
MCP Tools Implementation
- Query tools for device info, config data, entries, files
- Modification tools for all actuator types
"""

import os
import sys
import json
import re
import copy

# Add paths for imports
script_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, script_dir)
sys.path.insert(0, os.path.join(script_dir, '../../pylib/json5-0.9.25'))

sys.path.insert(0, os.path.join(script_dir, '..'))

from quickconfig.mcp.utils import (
    find_buildconfig,
    load_buildconfig,
    get_device_info,
    get_supported_files,
    get_quick_config_entries_info,
    load_quick_config_json,
    get_supported_config_types,
    get_board_config_dir,
    get_tinalinux_env,
)

# Import all actuators
try:
    from quickconfig.actuator.sys_config import act_sys_config
    from quickconfig.actuator.device_tree import act_device_tree
    from quickconfig.actuator.sys_partition import act_sys_partition
    from quickconfig.actuator.board_cfg import act_board_config
    from quickconfig.actuator.kernel_defconfig import act_kernel_defconfig
    from quickconfig.actuator.common_defconfig import act_common_defconfig
    from quickconfig.actuator.openwrt_defconfig import act_openwrt_defconfig
    from quickconfig.actuator.openwrt_makefile import act_openwrt_makefile
    from quickconfig.actuator.env import act_env
    from quickconfig.actuator.rtos_defconfig import act_rtos_defconfig
    from quickconfig.actuator.uboot_defconfig import act_uboot_defconfig
    from quickconfig.actuator.boot0 import act_boot0
    from quickconfig.actuator.nand_map import act_nand_map
    from quickconfig.actuator.rtos_reserved_memory import act_rtos_reserved_memory
    from quickconfig.actuator.parse_bootpkg import act_parse_bootpkg
    ACTUATORS_AVAILABLE = True
except ImportError as e:
    ACTUATORS_AVAILABLE = False
    _import_error = str(e)

# Import parser for execute_quick_config_item
try:
    from quickconfig.parser.tinalinux import TinaLinuxParser, TinaLinuxEnvironmentParser
    PARSER_AVAILABLE = True
except ImportError:
    PARSER_AVAILABLE = False


class MCPTools:
    """MCP Tools handler class"""

    def __init__(self):
        self._buildconfig_path = None

    def _get_buildconfig_path(self) -> str:
        if self._buildconfig_path is None:
            self._buildconfig_path = find_buildconfig()
        return self._buildconfig_path

    def _set_buildconfig_path(self, path: str):
        self._buildconfig_path = path

    def _get_env(self) -> dict:
        """Get tinalinux environment dict for actuator initialization"""
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {}
        return get_tinalinux_env(buildconfig_path)

    def _check_actuators(self) -> dict:
        """Check if actuators are available, return error dict if not"""
        if not ACTUATORS_AVAILABLE:
            return {"error": f"Actuators not available - import failed: {_import_error}"}
        return None

    def _check_buildconfig(self) -> dict:
        """Check if buildconfig is available, return error dict if not"""
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {"error": "No .buildconfig file found"}
        return None

    # ========== Query Tools ==========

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
        return load_quick_config_json(buildconfig_path)

    def get_supported_config_types(self) -> dict:
        return get_supported_config_types()

    # ========== DTS Query Tools ==========

    def query_device_tree(self, node_name: str, property_name: str = None,
                          dts_type: str = "kernel") -> dict:
        """
        Query device tree node properties

        Args:
            node_name: Node name to query
            property_name: Property name (if None, returns all properties)
            dts_type: 'kernel', 'uboot', or 'spl'
        """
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
            result = {
                "node": node_name,
                "start_line": node.get('start'),
                "end_line": node.get('end'),
            }

            if property_name:
                props = node.get('property', {})
                if property_name not in props:
                    return {"error": f"Property '{property_name}' not found in node '{node_name}'"}
                result["property"] = property_name
                result["value"] = props[property_name].get('val')
            else:
                props = node.get('property', {})
                result["properties"] = {
                    k: v.get('val') for k, v in props.items()
                }

            return result
        except Exception as e:
            return {"error": str(e)}

    def generate_dts_base(self, nodes: list = None, nodes_with_subnodes: list = None,
                          dts_type: str = "kernel") -> dict:
        """
        Generate device tree base information for specified nodes

        Args:
            nodes: List of node names to query
            nodes_with_subnodes: List of node names to query with subnodes
            dts_type: 'kernel', 'uboot', or 'spl'
        """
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

    # ========== Modification Tools ==========

    def modify_sys_config(self, mainkey: str, subkey: str, value: str = "",
                          operation: str = "set", config_type: str = "sysconfig") -> dict:
        """
        Modify sys_config.fex file

        Args:
            mainkey: Main key (section name)
            subkey: Sub key (parameter name)
            value: New value to set
            operation: 'set' or 'del'
            config_type: 'sysconfig' or 'rtos_sysconfig'
        """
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
        """
        Batch modify sys_config.fex using parse_sysconfig format

        Args:
            config: Dict with mainkey -> {subkey: val} format, supports 'del_property' key
            config_type: 'sysconfig' or 'rtos_sysconfig'
        """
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

    def modify_device_tree(self, node_name: str, property_name: str = None,
                           property_value: str = None, operation: str = "set",
                           parent_node: str = "", dts_type: str = "kernel",
                           with_address: bool = False) -> dict:
        """
        Modify board.dts device tree file

        Args:
            node_name: Node name to operate on
            property_name: Property name (for set/del/get operations)
            property_value: New property value
            operation: 'set', 'del', 'add', 'add_tail', 'getprop'
            parent_node: Parent node path for add/del node operations
            dts_type: 'kernel', 'uboot', or 'spl'
            with_address: Update node sign address when setting 'reg' property
        """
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
        """
        Batch modify device tree using parse_dts_cfg format

        Args:
            config: Dict with keys: add_node, del_node, set_property, del_property,
                    set_property_with_address, bootargs, add_prefix, del_prefix, append_node
            dts_type: 'kernel', 'uboot', or 'spl'
        """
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
        """
        Modify bootargs in device tree chosen node

        Args:
            items: Dict of bootargs key-value pairs. Value=null to delete a key.
            dts_type: 'kernel', 'uboot', or 'spl'
        """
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

    def modify_partition(self, partition_name: str, size: str = None,
                         operation: str = "add", partition_type: str = "default",
                         properties: dict = None) -> dict:
        """
        Modify partition configuration (sys_partition.fex)

        Args:
            partition_name: Partition name
            size: Partition size
            operation: 'add', 'del', 'modify', 'del_all'
            partition_type: 'default' or 'nor'
            properties: Additional partition properties (e.g. {"downloadfile": "xxx"})
        """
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
            elif operation == "modify":
                pass
            elif operation == "add":
                pass
            else:
                return {"error": f"Unknown operation: {operation}"}

            act.parse_sys_partition([part_config])

            # Update bootargs in DTS
            item_dict = act._get_partition_info()
            kernel_dts_path = env.get('kernel_dts_path')
            if kernel_dts_path and os.path.exists(kernel_dts_path):
                act_dts = act_device_tree(kernel_dts_path)
                act_dts.update_bootargs_by_partitions(item_dict, env.get('lichee_flash', 'default'))

            return {"success": True, "message": f"Partition '{partition_name}' {operation}d"}
        except Exception as e:
            return {"error": str(e)}

    def modify_partition_batch(self, partitions: list, partition_type: str = "default") -> dict:
        """
        Batch modify partition configuration

        Args:
            partitions: List of partition config dicts. Each dict has 'name' and optional
                        'size', 'downloadfile', etc. Add 'del': true to delete.
            partition_type: 'default' or 'nor'
        """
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

    def modify_bootpkg(self, item: str, value: str = None, operation: str = "set",
                       pkg_type: str = "default") -> dict:
        """
        Modify boot_package.cfg

        Args:
            item: Boot package item name
            value: New value (for 'set' operation)
            operation: 'set', 'enable', 'disable'
            pkg_type: 'default' or 'nor'
        """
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
        """
        Batch modify boot_package.cfg using parse_bootpkg format

        Args:
            config: Dict with item_name: val or item_name-enable: 0/1
            pkg_type: 'default' or 'nor'
        """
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

    def modify_board_config(self, key: str, value: str = None, operation: str = "set",
                            config_type: str = "BoardConfig") -> dict:
        """
        Modify BoardConfig.mk

        Args:
            key: Configuration key (e.g. 'LICHEE_FLASH')
            value: New value (None to delete)
            operation: 'set' or 'del'
            config_type: 'BoardConfig' or 'BoardConfig_nor'
        """
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err

        env = self._get_env()
        if config_type == 'BoardConfig_nor':
            bc_path = env.get('boardconfig_nor_path')
        else:
            bc_path = env.get('boardconfig_path')

        if not bc_path or not os.path.exists(bc_path):
            return {"error": f"BoardConfig not found for type '{config_type}'"}

        try:
            val_dict = {key: value}
            act = act_board_config(bc_path)
            act.parse_board_cfg(val_dict)
            if value is None or operation == "del":
                return {"success": True, "message": f"Deleted {key} from {config_type}"}
            return {"success": True, "message": f"Set {key} = {value} in {config_type}"}
        except Exception as e:
            return {"error": str(e)}

    def modify_board_config_batch(self, config: dict, config_type: str = "BoardConfig") -> dict:
        """
        Batch modify BoardConfig.mk

        Args:
            config: Dict of key-value pairs. Value=null to delete key.
            config_type: 'BoardConfig' or 'BoardConfig_nor'
        """
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err

        env = self._get_env()
        if config_type == 'BoardConfig_nor':
            bc_path = env.get('boardconfig_nor_path')
        else:
            bc_path = env.get('boardconfig_path')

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
        """
        Modify BoardConfig multi-string item (add/remove sub-items)

        Args:
            key: Board config key (e.g. 'LICHEE_SPL_BOARD_MK')
            items: Dict of sub-item: True to add, None to remove
            config_type: 'BoardConfigItem' or 'BoardConfigItem_nor'
        """
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err

        env = self._get_env()
        if config_type == 'BoardConfigItem_nor':
            bc_path = env.get('boardconfig_nor_path')
        else:
            bc_path = env.get('boardconfig_path')

        if not bc_path or not os.path.exists(bc_path):
            return {"error": f"BoardConfig not found for type '{config_type}'"}

        try:
            config = {key: items}
            act = act_board_config(bc_path)
            act.parse_board_multi_string_cfg(config)
            return {"success": True, "message": f"Modified BoardConfigItem '{key}'"}
        except Exception as e:
            return {"error": str(e)}

    def modify_kernel_defconfig(self, config_items: list) -> dict:
        """
        Modify kernel defconfig

        Args:
            config_items: List of config strings or fragment filenames.
                          e.g. ["CONFIG_LOG_BUF_SHIFT=15", "# CONFIG_AW_GPADC is not set", "lock_defconfig.fragment"]
        """
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err

        env = self._get_env()
        if not env.get('kernel_defconf') or not os.path.exists(env['kernel_defconf']):
            return {"error": "Kernel defconfig not found"}

        try:
            act_env = self._build_actuator_env(env)
            act = act_kernel_defconfig(act_env)
            act.parse_kernel_defconfig(config_items)
            return {"success": True, "message": f"Modified kernel defconfig with {len(config_items)} items"}
        except Exception as e:
            return {"error": str(e)}

    def modify_kernel_recovery_defconfig(self, config_items: list) -> dict:
        """
        Modify kernel recovery defconfig

        Args:
            config_items: List of config strings or fragment filenames
        """
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err

        env = self._get_env()
        defconf = env.get('kernel_recovery_defconf')
        if not defconf:
            return {"error": "Kernel recovery defconfig not found"}

        try:
            act_env = self._build_actuator_env(env)
            act = act_common_defconfig(defconf, act_env)
            act.parse_common_defconfig(config_items)
            return {"success": True, "message": f"Modified kernel recovery defconfig with {len(config_items)} items"}
        except Exception as e:
            return {"error": str(e)}

    def modify_uboot_defconfig(self, config_items: list, defconfig_type: str = "uboot") -> dict:
        """
        Modify U-Boot defconfig

        Args:
            config_items: List of config strings or fragment filenames
            defconfig_type: 'uboot', 'uboot_nor', or 'uboot_efex'
        """
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err

        env = self._get_env()
        path_key = f'{defconfig_type}_defconfig_path'
        uboot_path = env.get(path_key)
        if not uboot_path:
            return {"error": f"U-Boot defconfig not found for type '{defconfig_type}'"}

        try:
            act_env = self._build_actuator_env(env)
            act = act_uboot_defconfig(uboot_path, act_env)
            act.parse_uboot_defconfig(config_items)
            return {"success": True, "message": f"Modified {defconfig_type} defconfig with {len(config_items)} items"}
        except Exception as e:
            return {"error": str(e)}

    def modify_openwrt_defconfig(self, config_items: list) -> dict:
        """
        Modify OpenWrt defconfig

        Args:
            config_items: List of config strings or fragment filenames
        """
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err

        env = self._get_env()
        defconfig = env.get('openwrt_defconfig')
        if not defconfig:
            return {"error": "OpenWrt defconfig not found"}

        try:
            act_env = self._build_actuator_env(env)
            act = act_openwrt_defconfig(defconfig, act_env)
            act.parse_openwrt_defconfig(env.get('openwrt_search_path', []), env.get('openwrt_dir', ''), config_items)
            return {"success": True, "message": f"Modified OpenWrt defconfig with {len(config_items)} items"}
        except Exception as e:
            return {"error": str(e)}

    def modify_openwrt_makefile(self, config: dict) -> dict:
        """
        Modify OpenWrt board Makefile

        Args:
            config: Dict of key-value pairs (e.g. {"ARCH": "riscv", "CPU_TYPE": "xuantie"})
        """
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

    def modify_env_cfg(self, name: str, value: str = None, method: str = "add",
                       env_type: str = "default") -> dict:
        """
        Modify env.cfg

        Args:
            name: Environment variable name
            value: New value (not needed for 'del' method)
            method: 'add', 'del', or 'append'
            env_type: 'default' or 'nor'
        """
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
        """
        Batch modify env.cfg

        Args:
            items: List of dicts with 'name', 'method', and optional 'val'
            env_type: 'default' or 'nor'
        """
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

    def modify_boot0_config(self, config: dict) -> dict:
        """
        Modify boot0 configuration

        Args:
            config: Dict with filename -> {key: value} format.
                    Value can be string, bool (True=enable, False=disable), or None (comment out).
                    e.g. {"sys_config.fex": {"DRAM_CLK": "600", "DRAM_TYPE": True}}
        """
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

    def modify_rtos_defconfig(self, config_items: list) -> dict:
        """
        Modify RTOS defconfig

        Args:
            config_items: List of config strings or fragment filenames
        """
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err

        env = self._get_env()
        rtos_path = env.get('rtos_defconfig_path')
        if not rtos_path:
            return {"error": "RTOS project not found or defconfig not available"}

        try:
            act_env = self._build_actuator_env(env)
            act = act_rtos_defconfig(rtos_path, act_env)
            act.parse_rtos_defconfig(config_items)
            return {"success": True, "message": f"Modified RTOS defconfig with {len(config_items)} items"}
        except Exception as e:
            return {"error": str(e)}

    def modify_amp_reserved_memory(self, config: dict) -> dict:
        """
        Modify AMP reserved memory layout

        Args:
            config: Dict with 'memory_regions', optional 'kernel_config_link' and 'rtos_config_link'.
                    See rtos_reserved_memory.py for format details.
        """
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
                act_env = self._build_actuator_env(env)
                act_kernel = act_kernel_defconfig(act_env)
                act_kernel.parse_kernel_defconfig(kernel_lines)

            rtos_lines = act.get_update_reserved_memory_layout_rtos_link_config(config)
            if rtos_lines:
                act_env = self._build_actuator_env(env)
                act_rtos = act_rtos_defconfig(rtos_path, act_env)
                act_rtos.parse_rtos_defconfig(rtos_lines)

            return {"success": True, "message": "Updated AMP reserved memory layout"}
        except Exception as e:
            return {"error": str(e)}

    def sync_nand_map(self, config: dict) -> dict:
        """
        Sync NAND partition map to device tree bootargs

        Args:
            config: NAND map configuration (ro_parts data)
        """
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
        """
        Execute a quick_config item by name

        Args:
            config_name: Name of the quick_config entry to execute
            force: Force execution without interactive prompts
        """
        err = self._check_actuators() or self._check_buildconfig()
        if err:
            return err

        if not PARSER_AVAILABLE:
            return {"error": "Parser not available - import failed"}

        buildconfig_path = self._get_buildconfig_path()
        configs = load_buildconfig(buildconfig_path)

        try:
            import argparse
            args = argparse.Namespace(
                config=config_name,
                force=force,
                include=None,
                gen_dts_base=False,
            )

            parser = TinaLinuxParser(args, configs)

            return {
                "success": True,
                "message": f"Executed quick_config item '{config_name}'",
                "config_name": config_name,
            }
        except SystemExit as e:
            return {"error": f"Execution failed with exit code {e.code}", "config_name": config_name}
        except Exception as e:
            return {"error": str(e), "config_name": config_name}

    # ========== Helper Methods ==========

    def _resolve_dts_path(self, env: dict, dts_type: str) -> str:
        """Resolve DTS file path by type"""
        if dts_type == "uboot":
            return env.get('uboot_dts_path')
        elif dts_type == "spl":
            return env.get('spl_dts_path')
        else:
            return env.get('kernel_dts_path')

    def _build_actuator_env(self, env: dict) -> dict:
        """Build environment dict compatible with actuator constructors"""
        configs = env.get('configs', {})
        return {
            'top_dir': env.get('top_dir', ''),
            'board_config_dir': env.get('board_config_dir', ''),
            'bsp_path': env.get('bsp_path', ''),
            'configs': configs,
            'kernel_ver': env.get('kernel_ver', ''),
            'kernel_defconf': env.get('kernel_defconf', ''),
            'kernel_src_path': env.get('kernel_src_path', ''),
            'kernel_cross_compile': env.get('kernel_cross_compile', ''),
            'uboot_version': env.get('uboot_version', ''),
        }


# Tool definitions for MCP registration
TOOL_DEFINITIONS = [
    # ========== Query Tools ==========
    {
        "name": "get_current_device",
        "description": "Get current device information from buildconfig (IC, Board, LinuxDev, etc.)",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "get_buildconfig_data",
        "description": "Get buildconfig configuration data, optionally for a specific key",
        "input_schema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Optional specific key to retrieve"}
            },
            "required": []
        }
    },
    {
        "name": "get_quick_config_entries",
        "description": "Get available quick_config entries with descriptions",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "get_supported_files",
        "description": "Get supported configuration files with their current paths",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "get_quick_config_content",
        "description": "Get current device's quick_config.json content",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "get_supported_config_types",
        "description": "Get supported quick_config item types with descriptions",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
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
        }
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
        }
    },
    # ========== Modification Tools ==========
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
        }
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
        }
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
        }
    },
    {
        "name": "modify_device_tree_batch",
        "description": "Batch modify device tree using parse_dts_cfg format. Supports add_node, del_node, set_property, del_property, set_property_with_address, bootargs, add_prefix, del_prefix, append_node.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "Dict with DTS modification keys (add_node, del_node, set_property, etc.)"},
                "dts_type": {"type": "string", "description": "DTS type: 'kernel', 'uboot', or 'spl'", "default": "kernel"}
            },
            "required": ["config"]
        }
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
        }
    },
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
        }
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
        }
    },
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
        }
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
        }
    },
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
        }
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
        }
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
        }
    },
    {
        "name": "modify_kernel_defconfig",
        "description": "Modify kernel defconfig. Accepts config strings or fragment filenames.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config_items": {"type": "array", "items": {"type": "string"}, "description": "List of config strings or fragment filenames"}
            },
            "required": ["config_items"]
        }
    },
    {
        "name": "modify_kernel_recovery_defconfig",
        "description": "Modify kernel recovery defconfig. Accepts config strings or fragment filenames.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config_items": {"type": "array", "items": {"type": "string"}, "description": "List of config strings or fragment filenames"}
            },
            "required": ["config_items"]
        }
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
        }
    },
    {
        "name": "modify_openwrt_defconfig",
        "description": "Modify OpenWrt defconfig. Accepts config strings or fragment filenames.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config_items": {"type": "array", "items": {"type": "string"}, "description": "List of config strings or fragment filenames"}
            },
            "required": ["config_items"]
        }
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
        }
    },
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
        }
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
        }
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
        }
    },
    {
        "name": "modify_rtos_defconfig",
        "description": "Modify RTOS defconfig. Accepts config strings or fragment filenames.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config_items": {"type": "array", "items": {"type": "string"}, "description": "List of config strings or fragment filenames"}
            },
            "required": ["config_items"]
        }
    },
    {
        "name": "modify_amp_reserved_memory",
        "description": "Modify AMP reserved memory layout. Updates DTS, kernel defconfig, and RTOS defconfig.",
        "input_schema": {
            "type": "object",
            "properties": {
                "config": {"type": "object", "description": "Dict with 'memory_regions' list and optional 'kernel_config_link'/'rtos_config_link'"}
            },
            "required": ["config"]
        }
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
        }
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
        }
    },
]


def create_tools_instance() -> MCPTools:
    """Create MCP tools handler instance"""
    return MCPTools()
