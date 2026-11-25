#!/usr/bin/env python3
# Copyright (c) 2026 Allwinner Technology Co., Ltd. ALL rights reserved.

import os
import sys

from .common_defconfig import act_common_defconfig


class act_splv2_defconfig:
    """Apply quick-config changes to SPL v2 Kconfig defconfigs."""

    def __init__(self, env):
        self.env = env
        self.top_dir = env.get("top_dir")
        self.chip = self._get_buildconfig("LICHEE_CHIP")
        self.brandy_ver = self._get_buildconfig("LICHEE_BRANDY_VER")
        self.product_configs = self._get_buildconfig("LICHEE_SPL_V2_PRODUCT_CONFIG") or ""

    def _get_buildconfig(self, key):
        if hasattr(self.env, "get_buildconfigs"):
            return self.env.get_buildconfigs(key)

        configs = self.env.get("configs") or {}
        return configs.get(key)

    def _get_architectures(self):
        architectures = []
        for product in self.product_configs.split(':'):
            product = product.strip()
            if not product:
                continue

            arch, separator, _ = product.rpartition('-')
            arch = arch if separator else product
            if arch.endswith('.product'):
                arch = arch[:-len('.product')]
            if arch and arch not in architectures:
                architectures.append(arch)
        return architectures

    def _get_defconfig_root(self):
        if not self.top_dir or not self.brandy_ver or not self.chip:
            return None
        return os.path.join(
            self.top_dir, 'brandy', 'brandy-{}'.format(self.brandy_ver),
            'spl-2.0', 'platform', 'chip', self.chip
        )

    def _invalid_config(self, message):
        print('splv2: {}'.format(message))
        sys.exit(1)

    def _resolve_defconfig(self, name, root, architectures):
        if not isinstance(name, str) or not name:
            self._invalid_config('defconfig name must be a non-empty string')

        normalized_name = os.path.normpath(name)
        if os.path.isabs(name) or normalized_name == '..' or normalized_name.startswith('../'):
            self._invalid_config('defconfig must be relative to {}: {}'.format(root, name))

        # A bare name is convenient for the common case, but must not select an
        # arbitrary architecture when products provide the same defconfig name.
        if os.path.dirname(normalized_name) == '':
            matches = [
                os.path.join(root, arch, normalized_name)
                for arch in architectures
                if os.path.isfile(os.path.join(root, arch, normalized_name))
            ]
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                self._invalid_config(
                    'defconfig {} is present in multiple SPL v2 architectures; '
                    'use <arch>/{}'.format(name, name)
                )
            self._invalid_config('defconfig {} is not used by the selected SPL v2 products'.format(name))

        arch, _, _ = normalized_name.partition(os.sep)
        if arch not in architectures:
            self._invalid_config(
                'architecture {} is not selected by LICHEE_SPL_V2_PRODUCT_CONFIG'.format(arch)
            )

        path = os.path.join(root, normalized_name)
        if not os.path.isfile(path):
            self._invalid_config('defconfig does not exist: {}'.format(path))
        return path

    def parse_splv2_defconfig(self, val):
        if not isinstance(val, dict):
            self._invalid_config('invalid format, need {"<defconfig>": ["CONFIG_FOO=y"]}')

        root = self._get_defconfig_root()
        architectures = self._get_architectures()
        if not root or not os.path.isdir(root):
            print('splv2 defconfig directory not exist, skip it')
            return
        if not architectures:
            self._invalid_config('LICHEE_SPL_V2_PRODUCT_CONFIG is empty')

        # Resolve and validate every entry before modifying any defconfig.
        defconfigs = []
        for name, items in val.items():
            if not isinstance(items, list):
                self._invalid_config('{}: config items must be a list'.format(name))
            defconfigs.append((self._resolve_defconfig(name, root, architectures), items))

        for path, items in defconfigs:
            act_common_defconfig(path, self.env).parse_common_defconfig(items)
