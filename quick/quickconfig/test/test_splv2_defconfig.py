#!/usr/bin/env python3

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quickconfig.actuator.splv2_defconfig import act_splv2_defconfig


class TestEnvironment:
    def __init__(self, top_dir, configs):
        self.top_dir = top_dir
        self.configs = configs

    def get(self, key):
        if key == 'top_dir':
            return self.top_dir
        if key == 'configs':
            return self.configs
        return None

    def get_buildconfigs(self, key):
        return self.configs.get(key)


class SplV2DefconfigTest(unittest.TestCase):
    def setUp(self):
        self.top_dir = tempfile.mkdtemp()
        self.defconfig_dir = os.path.join(
            self.top_dir, 'brandy', 'brandy-2.0', 'spl-2.0',
            'platform', 'chip', 'sun252iw3p1', 'riscv64'
        )
        os.makedirs(self.defconfig_dir)
        self._write_defconfig('nboot_sdcard_defconfig', 'CONFIG_BOOT_SIZE_LIMIT=0x40000\n')
        self._write_defconfig('sboot_sdcard_defconfig', 'CONFIG_BOOT_SIZE_LIMIT=0x40000\n')
        self._write_defconfig('libsecure_defconfig', 'CONFIG_AW_CERT=y\n')
        self.env = TestEnvironment(self.top_dir, {
            'LICHEE_CHIP': 'sun252iw3p1',
            'LICHEE_BRANDY_VER': '2.0',
            'LICHEE_SPL_V2_PRODUCT_CONFIG': 'riscv32-standard.product:riscv64-standard.product',
        })

    def tearDown(self):
        shutil.rmtree(self.top_dir)

    def _write_defconfig(self, name, content):
        with open(os.path.join(self.defconfig_dir, name), 'w') as file:
            file.write(content)

    def _read_defconfig(self, name):
        with open(os.path.join(self.defconfig_dir, name)) as file:
            return file.read()

    def test_updates_each_named_defconfig(self):
        act = act_splv2_defconfig(self.env)
        act.parse_splv2_defconfig({
            'nboot_sdcard_defconfig': ['CONFIG_BOOT_SIZE_LIMIT=0x50000'],
            'riscv64/sboot_sdcard_defconfig': ['# CONFIG_BOOT_SIZE_LIMIT is not set'],
            'libsecure_defconfig': ['# CONFIG_AW_CERT is not set'],
        })

        self.assertIn('CONFIG_BOOT_SIZE_LIMIT=0x50000', self._read_defconfig('nboot_sdcard_defconfig'))
        self.assertIn('# CONFIG_BOOT_SIZE_LIMIT is not set', self._read_defconfig('sboot_sdcard_defconfig'))
        self.assertIn('# CONFIG_AW_CERT is not set', self._read_defconfig('libsecure_defconfig'))

    def test_requires_arch_when_bare_name_is_ambiguous(self):
        riscv32_dir = self.defconfig_dir.replace('riscv64', 'riscv32')
        os.makedirs(riscv32_dir)
        with open(os.path.join(riscv32_dir, 'shared_defconfig'), 'w') as file:
            file.write('CONFIG_TEST=y\n')
        with open(os.path.join(self.defconfig_dir, 'shared_defconfig'), 'w') as file:
            file.write('CONFIG_TEST=y\n')

        with self.assertRaises(SystemExit):
            act_splv2_defconfig(self.env).parse_splv2_defconfig({
                'shared_defconfig': ['CONFIG_TEST=n'],
            })


if __name__ == '__main__':
    unittest.main()
