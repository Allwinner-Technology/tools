#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Tool base class and common utilities

import os
import sys

script_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(script_dir, '../../pylib/json5-0.9.25'))
sys.path.insert(0, os.path.join(script_dir, '../..'))

from quickconfig.mcp.utils import find_buildconfig, get_tinalinux_env

# Import actuators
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

# Import parser
try:
    from quickconfig.parser.tinalinux import TinaLinuxParser, TinaLinuxEnvironmentParser
    PARSER_AVAILABLE = True
except ImportError:
    PARSER_AVAILABLE = False


class ToolBase:
    """Base class for MCP tool handlers"""

    def _get_buildconfig_path(self) -> str:
        if not hasattr(self, '_buildconfig_path') or self._buildconfig_path is None:
            self._buildconfig_path = find_buildconfig()
        return self._buildconfig_path

    def _get_env(self) -> dict:
        buildconfig_path = self._get_buildconfig_path()
        if buildconfig_path is None:
            return {}
        return get_tinalinux_env(buildconfig_path)

    def _check_actuators(self) -> dict:
        if not ACTUATORS_AVAILABLE:
            return {"error": f"Actuators not available - import failed: {_import_error}"}
        return None

    def _check_buildconfig(self) -> dict:
        if self._get_buildconfig_path() is None:
            return {"error": "No .buildconfig file found"}
        return None

    def _resolve_dts_path(self, env: dict, dts_type: str) -> str:
        if dts_type == "uboot":
            return env.get('uboot_dts_path')
        elif dts_type == "spl":
            return env.get('spl_dts_path')
        else:
            return env.get('kernel_dts_path')

    def _build_actuator_env(self, env: dict) -> dict:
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
