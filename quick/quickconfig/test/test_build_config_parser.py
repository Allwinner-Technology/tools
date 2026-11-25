#!/usr/bin/env python3
# Copyright (c) 2019-2026 Allwinner Technology Co., Ltd. ALL rights reserved.

import contextlib
import io
import os
import sys
import unittest
from unittest import mock


QUICKCONFIG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUICK_DIR = os.path.dirname(QUICKCONFIG_DIR)
for import_dir in (QUICK_DIR, QUICKCONFIG_DIR):
    if import_dir not in sys.path:
        sys.path.insert(0, import_dir)

from quickconfig.build.config_parser import generate_task_list, load_configs_from_board_dirs
from quickconfig.build.ci import _load_single_board_config
from quickconfig.build.workflow import (
    build_quick_config_command,
    get_quick_config_includes,
)
from quickconfig.parser.tinalinux import normalize_include_configs


class BoardNameValidationTest(unittest.TestCase):
    def _board_config(self, board, configured_board):
        return {
            'sdk_config': {'ic': 'v861', 'linux_dev': 'openwrt'},
            'build_options': {},
            'boards': [board],
            'boards_config': {
                board: {
                    'board': configured_board,
                    'chips': ['v861'],
                    'config_lists': [[], ['test_config']],
                },
            },
        }

    def test_matching_board_name_generates_tasks(self):
        tasks = generate_task_list(self._board_config('perf1', 'perf1'))

        self.assertEqual(2, len(tasks))
        self.assertTrue(all(task['board'] == 'perf1' for task in tasks))

    def test_mismatched_board_name_skips_all_tasks(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            tasks = generate_task_list(
                self._board_config('copied_perf1', 'perf1')
            )

        self.assertEqual([], tasks)
        self.assertIn("Skipping board 'copied_perf1'", output.getvalue())
        self.assertIn("sdk_config.board is 'perf1'", output.getvalue())

    def test_missing_board_name_remains_compatible(self):
        tasks = generate_task_list(self._board_config('legacy_board', None))

        self.assertEqual(2, len(tasks))

    def test_global_board_name_is_checked_for_explicit_config(self):
        config = {
            'sdk_config': {
                'board': 'perf1',
                'ic': 'v861',
                'linux_dev': 'openwrt',
            },
            'build_options': {},
            'boards': ['copied_perf1'],
            'config_lists': [[]],
        }

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual([], generate_task_list(config))

    @mock.patch('quickconfig.build.config_parser.load_default_config', return_value=None)
    @mock.patch('quickconfig.build.config_parser.load_board_config')
    def test_mismatch_warns_during_board_config_loading(
            self, load_board_config, _load_default_config):
        load_board_config.return_value = {
            'sdk_config': {'board': 'perf1', 'ic': 'v861'},
            'config_lists': [[], ['test_config']],
            'build_options': {'parallel_jobs': 96},
        }

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            config = load_configs_from_board_dirs('v861', ['copied_perf1'])
            config['boards'] = ['copied_perf1']
            tasks = generate_task_list(config)

        self.assertEqual([], tasks)
        self.assertEqual(1, output.getvalue().count("Skipping board 'copied_perf1'"))
        self.assertEqual({}, config['build_options'])


class CiSingleBoardConfigTest(unittest.TestCase):
    @mock.patch('quickconfig.build.config_parser.load_board_config')
    @mock.patch('quickconfig.build.config_parser.load_default_config')
    def test_inherits_default_build_options(self, load_default_config,
                                            load_board_config):
        load_default_config.return_value = {
            'sdk_config': {
                'ic': 'v861',
                'linux_dev': 'openwrt',
                'lunch_args': ['default-lunch'],
                'include_quick_config': ['default.json'],
            },
            'build_options': {
                'parallel_jobs': 32,
                'collect_artifacts': ['samples/bin/*'],
            },
            'black_lists': ['default_blacklist'],
        }
        load_board_config.return_value = {
            'sdk_config': {
                'board': 'bga_perf1',
                'lunch_args': ['board-lunch'],
                'include_quick_config': ['sensor.json', ''],
            },
            'config_lists': [[], ['sample_config']],
            'build_options': {
                'parallel_jobs': 96,
            },
            'black_lists': ['board_blacklist'],
        }

        config = _load_single_board_config('v861', 'bga_perf1')

        self.assertEqual(['bga_perf1'], config['boards'])
        self.assertEqual(96, config['build_options']['parallel_jobs'])
        self.assertEqual(
            ['samples/bin/*'],
            config['build_options']['collect_artifacts'],
        )
        self.assertEqual(
            ['default_blacklist', 'board_blacklist'],
            config['black_lists'],
        )
        self.assertEqual(
            ['board-lunch'],
            config['boards_config']['bga_perf1']['lunch_args'],
        )
        self.assertEqual(
            ['sensor.json', ''],
            config['boards_config']['bga_perf1']['include_quick_config'],
        )

    @mock.patch('quickconfig.build.config_parser.load_board_config')
    @mock.patch('quickconfig.build.config_parser.load_default_config')
    def test_inherits_default_quick_config_includes(
            self, load_default_config, load_board_config):
        load_default_config.return_value = {
            'sdk_config': {
                'include_quick_config': ['func_test_configs.json'],
            },
        }
        load_board_config.return_value = {
            'sdk_config': {'board': 'bga_perf1'},
            'config_lists': [['usb_test_configuration']],
        }

        config = _load_single_board_config('v861', 'bga_perf1')

        self.assertEqual(
            ['func_test_configs.json'],
            config['boards_config']['bga_perf1']['include_quick_config'],
        )


class QuickConfigIncludeTest(unittest.TestCase):
    def test_board_include_overrides_global_and_ignores_empty_items(self):
        config = {
            'sdk_config': {
                'include_quick_config': ['default.json'],
            },
            'boards_config': {
                'bga_perf1': {
                    'include_quick_config': ['sensor.json', '', ' test.json '],
                },
            },
        }

        self.assertEqual(
            ['sensor.json', 'test.json'],
            get_quick_config_includes(config, 'bga_perf1'),
        )

    def test_build_command_passes_each_include_file(self):
        command = build_quick_config_command(
            '/sdk/tools/quick/quick_config',
            '/sdk/.buildconfig',
            'one_gc2083_sensor',
            ['sensor.json', 'file with spaces.json'],
        )

        self.assertEqual(
            "/sdk/tools/quick/quick_config /sdk/.buildconfig -f "
            "-i sensor.json -i 'file with spaces.json' "
            "-c one_gc2083_sensor",
            command,
        )

    def test_normalize_include_configs_accepts_string_and_list(self):
        self.assertEqual(['sensor.json'], normalize_include_configs('sensor.json'))
        self.assertEqual(
            ['sensor.json', 'test.json'],
            normalize_include_configs(['sensor.json', '', ' test.json ']),
        )


if __name__ == '__main__':
    unittest.main()
