#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Allwinner is a trademark of Allwinner Technology Co.,Ltd., registered in
# the people's Republic of China and other countries.
# All Allwinner Technology Co.,Ltd. trademarks are used with permission.
#
# DISCLAIMER
# THIRD PARTY LICENCES MAY BE REQUIRED TO IMPLEMENT THE SOLUTION/PRODUCT.
# IF YOU NEED TO INTEGRATE THIRD PARTY'S TECHNOLOGY (SONY, DTS, DOLBY, AVS OR MPEGLA, ETC.)
# IN ALLWINNERS'SDK OR PRODUCTS, YOU SHALL BE SOLELY RESPONSIBLE TO OBTAIN
# ALL APPROPRIATELY REQUIRED THIRD PARTY LICENCES.
# ALLWINNER SHALL HAVE NO WARRANTY, INDEMNITY OR OTHER OBLIGATIONS WITH RESPECT TO MATTERS
# COVERED UNDER ANY REQUIRED THIRD PARTY LICENSE.
# YOU ARE SOLELY RESPONSIBLE FOR YOUR USAGE OF THIRD PARTY'S TECHNOLOGY.
#
# THIS SOFTWARE IS PROVIDED BY ALLWINNER"AS IS" AND TO THE MAXIMUM EXTENT
# PERMITTED BY LAW, ALLWINNER EXPRESSLY DISCLAIMS ALL WARRANTIES OF ANY KIND,
# WHETHER EXPRESS, IMPLIED OR STATUTORY, INCLUDING WITHOUT LIMITATION REGARDING
# THE TITLE, NON-INFRINGEMENT, ACCURACY, CONDITION, COMPLETENESS, PERFORMANCE
# OR MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE.
# IN NO EVENT SHALL ALLWINNER BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
# SPECIAL, EXEMPLARY OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT
# NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
# LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
# HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT,
# STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED
# OF THE POSSIBILITY OF SUCH DAMAGE.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#

"""
Test Runner for quickconfig Self-Test

Main orchestrator for running all self-tests using bundled test data.
This is a self-contained test that does not require SDK environment.
"""

import os
import sys
import time
import tempfile
import shutil
from collections import OrderedDict
from typing import Dict, List, Optional, Tuple, Any

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Add pylib for json5 support
pylib_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'pylib', 'json5-0.9.25')
sys.path.insert(0, pylib_path)

import json5

from quickconfig.syntax import check_trailing_comma


class TestResult:
    """Single test result container"""

    def __init__(self, name: str, passed: bool = True, message: str = "", details: str = ""):
        self.name = name
        self.passed = passed
        self.message = message
        self.details = details
        self.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

    def __str__(self):
        status = "\033[32m[PASS]\033[0m" if self.passed else "\033[31m[FAIL]\033[0m"
        return f"{status} {self.name}: {self.message}"


class TestReport:
    """Test report for a module"""

    def __init__(self, module_name: str):
        self.module_name = module_name
        self.results: List[TestResult] = []
        self.start_time = time.time()
        self.end_time = None

    def add_result(self, result: TestResult):
        self.results.append(result)

    def add_pass(self, name: str, message: str = "OK"):
        self.add_result(TestResult(name, True, message))

    def add_fail(self, name: str, message: str, details: str = ""):
        self.add_result(TestResult(name, False, message, details))

    def finish(self):
        self.end_time = time.time()

    def is_passed(self) -> bool:
        return all(r.passed for r in self.results)

    def get_summary(self) -> Tuple[int, int]:
        passed = sum(1 for r in self.results if r.passed)
        failed = len(self.results) - passed
        return passed, failed

    def get_duration(self) -> float:
        if self.end_time:
            return self.end_time - self.start_time
        return 0.0


class TestRunner:
    """Main test runner orchestrator - self-contained, no SDK dependencies"""

    BANNER = """
 _____     _     _   _____         ___ _
|     |_ _|_|___| |_|     |___ ___|  _|_|___
|  |  | | | |  _| '_|   --| . |   |  _| | . |
|__  _|___|_|___|_,_|_____|___|_|_|_| |_|_  |
   |__|                                 |___|

 Self-Test Module v2.0 (Self-Contained)
"""

    # Path to bundled test data directory
    TEST_DATA_DIR = os.path.join(os.path.dirname(__file__), 'data')

    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.reports: Dict[str, TestReport] = OrderedDict()
        self.temp_dir: Optional[str] = None
        self.test_data: Dict[str, Any] = {}

    def print_banner(self):
        print(self.BANNER)
        print("=" * 60)
        print(" quickconfig Self-Test Framework")
        print(" (Self-contained - no SDK environment required)")
        print("=" * 60)
        print()

    def load_test_data(self) -> bool:
        """Load test data from bundled files"""
        try:
            # Load quick_config.json
            quick_config_path = os.path.join(self.TEST_DATA_DIR, 'quick_config.json')
            if os.path.exists(quick_config_path):
                with open(quick_config_path, 'r', encoding='utf-8') as f:
                    self.test_data['quick_config'] = json5.load(f)
            else:
                print(f"\033[31m[ERROR] Test data not found: {quick_config_path}\033[0m")
                return False

            # Load sample config files
            config_files = [
                'sys_config.fex', 'board.dts', 'BoardConfig.mk',
                'env.cfg', 'sys_partition.fex', 'boot_package.cfg'
            ]

            for filename in config_files:
                filepath = os.path.join(self.TEST_DATA_DIR, filename)
                if os.path.exists(filepath):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        self.test_data[filename] = f.read()

            return True
        except Exception as e:
            print(f"\033[31m[ERROR] Failed to load test data: {e}\033[0m")
            return False

    def setup_temp_dir(self):
        """Create temp directory for write tests"""
        self.temp_dir = tempfile.mkdtemp(prefix='quickconfig_test_')
        # Copy test files to temp directory for modification tests
        for filename, content in self.test_data.items():
            if filename != 'quick_config':
                filepath = os.path.join(self.temp_dir, filename)
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(content)

    def teardown_temp_dir(self):
        """Cleanup temp directory"""
        if self.temp_dir and os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)

    def run_syntax_tests(self) -> TestReport:
        """Run syntax validation tests"""
        report = TestReport("Syntax")

        # Test 1: quick_config.json trailing comma check
        quick_config_path = os.path.join(self.TEST_DATA_DIR, 'quick_config.json')
        if os.path.exists(quick_config_path):
            has_trailing = check_trailing_comma(quick_config_path)
            if has_trailing:
                report.add_fail("quick_config_trailing_comma",
                    "Trailing comma detected in test data")
            else:
                report.add_pass("quick_config_trailing_comma", "No trailing comma")

        # Test 2: JSON5 syntax validation
        if 'quick_config' in self.test_data:
            report.add_pass("json5_syntax", "quick_config.json parsed successfully")
        else:
            report.add_fail("json5_syntax", "Failed to parse quick_config.json")

        # Test 3: Test trailing comma detection function
        # Create a test file with trailing comma
        test_json_with_trailing = '{"key": "value",}'
        test_file = os.path.join(self.temp_dir, 'test_trailing.json')
        with open(test_file, 'w') as f:
            f.write(test_json_with_trailing)

        has_trailing = check_trailing_comma(test_file)
        if has_trailing:
            report.add_pass("trailing_comma_detection", "Correctly detected trailing comma")
        else:
            report.add_fail("trailing_comma_detection", "Failed to detect trailing comma")

        # Test without trailing comma
        test_json_without_trailing = '{"key": "value"}'
        with open(test_file, 'w') as f:
            f.write(test_json_without_trailing)

        has_trailing = check_trailing_comma(test_file)
        if not has_trailing:
            report.add_pass("no_trailing_comma_detection", "Correctly detected no trailing comma")
        else:
            report.add_fail("no_trailing_comma_detection", "False positive for trailing comma")

        report.finish()
        self.reports['syntax'] = report
        return report

    def run_parser_tests(self) -> TestReport:
        """Run parser tests using test quick_config.json"""
        report = TestReport("Parser")

        # Test config structure validity
        if 'quick_config' in self.test_data:
            quick_config = self.test_data['quick_config']

            # Check each config has valid structure
            invalid_configs = []
            valid_config_count = 0

            recognized_keys = {
                'desc', 'tag', 'depends', 'cmd', 'kernel', 'openwrt',
                'BoardConfig', 'BoardConfig_nor', 'BoardConfigItem', 'BoardConfigItem_nor',
                'board.dts', 'uboot-board.dts', 'spl.dts', 'opensbi.dts',
                'sysconfig', 'rtos_sysconfig',
                'env', 'env_nor', 'partition', 'partition_nor', 'del_all_partition',
                'uboot', 'uboot_nor', 'uboot_efex',
                'kernel_recovery', 'openwrt_board_makefile',
                'rtos', 'boot0', 'splv2', 'spl_v2', 'bootpkg', 'bootpkg_nor',
                'finish_note', 'prepare_note',
                'check_distclean', 'force_config', 'internal', 'sync_env',
                'sync_nand_map', 'amp_reserved_memory', 'configs', 'gen_dts_base'
            }

            for config_name, config_data in quick_config.items():
                if not isinstance(config_data, dict):
                    continue

                unknown_keys = [k for k in config_data.keys() if k not in recognized_keys]
                if unknown_keys and 'internal' not in config_data:
                    invalid_configs.append(f"{config_name}: unknown keys {unknown_keys}")
                else:
                    valid_config_count += 1

            if invalid_configs:
                report.add_fail("config_structure",
                    f"{len(invalid_configs)} configs have invalid structure",
                    "\n".join(invalid_configs[:5]))
            else:
                report.add_pass("config_structure",
                    f"All {valid_config_count} configs have valid structure")

            # Test dependency chain validity
            dependency_issues = []
            for config_name, config_data in quick_config.items():
                if isinstance(config_data, dict) and 'depends' in config_data:
                    depends = config_data['depends']
                    if isinstance(depends, list):
                        for dep in depends:
                            if dep not in quick_config:
                                dependency_issues.append(f"{config_name} depends on missing {dep}")

            if dependency_issues:
                report.add_fail("dependency_chain",
                    f"{len(dependency_issues)} dependency issues",
                    "\n".join(dependency_issues))
            else:
                report.add_pass("dependency_chain", "All dependencies valid")

            # Test config count
            report.add_pass("config_count", f"{len(quick_config)} test configs loaded")

        else:
            report.add_fail("config_structure", "No quick_config data loaded")

        report.finish()
        self.reports['parser'] = report
        return report

    def run_actuator_tests(self, module_filter: str = None) -> TestReport:
        """Run actuator module tests"""
        from .test_actuators import ActuatorTestSuite

        report = TestReport("Actuators")
        suite = ActuatorTestSuite(self.temp_dir, self.test_data)

        # Get list of actuators to test
        actuators = suite.get_actuator_list()

        for actuator_name in actuators:
            if module_filter and actuator_name != module_filter:
                continue

            result = suite.test_actuator(actuator_name)
            report.add_result(result)

        # Test all actuator imports
        all_actuators = [
            'act_sys_config', 'act_parse_bootpkg',
            'act_device_tree', 'act_board_config',
            'act_kernel_defconfig', 'act_common_defconfig',
            'act_openwrt_defconfig', 'act_openwrt_makefile',
            'act_env', 'act_sys_partition', 'act_rtos_defconfig',
            'act_uboot_defconfig', 'act_boot0', 'act_splv2_defconfig', 'act_nand_map',
            'act_rtos_reserved_memory'
        ]

        import quickconfig.actuator as actuator_module
        for act_name in all_actuators:
            if hasattr(actuator_module, act_name):
                report.add_pass(f"import_{act_name}", "Module imported")
            else:
                report.add_fail(f"import_{act_name}", "Module not found")

        report.finish()
        self.reports['actuators'] = report
        return report

    def run_actuator_io_tests(self) -> TestReport:
        """Run actuator I/O validation tests"""
        from .test_actuators import ActuatorIOTestSuite

        report = TestReport("Actuators I/O")
        suite = ActuatorIOTestSuite(self.temp_dir, self.test_data)

        # Run all I/O tests
        results = suite.run_all_io_tests()

        for result in results:
            report.add_result(result)

        report.finish()
        self.reports['actuators_io'] = report
        return report

    def run_actuator_edge_tests(self) -> TestReport:
        """Run actuator edge case tests"""
        from .test_actuators import ActuatorEdgeCaseTestSuite

        report = TestReport("Actuators Edge Cases")
        suite = ActuatorEdgeCaseTestSuite(self.temp_dir, self.test_data)

        # Run all edge case tests
        results = suite.run_all_edge_tests()

        for result in results:
            report.add_result(result)

        report.finish()
        self.reports['actuators_edge'] = report
        return report

    def print_report(self):
        """Print comprehensive test report"""
        print()
        print("=" * 60)
        print(" quickconfig Self-Test Report")
        print("=" * 60)
        print()

        total_passed = 0
        total_failed = 0

        for module_name, report in self.reports.items():
            passed, failed = report.get_summary()
            total_passed += passed
            total_failed += failed

            status = "\033[32m[PASS]\033[0m" if report.is_passed() else "\033[31m[FAIL]\033[0m"
            print(f"{status} {module_name}")
            print(f"  Tests: {passed}/{len(report.results)} passed, Duration: {report.get_duration():.2f}s")

            for result in report.results:
                r_status = "\033[32m    OK\033[0m" if result.passed else "\033[31m    FAIL\033[0m"
                msg = result.message[:50] if len(result.message) > 50 else result.message
                print(f"{r_status} {result.name}: {msg}")
                if not result.passed and result.details and self.verbose:
                    print(f"\033[31m        {result.details[:100]}\033[0m")

            print()

        print("=" * 60)
        print(f" Total: {total_passed} passed, {total_failed} failed")
        print("=" * 60)

        if total_failed == 0:
            print("\033[32m\n All tests passed! quickconfig is ready for use.\033[0m\n")
        else:
            print(f"\033[31m\n {total_failed} tests failed. Please check the issues above.\033[0m\n")

    def run_all_tests(self, module_filter: str = None) -> bool:
        """Run all self-contained tests"""
        self.print_banner()

        # Phase 1: Load test data
        print("\033[47;30m[Phase 1/6] Loading test data...\033[0m")
        if not self.load_test_data():
            return False

        # Phase 2: Setup temp directory
        print("\033[47;30m[Phase 2/6] Setting up test environment...\033[0m")
        self.setup_temp_dir()

        try:
            # Phase 3: Run all test suites
            print("\033[47;30m[Phase 3/6] Running tests...\033[0m")
            print()
            self.run_syntax_tests()
            self.run_parser_tests()
            self.run_actuator_tests(module_filter)
            self.run_actuator_io_tests()
            self.run_actuator_edge_tests()

            # Phase 4: Print report
            print("\033[47;30m[Phase 6/6] Generating report...\033[0m")
            self.print_report()

            return all(r.is_passed() for r in self.reports.values())
        finally:
            # Always cleanup temp directory
            self.teardown_temp_dir()


def run_self_test(verbose: bool = False, module_filter: str = None) -> bool:
    """Entry point for running self-test"""
    runner = TestRunner(verbose)
    return runner.run_all_tests(module_filter)
