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
# IN ALLWINNERS' SDK OR PRODUCTS, YOU SHALL BE SOLELY RESPONSIBLE TO OBTAIN
# ALL APPROPRIATELY REQUIRED THIRD PARTY LICENCES.
# ALLWINNER SHALL HAVE NO WARRANTY, INDEMNITY OR OTHER OBLIGATIONS WITH RESPECT TO MATTERS
# COVERED UNDER ANY REQUIRED THIRD PARTY LICENSE.
# YOU ARE SOLELY RESPONSIBLE FOR YOUR USAGE OF THIRD PARTY'S TECHNOLOGY.
#
# THIS SOFTWARE IS PROVIDED BY ALLWINNER "AS IS" AND TO THE MAXIMUM EXTENT
# PERMITTED BY LAW, ALLWINNER EXPRESSLY DISCLAIMS ALL WARRANTIES OF ANY KIND,
# WHETHER EXPRESS, IMPLIED OR STATUTORY, INCLUDING WITHOUT LIMITATION REGARDING
# THE TITLE, NON-INFRINGEMENT, ACCURACY, CONDITION, COMPLETENESS, PERFORMANCE
# OR MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE.
# IN NO EVENT SHALL ALLWINNER BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
# SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT
# NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
# LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
# HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT,
# STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED
# OF THE POSSIBILITY OF SUCH DAMAGE.
#
# Author: Quick Config Team
#

import os
import sys
import re

"""
Parse and modify the sample configuration file.

Args:
    val: dict with format:
        {
            "key1": "value1",
            "key2": "value2",
            ...
        }
"""

from quickconfig.utils import backup_file, DiffSummary, do_cmd


class act_sample_conf:
    def __init__(self, conf_path):
        self.conf_path = conf_path

    def parse_sample_conf(self, val):
        if not os.path.exists(self.conf_path):
            print(f"Error: {self.conf_path} not exists")
            return

        if not isinstance(val, dict):
            print('sample_conf: invalid format, need dict')
            sys.exit(1)

        backup_file(self.conf_path)

        item_dict = {}
        for key, new_val in val.items():
            item_dict[key] = {
                'new_val': new_val,
                'done': False
            }

        tmp_file = self.conf_path + '.quick_config_tmp'

        with open(self.conf_path, 'r') as f_in:
            lines = f_in.readlines()

        with open(tmp_file, 'w') as f_out:
            for line in lines:
                stripped = line.strip()

                if stripped.startswith('#') or stripped.startswith('[') or stripped == '':
                    f_out.write(line)
                    continue

                match = re.match(r'^(\w+)\s*=\s*(.+?)(?:\s*#.*)?$', stripped)
                if match:
                    key = match.group(1)
                    original_value = match.group(2).strip()
                    comment_match = re.search(r'#.*$', line)
                    comment = comment_match.group(0) if comment_match else ''

                    if key in item_dict:
                        new_val = item_dict[key]['new_val']

                        if isinstance(new_val, str):
                            formatted_val = f'"{new_val}"' if not new_val.startswith('"') else new_val
                        elif isinstance(new_val, bool):
                            formatted_val = '1' if new_val else '0'
                        elif isinstance(new_val, (int, float)):
                            formatted_val = str(new_val)
                        else:
                            formatted_val = str(new_val)

                        indent_match = re.match(r'^(\s*)', line)
                        indent = indent_match.group(1) if indent_match else ''

                        if comment:
                            new_line = f'{indent}{key} = {formatted_val}    {comment}\n'
                        else:
                            new_line = f'{indent}{key} = {formatted_val}\n'

                        f_out.write(new_line)
                        item_dict[key]['done'] = True

                        print(f"  {key}: {original_value} -> {formatted_val}")
                    else:
                        f_out.write(line)
                else:
                    f_out.write(line)

        for key, data in item_dict.items():
            if not data['done']:
                new_val = data['new_val']
                if isinstance(new_val, str):
                    formatted_val = f'"{new_val}"' if not new_val.startswith('"') else new_val
                elif isinstance(new_val, bool):
                    formatted_val = '1' if new_val else '0'
                elif isinstance(new_val, (int, float)):
                    formatted_val = str(new_val)
                else:
                    formatted_val = str(new_val)

                f_out.write(f'{key} = {formatted_val}\n')
                print(f"  Added {key} = {formatted_val}")

        do_cmd(f'mv {tmp_file} {self.conf_path}')

        diff = DiffSummary()
        diff.record_diff(self.conf_path)
