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
# SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT
# NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
# LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
# HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT,
# STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED
# OF THE POSSIBILITY OF SUCH DAMAGE.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#

import os
from collections import OrderedDict


class QuickConfigPreview:
    """Preview quick_config changes before applying them.

    Given an environment parser and config data, this class resolves target
    file paths and formats a human-readable summary of what each config item
    will modify.  When a config has ``depends``, all dependent configs are
    merged so that changes to the same file appear together under one heading.
    """

    # Keys that are meta-info, not actual modifications
    SKIP_KEYS = frozenset({
        'depends', 'desc', 'prepare_note', 'finish_note', 'configs',
        'force_config', 'internal', 'check_distclean', 'sync_env', 'tag',
    })

    def __init__(self, env, data):
        """
        Args:
            env: TinaLinuxEnvironmentParser instance
            data: dict of all quick_config entries (merged common + device)
        """
        self.env = env
        self.data = data

    # ------------------------------------------------------------------
    # Path helpers
    # ------------------------------------------------------------------

    def _resolve_path(self, filename, search_list=None):
        """Resolve a file path from search_list, return first match or None."""
        if search_list is None:
            search_list = self.env.get("search_list")
        for p in search_list:
            path = '{}/{}'.format(p, filename)
            if os.path.exists(path):
                return path
        return None

    def _relative_path(self, filepath):
        """Convert absolute path to relative path from SDK root."""
        if filepath and self.env.get("top_dir"):
            try:
                return os.path.relpath(filepath, self.env.get("top_dir"))
            except ValueError:
                return filepath
        return filepath

    def _resolve_env_path(self):
        """Resolve env.cfg path using same logic as handle_env."""
        env_fils = [
            'env-{}.cfg'.format(self.env.get_buildconfigs('LICHEE_KERNEL_VERSION').rsplit('.', 1)[0]),
            "env.cfg"
        ]
        for p in self.env.get("search_list"):
            for f in env_fils:
                env_path = '{}/{}'.format(p, f)
                if os.path.exists(env_path):
                    return env_path
        return None

    def _resolve_env_nor_path(self):
        """Resolve env_nor.cfg path using same logic as handle_env_nor."""
        env_fils = [
            'env-{}.cfg'.format(self.env.get_buildconfigs('LICHEE_KERNEL_VERSION').rsplit('.', 1)[0]),
            "env_nor.cfg"
        ]
        for p in self.env.get("search_list"):
            for f in env_fils:
                env_path = '{}/{}'.format(p, f)
                if os.path.exists(env_path):
                    return env_path
        return None

    # ------------------------------------------------------------------
    # Per-type preview line collectors (return list of formatted strings)
    # ------------------------------------------------------------------

    def _collect_sysconfig(self, v):
        """Collect sysconfig change lines."""
        lines = []
        if not isinstance(v, dict):
            return lines
        for mainkey, subkeys in v.items():
            if mainkey == 'del_property':
                if isinstance(subkeys, dict):
                    for mk, sks in subkeys.items():
                        if isinstance(sks, dict):
                            for sk in sks:
                                lines.append("    \033[33m[{}]\033[0m \033[31mdel\033[0m {}".format(mk, sk))
                continue
            if not isinstance(subkeys, dict):
                continue
            for subkey, val in subkeys.items():
                lines.append("    \033[33m[{}]\033[0m {} = {}".format(mainkey, subkey, val))
        return lines

    def _collect_board_config(self, v):
        """Collect BoardConfig change lines."""
        lines = []
        if not isinstance(v, dict):
            return lines
        for k, val in v.items():
            if val is None:
                lines.append("    \033[31mdel\033[0m {}".format(k))
            else:
                lines.append("    {} := {}".format(k, val))
        return lines

    def _collect_board_config_item(self, v):
        """Collect BoardConfigItem change lines."""
        lines = []
        if not isinstance(v, dict):
            return lines
        for board_key, board_config in v.items():
            if isinstance(board_config, dict):
                for item, val in board_config.items():
                    if val is True:
                        lines.append("    \033[32madd\033[0m {} -> {}".format(item, board_key))
                    elif val is None:
                        lines.append("    \033[31mremove\033[0m {} from {}".format(item, board_key))
        return lines

    def _render_dts_append_node(self, node_name, content, indent=0):
        """Recursively render an append_node as DTS lines."""
        lines = []
        pad = "    " * indent
        lines.append("{}{} {{".format(pad, node_name))
        for prop_name, prop_val in content.items():
            if prop_name == '__subnodes__':
                continue
            if prop_val is None:
                lines.append("{}    {};".format(pad, prop_name))
            else:
                lines.append("{}    {} = {};".format(pad, prop_name, prop_val))
        if '__subnodes__' in content:
            for sub_name, sub_content in content['__subnodes__'].items():
                lines.extend(self._render_dts_append_node(sub_name, sub_content, indent + 1))
        lines.append("{}{};".format(pad, "}"))
        return lines

    def _collect_device_tree(self, v):
        """Collect device tree change lines rendered as DTS syntax."""
        lines = []
        if not isinstance(v, dict):
            return lines

        # --- First pass: group all property changes by node ---
        # node_name -> { 'set': {prop: val}, 'del': {prop: None}, 'addr': {prop: val} }
        node_props = {}
        # node_name -> { 'path': str, 'is_add': bool }
        node_ops = {}
        # node_name -> full content dict (for append_node)
        node_appends = {}
        # del_node list
        del_nodes = []
        # bootargs dict
        bootargs = {}
        # prefix ops: node_name -> list of (op, prefix, prop_name)
        node_prefixes = {}

        if 'set_property' in v:
            items = v['set_property']
            if isinstance(items, dict):
                for node_name, prop_info in items.items():
                    if not isinstance(prop_info, dict):
                        continue
                    if node_name not in node_props:
                        node_props[node_name] = {}
                    if 'set' not in node_props[node_name]:
                        node_props[node_name]['set'] = {}
                    for prop_name, prop_val in prop_info.items():
                        node_props[node_name]['set'][prop_name] = prop_val

        if 'set_property_with_address' in v:
            items = v['set_property_with_address']
            if isinstance(items, dict):
                for node_name, prop_info in items.items():
                    if not isinstance(prop_info, dict):
                        continue
                    if node_name not in node_props:
                        node_props[node_name] = {}
                    if 'addr' not in node_props[node_name]:
                        node_props[node_name]['addr'] = {}
                    for prop_name, prop_val in prop_info.items():
                        node_props[node_name]['addr'][prop_name] = prop_val

        if 'del_property' in v:
            items = v['del_property']
            if isinstance(items, dict):
                for node_name, prop_info in items.items():
                    if not isinstance(prop_info, dict):
                        continue
                    if node_name not in node_props:
                        node_props[node_name] = {}
                    if 'del' not in node_props[node_name]:
                        node_props[node_name]['del'] = {}
                    for prop_name in prop_info:
                        node_props[node_name]['del'][prop_name] = None

        if 'add_node' in v:
            items = v['add_node']
            if isinstance(items, list):
                for node_info in items:
                    if not isinstance(node_info, dict) or 'name' not in node_info:
                        continue
                    name = node_info['name']
                    path = node_info.get('path', '')
                    if name not in node_ops:
                        node_ops[name] = {}
                    node_ops[name]['path'] = path
                    node_ops[name]['is_add'] = True

        if 'del_node' in v:
            items = v['del_node']
            if isinstance(items, list):
                for node_info in items:
                    if isinstance(node_info, dict) and 'name' in node_info:
                        del_nodes.append(node_info)

        if 'bootargs' in v:
            bootargs = v['bootargs']
            if not isinstance(bootargs, dict):
                bootargs = {}

        if 'append_node' in v:
            items = v['append_node']
            if isinstance(items, dict):
                node_appends.update(items)

        if 'add_prefix' in v:
            items = v['add_prefix']
            if isinstance(items, dict):
                for node_name, prop_info in items.items():
                    if not isinstance(prop_info, dict):
                        continue
                    if node_name not in node_prefixes:
                        node_prefixes[node_name] = []
                    for prop_name, prop_val in prop_info.items():
                        node_prefixes[node_name].append(('add', prop_val, prop_name))

        if 'del_prefix' in v:
            items = v['del_prefix']
            if isinstance(items, dict):
                for node_name, prop_info in items.items():
                    if not isinstance(prop_info, dict):
                        continue
                    if node_name not in node_prefixes:
                        node_prefixes[node_name] = []
                    for prop_name, prop_val in prop_info.items():
                        node_prefixes[node_name].append(('del', prop_val, prop_name))

        # --- Second pass: render ---

        # del_node entries
        for node_info in del_nodes:
            name = node_info['name']
            path = node_info.get('path', '')
            ref = '&{}'.format(name) if not name.startswith('&') else name
            lines.append("    \033[31m/delete-node/ {}\033[0m;".format(ref))
            if path:
                lines.append("    \033[90m  (path: {})\033[0m".format(path))

        # add_node entries (without property changes — bare node)
        for name, ops in node_ops.items():
            if ops.get('is_add') and name not in node_props and name not in node_appends:
                ref = '&{}'.format(name) if not name.startswith('&') else name
                path = ops.get('path', '')
                lines.append("    \033[32m{} {{\033[0m".format(ref))
                lines.append("    \033[32m}};\033[0m")
                if path:
                    lines.append("    \033[90m    /* path: {} */\033[0m".format(path))

        # Nodes with property changes (set/del/addr)
        rendered_add_nodes = set()
        for node_name, props in node_props.items():
            ref = '&{}'.format(node_name) if not node_name.startswith('&') else node_name
            # If this node was also an add_node, show path
            path_info = ''
            if node_name in node_ops and node_ops[node_name].get('is_add'):
                path_info = node_ops[node_name].get('path', '')
                rendered_add_nodes.add(node_name)

            lines.append("    {} {{".format(ref))
            if path_info:
                lines.append("    \033[90m        /* path: {} */\033[0m".format(path_info))
            for prop_name, prop_val in props.get('set', {}).items():
                lines.append("        \033[33m{} = {};\033[0m".format(prop_name, prop_val))
            for prop_name, prop_val in props.get('addr', {}).items():
                lines.append("        \033[33m{} = {};  /* with address */\033[0m".format(prop_name, prop_val))
            for prop_name in props.get('del', {}):
                lines.append("        \033[31m/delete-property/ {};\033[0m".format(prop_name))
            # prefix ops for this node
            if node_name in node_prefixes:
                for op, prefix, prop_name in node_prefixes[node_name]:
                    if op == 'add':
                        lines.append("        \033[32m{} {}\033[0m;".format(prefix, prop_name))
                    else:
                        lines.append("        \033[31mremove {} from {}\033[0m;".format(prefix, prop_name))
            lines.append("    };")

        # add_node entries that also had property changes (already rendered above)
        # Skip re-rendering them as bare nodes

        # Prefix-only nodes (no set/del/addr but has prefix ops)
        for node_name, prefix_list in node_prefixes.items():
            if node_name in node_props:
                continue  # already rendered above
            ref = '&{}'.format(node_name) if not node_name.startswith('&') else node_name
            lines.append("    {} {{".format(ref))
            for op, prefix, prop_name in prefix_list:
                if op == 'add':
                    lines.append("        \033[32m{} {}\033[0m;".format(prefix, prop_name))
                else:
                    lines.append("        \033[31mremove {} from {}\033[0m;".format(prefix, prop_name))
            lines.append("    };")

        # append_node entries — render full DTS tree
        for node_name, content in node_appends.items():
            dts_lines = self._render_dts_append_node(node_name, content, indent=0)
            for dl in dts_lines:
                lines.append("    " + dl)

        # bootargs — render under chosen node
        if bootargs:
            lines.append("    chosen {")
            lines.append("        bootargs = {")
            for k, val in bootargs.items():
                if val is None:
                    lines.append("            \033[31m{}  /* delete */\033[0m".format(k))
                else:
                    lines.append("            \033[33m{}={}\033[0m".format(k, val))
            lines.append("        };")
            lines.append("    };")

        return lines

    def _collect_defconfig(self, v):
        """Collect defconfig change lines (kernel, uboot, rtos, openwrt)."""
        lines = []
        if not isinstance(v, list):
            return lines
        for item in v:
            lines.append("    {}".format(item))
        return lines

    def _collect_env(self, v):
        """Collect env.cfg change lines."""
        lines = []
        if not isinstance(v, list):
            return lines
        for val_dict in v:
            if not isinstance(val_dict, dict):
                continue
            name = val_dict.get('name', '?')
            method = val_dict.get('method', '?')
            val = val_dict.get('val', '')
            if method == 'del':
                lines.append("    \033[31mdel\033[0m {}".format(name))
            elif method == 'append':
                lines.append("    \033[33mappend\033[0m {} += {}".format(name, val))
            else:
                lines.append("    {} = {}".format(name, val))
        return lines

    def _collect_partition(self, v):
        """Collect partition change lines."""
        lines = []
        if isinstance(v, dict):
            for part_name, props in v.items():
                if isinstance(props, dict):
                    # Check for delete operation first
                    if props.get('del') is True:
                        lines.append("    \033[31mdel\033[0m {}".format(part_name))
                    else:
                        size = props.get('size', '?')
                        lines.append("    {} (size: {})".format(part_name, size))
                else:
                    lines.append("    {} = {}".format(part_name, props))
        elif isinstance(v, list):
            for item in v:
                if isinstance(item, dict):
                    name = item.get('name', '?')
                    # Check for delete operation first
                    if item.get('del') is True:
                        lines.append("    \033[31mdel\033[0m {}".format(name))
                    else:
                        size = item.get('size', '?')
                        lines.append("    {} (size: {})".format(name, size))
                else:
                    lines.append("    {}".format(item))
        return lines

    def _collect_bootpkg(self, v):
        """Collect boot_package.cfg change lines."""
        lines = []
        if not isinstance(v, dict):
            return lines
        for item,val in v.items():
            if item.endswith('-enable'):
                real_item = item[:-len('-enable')]
                if val == 1:
                    lines.append("    \033[32menable\033[0m {}".format(real_item))
                else:
                    lines.append("    \033[31mdisable\033[0m {}".format(real_item))
            else:
                lines.append("    {} = {}".format(item, val))
        return lines

    def _collect_boot0(self, v):
        """Collect boot0 config change lines."""
        lines = []
        if not isinstance(v, dict):
            return lines
        for filename, configs in v.items():
            if isinstance(configs, dict):
                for k, val in configs.items():
                    if val is None:
                        lines.append("    {} -> \033[31mcomment out\033[0m {}".format(filename, k))
                    elif val is True:
                        lines.append("    {} -> \033[32menable\033[0m {}".format(filename, k))
                    elif val is False:
                        lines.append("    {} -> \033[31mdisable\033[0m {}".format(filename, k))
                    else:
                        lines.append("    {} -> {} = {}".format(filename, k, val))
        return lines

    def _collect_openwrt_makefile(self, v):
        """Collect openwrt board Makefile change lines."""
        lines = []
        if not isinstance(v, dict):
            return lines
        for k, val in v.items():
            lines.append("    {} = {}".format(k, val))
        return lines

    # ------------------------------------------------------------------
    # File path resolution per handler key
    # ------------------------------------------------------------------

    def _resolve_filepath(self, k1):
        """Resolve the target file path for a given handler key.

        Returns the absolute path, or None if the handler should be skipped.
        """
        if k1 == 'sysconfig':
            return self.env.get("syconfig_path")

        if k1 == 'rtos_sysconfig':
            if self.env.get("rtos_project") is not None:
                return '{}/rtos/board/{}/{}/configs/sys_config.fex'.format(
                    self.env.get("top_dir"),
                    self.env.get("rtos_device"),
                    self.env.get("rtos_plat"))
            return None

        if k1 == 'board.dts':
            return self.env.get("kernel_dts_path")

        if k1 == 'uboot-board.dts':
            return self.env.get("uboot_dts_path")

        if k1 == 'spl.dts':
            return self.env.get("spl_dts_path")

        if k1 == 'BoardConfig':
            return self._resolve_path('BoardConfig.mk')

        if k1 == 'BoardConfig_nor':
            return self._resolve_path('BoardConfig_nor.mk')

        if k1 == 'BoardConfigItem':
            return self._resolve_path('BoardConfig.mk')

        if k1 == 'BoardConfigItem_nor':
            return self._resolve_path('BoardConfig_nor.mk')

        if k1 == 'kernel':
            return self.env.get("kernel_defconf")

        if k1 == 'kernel_recovery':
            return self.env.get("kernel_recovery_defconf")

        if k1 == 'uboot':
            return self.env.get("uboot_defconfig_path")

        if k1 == 'uboot_nor':
            return self.env.get("uboot_nor_defconfig_path")

        if k1 == 'uboot_efex':
            return self.env.get("uboot_efex_defconfig_path")

        if k1 == 'openwrt':
            lichee_ic = self.env.get_buildconfigs('LICHEE_IC')
            lichee_board = self.env.get_buildconfigs('LICHEE_BOARD')
            top_dir = self.env.get("top_dir")
            path1 = '{}/target/{}/openwrt/{}-{}/defconfig'.format(
                top_dir, lichee_ic, lichee_ic, lichee_board)
            if os.path.exists(path1):
                return path1
            return '{}/openwrt/target/{}/{}-{}/defconfig'.format(
                top_dir, lichee_ic, lichee_ic, lichee_board)

        if k1 == 'openwrt_board_makefile':
            lichee_ic = self.env.get_buildconfigs('LICHEE_IC')
            lichee_board = self.env.get_buildconfigs('LICHEE_BOARD')
            top_dir = self.env.get("top_dir")
            path1 = '{}/target/{}/openwrt/{}-{}/Makefile'.format(
                top_dir, lichee_ic, lichee_ic, lichee_board)
            if os.path.exists(path1):
                return path1
            return '{}/openwrt/target/{}/{}-{}/Makefile'.format(
                top_dir, lichee_ic, lichee_ic, lichee_board)

        if k1 == 'env':
            return self._resolve_env_path()

        if k1 == 'env_nor':
            return self._resolve_env_nor_path()

        if k1 == 'partition':
            return self._resolve_path('sys_partition.fex')

        if k1 == 'partition_nor':
            return self._resolve_path('sys_partition_nor.fex')

        if k1 == 'del_all_partition':
            return self._resolve_path('sys_partition.fex')

        if k1 == 'bootpkg':
            filepath = self._resolve_path('boot_package.cfg')
            if filepath is None:
                filepath = self._resolve_path(
                    'boot_package.cfg',
                    [self.env.get("board_config_dir") + '/../default/'])
            return filepath

        if k1 == 'bootpkg_nor':
            filepath = self._resolve_path('boot_package_nor.cfg')
            if filepath is None:
                filepath = self._resolve_path(
                    'boot_package_nor.cfg',
                    [self.env.get("board_config_dir") + '/../default/'])
            return filepath

        if k1 == 'rtos':
            if self.env.get("rtos_project") is not None:
                return '{}/rtos/lichee/rtos/projects/{}/{}/defconfig'.format(
                    self.env.get("top_dir"),
                    self.env.get("rtos_device"),
                    self.env.get("rtos_plat"))
            return None

        if k1 == 'boot0':
            lichee_chip = self.env.get_buildconfigs('LICHEE_CHIP')
            return '{}/brandy/brandy-2.0/spl/board/{}'.format(
                self.env.get("top_dir"), lichee_chip)

        if k1 == 'cmd':
            return None  # commands have no single target file

        if k1 == 'sync_nand_map':
            return self.env.get("kernel_dts_path")

        if k1 == 'amp_reserved_memory':
            return self.env.get("kernel_dts_path")

        return None

    # ------------------------------------------------------------------
    # Type-specific collect dispatch
    # ------------------------------------------------------------------

    _COLLECT_DISPATCH = {
        'sysconfig':          '_collect_sysconfig',
        'rtos_sysconfig':     '_collect_sysconfig',
        'BoardConfig':        '_collect_board_config',
        'BoardConfig_nor':    '_collect_board_config',
        'BoardConfigItem':    '_collect_board_config_item',
        'BoardConfigItem_nor': '_collect_board_config_item',
        'board.dts':          '_collect_device_tree',
        'uboot-board.dts':    '_collect_device_tree',
        'spl.dts':            '_collect_device_tree',
        'kernel':             '_collect_defconfig',
        'kernel_recovery':    '_collect_defconfig',
        'uboot':              '_collect_defconfig',
        'uboot_nor':          '_collect_defconfig',
        'uboot_efex':         '_collect_defconfig',
        'rtos':               '_collect_defconfig',
        'openwrt':            '_collect_defconfig',
        'env':                '_collect_env',
        'env_nor':            '_collect_env',
        'partition':          '_collect_partition',
        'partition_nor':      '_collect_partition',
        'bootpkg':            '_collect_bootpkg',
        'bootpkg_nor':        '_collect_bootpkg',
        'boot0':              '_collect_boot0',
        'openwrt_board_makefile': '_collect_openwrt_makefile',
    }

    # ------------------------------------------------------------------
    # Print one config's changes (grouped by file)
    # ------------------------------------------------------------------

    def _print_config(self, quick_config_name, is_dep=False):
        """Print changes for a single config, grouped by file.

        Args:
            quick_config_name: the config to print
            is_dep: True if this is a dependency (shown with label)
        """
        if quick_config_name not in self.data:
            return

        config_data = self.data[quick_config_name]
        desc = config_data.get('desc', '')

        # Header
        if is_dep:
            label = "\033[33m[depends: {}]\033[0m".format(quick_config_name)
        else:
            label = "\033[1;36m[{}]\033[0m".format(quick_config_name)
        if desc:
            print("\n  {} - {}".format(label, desc.capitalize()))
        else:
            print("\n  {}".format(label))

        # Collect changes grouped by file
        file_changes = OrderedDict()

        for k1, v1 in config_data.items():
            k1 = str(k1)
            if k1 in self.SKIP_KEYS:
                continue
            if k1 == 'gen_dts_base':
                continue

            filepath = self._resolve_filepath(k1)

            # Skip handlers whose file path cannot be resolved
            if filepath is None and k1 not in ('cmd', 'del_all_partition',
                                                'sync_nand_map', 'amp_reserved_memory'):
                if k1 in self._COLLECT_DISPATCH:
                    continue

            # Collect lines via type-specific method
            method_name = self._COLLECT_DISPATCH.get(k1)
            if method_name:
                new_lines = getattr(self, method_name)(v1)
            elif k1 == 'cmd':
                new_lines = []
                if isinstance(v1, list):
                    for cmd in v1:
                        new_lines.append("    \033[33mcmd\033[0m: {}".format(cmd))
            elif k1 == 'del_all_partition':
                new_lines = ["    \033[31mdel_all_partition\033[0m ({})".format(v1)]
            elif k1 == 'sync_nand_map':
                new_lines = ["    sync_nand_map"]
            elif k1 == 'amp_reserved_memory':
                new_lines = ["    amp_reserved_memory update"]
            else:
                new_lines = ["  \033[33munknown type: {}\033[0m".format(k1)]

            if filepath not in file_changes:
                file_changes[filepath] = []
            file_changes[filepath].extend(new_lines)

        # Print grouped by file
        if not file_changes:
            print("    \033[33m(no file changes)\033[0m")
            return

        for filepath, lines in file_changes.items():
            rel_path = self._relative_path(filepath) if filepath else '(commands)'
            print("    \033[36m{}\033[0m:".format(rel_path))
            for line in lines:
                print("  {}".format(line))

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def preview(self, quick_config_name, visited=None):
        """Preview all changes that will be made by the selected quick_config.

        Depends are printed first (in order, recursively), each with its own
        section header, then the main config.
        """
        if visited is None:
            visited = set()
        if quick_config_name in visited:
            return
        visited.add(quick_config_name)

        if quick_config_name not in self.data:
            return

        config_data = self.data[quick_config_name]
        is_top = len(visited) == 1

        # Print depends first (recursive), each as its own section
        if 'depends' in config_data:
            for dep in config_data['depends']:
                self.preview(dep, visited)

        # Print this config's own changes
        self._print_config(quick_config_name, is_dep=not is_top)