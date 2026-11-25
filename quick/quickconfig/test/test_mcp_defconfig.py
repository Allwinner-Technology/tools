#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from quickconfig.mcp.acts.base import ToolBase
from quickconfig.mcp.acts.defconfig import DefconfigTools
from quickconfig.mcp.tools import MCPTools
from quickconfig.mcp.utils import _find_toolchain_cross_compile


class MCPDefconfigTest(unittest.TestCase):

    def setUp(self):
        self.env = {
            'configs': {'LICHEE_KERNEL_ARCH': 'riscv'},
            'top_dir': '/sdk',
            'board_config_dir': '/sdk/device/board/',
            'bsp_path': '/sdk/bsp',
            'kernel_ver': 'linux-6.6',
            'kernel_defconf': '/sdk/device/board/linux-6.6/bsp_defconfig',
            'kernel_src_path': '/sdk/kernel/linux-6.6',
            'kernel_cross_compile': '/toolchain/bin/riscv64-linux-gnu-',
            'uboot_version': '2023',
        }

    def test_actuator_environment_includes_kernel_defconfig(self):
        expected = self.env['kernel_defconf']

        self.assertEqual(ToolBase()._build_actuator_env(self.env)['kernel_defconf'], expected)
        self.assertEqual(MCPTools()._build_actuator_env(self.env)['kernel_defconf'], expected)

    @mock.patch('quickconfig.mcp.utils.subprocess.getstatusoutput')
    @mock.patch('quickconfig.mcp.utils.os.path.exists', return_value=True)
    def test_cross_compile_prefix_keeps_trailing_separator(self, _exists, getstatusoutput):
        getstatusoutput.return_value = (0, '/toolchain/bin/riscv64-linux-gnu-gcc')

        prefix = _find_toolchain_cross_compile('/toolchain')

        self.assertEqual(prefix, '/toolchain/bin/riscv64-linux-gnu-')

    @mock.patch('quickconfig.mcp.acts.defconfig.act_kernel_defconfig')
    @mock.patch('quickconfig.mcp.acts.defconfig.os.path.exists', return_value=True)
    def test_modify_kernel_defconfig_passes_defconfig_to_actuator(self, _exists, actuator_cls):
        tools = DefconfigTools()
        actuator = actuator_cls.return_value

        with mock.patch.object(tools, '_check_actuators', return_value=None), \
             mock.patch.object(tools, '_check_buildconfig', return_value=None), \
             mock.patch.object(tools, '_get_env', return_value=self.env):
            result = tools.modify_kernel_defconfig(['# CONFIG_TEST is not set'])

        self.assertTrue(result['success'])
        actuator_env = actuator_cls.call_args.args[0]
        self.assertEqual(actuator_env['kernel_defconf'], self.env['kernel_defconf'])
        actuator.parse_kernel_defconfig.assert_called_once_with(['# CONFIG_TEST is not set'])


if __name__ == '__main__':
    unittest.main()
