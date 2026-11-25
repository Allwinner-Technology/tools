#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Acts - Tool module registry

from .query import TOOL_DEFS as query_defs, QueryTools
from .device_tree import TOOL_DEFS as dts_defs, DeviceTreeTools
from .sys_config import TOOL_DEFS as sysconfig_defs, SysConfigTools
from .partition import TOOL_DEFS as partition_defs, PartitionTools
from .board_config import TOOL_DEFS as boardconfig_defs, BoardConfigTools
from .defconfig import TOOL_DEFS as defconfig_defs, DefconfigTools
from .env import TOOL_DEFS as env_defs, EnvCfgTools
from .boot import TOOL_DEFS as boot_defs, BootTools
from .special import TOOL_DEFS as special_defs, SpecialTools

# All tool classes paired with their definitions
_TOOL_MODULES = [
    (QueryTools, query_defs),
    (DeviceTreeTools, dts_defs),
    (SysConfigTools, sysconfig_defs),
    (PartitionTools, partition_defs),
    (BoardConfigTools, boardconfig_defs),
    (DefconfigTools, defconfig_defs),
    (EnvCfgTools, env_defs),
    (BootTools, boot_defs),
    (SpecialTools, special_defs),
]

# Aggregate all tool definitions
ALL_TOOL_DEFS = []
for _, defs in _TOOL_MODULES:
    ALL_TOOL_DEFS.extend(defs)


def get_tool_registry():
    """Build name -> (instance, handler_method_name) mapping"""
    registry = {}
    for cls, defs in _TOOL_MODULES:
        inst = cls()
        for d in defs:
            registry[d['name']] = (inst, d['handler'])
    return registry
