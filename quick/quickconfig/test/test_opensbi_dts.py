#!/usr/bin/env python3

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quickconfig.parser.tinalinux import TinaLinuxParser


class TestEnvironment:
    def __init__(self, opensbi_dts_path):
        self.opensbi_dts_path = opensbi_dts_path

    def get(self, key):
        if key == 'opensbi_dts_path':
            return self.opensbi_dts_path
        return None


class OpenSbiDtsTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.dts_path = os.path.join(self.temp_dir, 'opensbi.dts')
        with open(self.dts_path, 'w') as file:
            file.write('#include "opensbi.dtsi"\n')

    def tearDown(self):
        shutil.rmtree(self.temp_dir)

    def test_handler_appends_opensbi_overlay(self):
        parser = TinaLinuxParser.__new__(TinaLinuxParser)
        parser.env = TestEnvironment(self.dts_path)
        parser.handle_opensbi_dts('opensbi.dts', {
            'append_node': {
                '&opensbi': {
                    'status': '"okay"',
                },
            },
        })

        with open(self.dts_path) as file:
            content = file.read()
        self.assertIn('&opensbi {', content)
        self.assertIn('status = "okay";', content)


if __name__ == '__main__':
    unittest.main()
