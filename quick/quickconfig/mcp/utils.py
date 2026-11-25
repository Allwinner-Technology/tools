#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Quick MCP Utils - Helper functions for MCP implementation

"""
MCP Helper Functions
- Buildconfig auto-discovery
- Environment info extraction
"""

import os
import sys
import json
import re
import subprocess

# Add pylib paths for imports
script_dir = os.path.dirname(os.path.abspath(__file__))
pylib_path = os.path.join(script_dir, '../../pylib')
sys.path.insert(0, os.path.join(pylib_path, 'json5-0.9.25'))

import json5


def find_buildconfig(start_dir: str = None) -> str:
    """
    Auto-discover .buildconfig file by searching upward from start_dir

    Search order:
    1. From start_dir (or cwd) upward
    2. From the script's own location (tools/quick/) upward
       This handles the case where MCP server cwd != SDK root

    Args:
        start_dir: Starting directory for search (default: current working directory)

    Returns:
        Path to .buildconfig file, or None if not found
    """
    search_dirs = []

    if start_dir is not None:
        search_dirs.append(start_dir)
    else:
        search_dirs.append(os.getcwd())

    # Fallback: search from the script's location upward
    # quick_mcp is at <sdk_root>/tools/quick/quick_mcp
    # so going up 2 levels from quickconfig/mcp/ reaches <sdk_root>/tools/quick/
    # and going up 2 more reaches <sdk_root>/
    script_dir = os.path.dirname(os.path.abspath(__file__))
    # script_dir = <sdk_root>/tools/quick/quickconfig/mcp/
    sdk_root_hint = os.path.normpath(os.path.join(script_dir, '../../..'))
    if sdk_root_hint not in search_dirs:
        search_dirs.append(sdk_root_hint)

    for search_dir in search_dirs:
        current_dir = os.path.abspath(search_dir)
        while current_dir != '/':
            buildconfig_path = os.path.join(current_dir, '.buildconfig')
            if os.path.exists(buildconfig_path):
                return buildconfig_path
            current_dir = os.path.dirname(current_dir)

    return None


def load_buildconfig(filepath: str) -> dict:
    """
    Load environment variables from .buildconfig file

    Args:
        filepath: Path to .buildconfig file

    Returns:
        Dictionary of key-value pairs
    """
    configs = {}
    pattern = re.compile(r'^export ([^\s]+)=(.*)$')

    with open(filepath, 'r') as f:
        for line in f:
            match = pattern.search(line)
            if not match:
                continue
            key = match.group(1)
            val = match.group(2)
            configs[key] = val

    return configs


def get_device_info(buildconfig_path: str) -> dict:
    """
    Extract device information from buildconfig

    Args:
        buildconfig_path: Path to .buildconfig file

    Returns:
        Dictionary containing device info
    """
    configs = load_buildconfig(buildconfig_path)

    device_info = {
        'IC': configs.get('LICHEE_IC', ''),
        'Board': configs.get('LICHEE_BOARD', ''),
        'LinuxDev': configs.get('LICHEE_LINUX_DEV', ''),
        'KernelVer': configs.get('LICHEE_KERN_VER', ''),
        'Chip': configs.get('LICHEE_CHIP', ''),
        'BrandyVer': configs.get('LICHEE_BRANDY_VER', ''),
        'BoardConfigDir': configs.get('LICHEE_BOARD_CONFIG_DIR', ''),
        'TopDir': configs.get('LICHEE_TOP_DIR', ''),
        'Flash': configs.get('LICHEE_FLASH', ''),
        'KernelVersion': configs.get('LICHEE_KERNEL_VERSION', ''),
    }

    return device_info


def get_board_config_dir(buildconfig_path: str) -> str:
    """
    Get board config directory path

    Args:
        buildconfig_path: Path to .buildconfig file

    Returns:
        Board config directory path
    """
    configs = load_buildconfig(buildconfig_path)
    return configs.get('LICHEE_BOARD_CONFIG_DIR', '')


def get_quick_config_json_path(buildconfig_path: str) -> str:
    """
    Get quick_config.json file path for current device

    Args:
        buildconfig_path: Path to .buildconfig file

    Returns:
        Path to quick_config.json
    """
    board_config_dir = get_board_config_dir(buildconfig_path)

    # First try device-specific quick_config.json
    quick_config_path = os.path.join(board_config_dir, 'quick_config.json')
    if os.path.exists(quick_config_path):
        return quick_config_path

    # Fall back to default quick_config.json
    default_path = os.path.join(board_config_dir, '../default/quick_config.json')
    if os.path.exists(default_path):
        return os.path.normpath(default_path)

    return None


# Shown when neither the board nor the chip-default quick_config.json exists, so agents
# don't mistake an empty result for "nothing to configure" and know how to proceed.
QUICK_CONFIG_MISSING_HINT = (
    "当前板级/芯片没有 quick_config.json，quick_config 联动（一键配置项）不可用。"
    "请先确认已用 `./build.sh config` 选中目标板；若该板确实支持 quick_config，"
    "请补齐 device/config/chips/<IC>/configs/<BOARD>/quick_config.json"
    "（可参考同芯片已配板的模板，如 device/config/chips/mr153/configs/evb1/quick_config.json）。"
)


def quick_config_json_missing(buildconfig_path: str) -> bool:
    """Return True when neither the board nor the chip-default quick_config.json exists."""
    return get_quick_config_json_path(buildconfig_path) is None


def load_quick_config_json(buildconfig_path: str) -> dict:
    """
    Load quick_config.json content

    Args:
        buildconfig_path: Path to .buildconfig file

    Returns:
        Dictionary containing quick_config entries
    """
    quick_config_path = get_quick_config_json_path(buildconfig_path)
    if quick_config_path is None:
        return {}

    with open(quick_config_path, 'r') as f:
        return json5.load(f)


def get_supported_files(buildconfig_path: str) -> dict:
    """
    Get list of supported configuration files with their paths

    Args:
        buildconfig_path: Path to .buildconfig file

    Returns:
        Dictionary of file categories and their paths
    """
    configs = load_buildconfig(buildconfig_path)
    board_config_dir = configs.get('LICHEE_BOARD_CONFIG_DIR', '')
    kernel_ver = configs.get('LICHEE_KERN_VER', '')
    top_dir = configs.get('LICHEE_TOP_DIR', '')
    linux_dev = configs.get('LICHEE_LINUX_DEV', '')
    chip = configs.get('LICHEE_CHIP', '')
    uboot_ver = configs.get('LICHEE_BRANDY_UBOOT_VER', '')
    brandy_ver = configs.get('LICHEE_BRANDY_VER', '')

    files = {}

    # System config files
    files['sys_config'] = os.path.join(board_config_dir, 'sys_config.fex')

    # Device tree files
    kernel_dts = os.path.join(board_config_dir, kernel_ver, 'board.dts')
    if not os.path.exists(kernel_dts):
        kernel_dts = os.path.join(board_config_dir, 'board.dts')
    files['board_dts'] = kernel_dts

    uboot_dts = os.path.join(board_config_dir, f'uboot-{uboot_ver}', 'uboot-board.dts')
    if not os.path.exists(uboot_dts):
        uboot_dts = os.path.join(board_config_dir, 'uboot-board.dts')
    files['uboot_dts'] = uboot_dts if os.path.exists(uboot_dts) else None

    spl_dts = os.path.join(board_config_dir, 'spl.dts')
    files['spl_dts'] = spl_dts if os.path.exists(spl_dts) else None

    # BoardConfig files
    files['BoardConfig'] = os.path.join(board_config_dir, linux_dev, 'BoardConfig.mk')
    files['BoardConfig_nor'] = os.path.join(board_config_dir, linux_dev, 'BoardConfig_nor.mk')

    # Partition files
    files['sys_partition'] = os.path.join(board_config_dir, linux_dev, 'sys_partition.fex')
    files['sys_partition_nor'] = os.path.join(board_config_dir, linux_dev, 'sys_partition_nor.fex')

    # Env files
    files['env_cfg'] = os.path.join(board_config_dir, linux_dev, 'env.cfg')
    files['env_nor_cfg'] = os.path.join(board_config_dir, linux_dev, 'env_nor.cfg')

    # Boot package files
    files['boot_package'] = os.path.join(board_config_dir, 'boot_package.cfg')
    files['boot_package_nor'] = os.path.join(board_config_dir, 'boot_package_nor.cfg')

    # Kernel defconfig
    files['kernel_defconfig'] = configs.get('LICHEE_KERN_DEFCONF_ABSOLUTE', '')

    # U-Boot defconfig
    if '20' not in uboot_ver:
        uboot_config_path = f'{top_dir}/brandy/brandy-{brandy_ver}/u-boot-2018/configs/'
    else:
        uboot_config_path = f'{top_dir}/brandy/brandy-{brandy_ver}/u-boot-bsp/configs/'

    uboot_defconfig = configs.get('LICHEE_BRANDY_DEFCONF', '')
    files['uboot_defconfig'] = os.path.join(uboot_config_path, uboot_defconfig) if uboot_defconfig else None

    # Quick config
    files['quick_config_json'] = get_quick_config_json_path(buildconfig_path)

    # Filter out None values and non-existent paths
    result = {}
    for key, path in files.items():
        if path and os.path.exists(path):
            result[key] = path

    return result


def get_quick_config_entries_info(buildconfig_path: str) -> list:
    """
    Get list of quick_config entries with descriptions

    Args:
        buildconfig_path: Path to .buildconfig file

    Returns:
        List of dicts containing entry name, description, and tag
    """
    quick_config_data = load_quick_config_json(buildconfig_path)

    entries = []
    for name, config in quick_config_data.items():
        if not isinstance(config, dict):
            continue

        entry_info = {
            'name': name,
            'description': config.get('desc', ''),
            'tag': config.get('tag', 'others'),
            'internal': config.get('internal', False),
            'has_prepare_note': 'prepare_note' in config,
            'has_finish_note': 'finish_note' in config,
            'has_depends': 'depends' in config,
        }
        entries.append(entry_info)

    return entries


# Supported quick_config item types (from handlers)
QUICK_CONFIG_TYPES = {
    'sysconfig': 'System configuration (sys_config.fex)',
    'rtos_sysconfig': 'RTOS system configuration',
    'bootpkg': 'Boot package configuration (boot_package.cfg)',
    'bootpkg_nor': 'NOR boot package configuration',
    'board.dts': 'Kernel device tree (board.dts)',
    'uboot-board.dts': 'U-Boot device tree',
    'spl.dts': 'SPL device tree',
    'BoardConfig': 'Board configuration (BoardConfig.mk)',
    'BoardConfig_nor': 'NOR board configuration',
    'BoardConfigItem': 'Board config item modification',
    'BoardConfigItem_nor': 'NOR board config item',
    'kernel': 'Kernel defconfig',
    'kernel_recovery': 'Kernel recovery defconfig',
    'openwrt': 'OpenWrt defconfig',
    'openwrt_board_makefile': 'OpenWrt board Makefile',
    'env': 'Environment variables (env.cfg)',
    'env_nor': 'NOR environment variables',
    'partition': 'Partition configuration',
    'partition_nor': 'NOR partition configuration',
    'del_all_partition': 'Delete all partitions',
    'rtos': 'RTOS defconfig',
    'uboot': 'U-Boot defconfig',
    'uboot_nor': 'NOR U-Boot defconfig',
    'uboot_efex': 'EFEX U-Boot defconfig',
    'boot0': 'Boot0 configuration',
    'cmd': 'Execute shell commands',
    'sync_nand_map': 'Sync NAND map',
    'amp_reserved_memory': 'AMP reserved memory',
    'gen_dts_base': 'Generate device tree base',
}


def get_supported_config_types() -> dict:
    """
    Get supported quick_config item types with descriptions

    Returns:
        Dictionary of type names and descriptions
    """
    return QUICK_CONFIG_TYPES


def _find_toolchain_cross_compile(toolchain_path: str) -> str:
    """Find cross-compile prefix in toolchain directory"""
    if not toolchain_path or not os.path.exists(toolchain_path):
        return ''
    try:
        cmd = f'find {toolchain_path} -perm /a+x -a -regex \'.*-gcc\' | head -n 1'
        ret, out = subprocess.getstatusoutput(cmd)
        if ret == 0 and out.endswith('-gcc'):
            return out[:-3]
    except Exception:
        pass
    return ''


def _find_rtos_project(top_dir: str, rtos_project: str) -> tuple:
    """Find RTOS device and platform from project name"""
    if not rtos_project or not top_dir:
        return None, None
    try:
        cmd = f'find {top_dir}/rtos/lichee/rtos/projects/ -maxdepth 2 -mindepth 2 -type d'
        ret, out = subprocess.getstatusoutput(cmd)
        if ret == 0:
            for p in out.split():
                p = p.partition(f'{top_dir}/rtos/lichee/rtos/projects/')[2]
                if p.replace('/', '_') == rtos_project:
                    parts = p.split('/')
                    if len(parts) >= 2:
                        return parts[0], parts[1]
    except Exception:
        pass
    return None, None


def get_tinalinux_env(buildconfig_path: str) -> dict:
    """
    Build environment dict for actuator initialization.
    Mirrors TinaLinuxEnvironmentParser.init_cfgval() logic.

    Args:
        buildconfig_path: Path to .buildconfig file

    Returns:
        Dictionary with all paths and info needed by actuators
    """
    configs = load_buildconfig(buildconfig_path)

    board_config_dir = configs.get('LICHEE_BOARD_CONFIG_DIR', '')
    if board_config_dir and not board_config_dir.endswith('/'):
        board_config_dir += '/'
    linux_dev = configs.get('LICHEE_LINUX_DEV', '')
    kernel_ver = configs.get('LICHEE_KERN_VER', '')
    top_dir = configs.get('LICHEE_TOP_DIR', '')
    bsp_path = configs.get('LICHEE_BSP_DIR', '')
    chip = configs.get('LICHEE_CHIP', '')
    uboot_ver = configs.get('LICHEE_BRANDY_UBOOT_VER', '')
    brandy_ver = configs.get('LICHEE_BRANDY_VER', '')
    uboot_defconfig = configs.get('LICHEE_BRANDY_DEFCONF', '')
    efex_bin = configs.get('LICHEE_EFEX_BIN_NAME', 'efex')
    rtos_project = configs.get('LICHEE_RTOS_PROJECT_NAME', '')

    # Search list for config files
    search_list = [
        f'{board_config_dir}{linux_dev}',
        f'{board_config_dir}{kernel_ver}',
        board_config_dir,
        f'{board_config_dir}../default',
    ]

    # sys_config path
    sysconfig_path = os.path.normpath(board_config_dir + 'sys_config.fex')

    # Kernel DTS path
    kernel_dts_path = os.path.normpath(board_config_dir + f'{kernel_ver}/board.dts')
    if not os.path.exists(kernel_dts_path):
        kernel_dts_path = os.path.normpath(board_config_dir + 'board.dts')

    # U-Boot DTS path
    uboot_dts_path = os.path.normpath(board_config_dir + f'uboot-{uboot_ver}/uboot-board.dts')
    if not os.path.exists(uboot_dts_path):
        uboot_dts_path = os.path.normpath(board_config_dir + 'uboot-board.dts')
    if not os.path.exists(uboot_dts_path):
        uboot_dts_path = None

    # SPL DTS path
    spl_dts_path = os.path.normpath(board_config_dir + 'spl.dts')
    if not os.path.exists(spl_dts_path):
        spl_dts_path = None

    # U-Boot defconfig paths
    if '20' not in uboot_ver:
        uboot_config_path = f'{top_dir}/brandy/brandy-{brandy_ver}/u-boot-2018/configs/'
    else:
        if uboot_ver == '2018':
            uboot_config_path = f'{top_dir}/brandy/brandy-{brandy_ver}/u-boot-2018/configs/'
        else:
            uboot_config_path = f'{top_dir}/brandy/brandy-{brandy_ver}/u-boot-bsp/configs/'

    uboot_defconfig_path = None
    uboot_nor_defconfig_path = None
    uboot_efex_defconfig_path = None
    if os.path.exists(uboot_config_path):
        uboot_efex_defconfig = f'{chip}_{efex_bin}_defconfig'
        _path = os.path.normpath(uboot_config_path + uboot_defconfig)
        if os.path.exists(_path):
            uboot_defconfig_path = _path
        _nor_path = _path.replace('_defconfig', '_nor_defconfig')
        if os.path.exists(_nor_path):
            uboot_nor_defconfig_path = _nor_path
        _efex_path = os.path.normpath(uboot_config_path + uboot_efex_defconfig)
        if os.path.exists(_efex_path):
            uboot_efex_defconfig_path = _efex_path

    # Kernel defconfig
    kernel_defconf = configs.get('LICHEE_KERN_DEFCONF_ABSOLUTE', '')
    kernel_recovery_defconf = configs.get('LICHEE_KERN_DEFCONF_RECOVERY_ABSOLUTE', '')
    if kernel_recovery_defconf and not os.path.exists(kernel_recovery_defconf):
        kernel_recovery_defconf = None

    # Kernel cross compile
    toolchain_path = configs.get('LICHEE_TOOLCHAIN_PATH', '')
    kernel_cross_compile = _find_toolchain_cross_compile(toolchain_path)

    # RTOS info
    rtos_device, rtos_plat = _find_rtos_project(top_dir, rtos_project)
    if rtos_device is None:
        rtos_project = None

    # Quick config file
    config_file = os.path.normpath(board_config_dir + 'quick_config.json')
    if not os.path.exists(config_file):
        config_file = os.path.normpath(board_config_dir + '../default/quick_config.json')
    common_config_file = os.path.normpath(board_config_dir + '../default/quick_config.json')
    if not os.path.exists(common_config_file):
        common_config_file = None

    # Boot0 path
    boot0_path = f'{top_dir}/brandy/brandy-2.0/spl/board/{chip}'
    if not os.path.exists(boot0_path):
        boot0_path = None

    # OpenWrt paths
    lichee_ic = configs.get('LICHEE_IC', '')
    lichee_board = configs.get('LICHEE_BOARD', '')
    openwrt_dir = f'{top_dir}/openwrt/openwrt/'
    openwrt_defconfig = None
    openwrt_search_path = []
    _p1 = f'{top_dir}/target/{lichee_ic}/openwrt/{lichee_ic}-{lichee_board}'
    _p2 = f'{top_dir}/openwrt/target/{lichee_ic}/{lichee_ic}-{lichee_board}'
    if os.path.exists(f'{_p1}/defconfig'):
        openwrt_defconfig = f'{_p1}/defconfig'
        openwrt_search_path = [
            f'{_p1}/configs', _p1,
            f'{top_dir}/target/{lichee_ic}/openwrt/{lichee_ic}-common/configs',
            f'{top_dir}/target/{lichee_ic}/openwrt/{lichee_ic}-common',
        ]
    elif os.path.exists(f'{_p2}/defconfig'):
        openwrt_defconfig = f'{_p2}/defconfig'
        openwrt_search_path = [
            f'{_p2}/configs', _p2,
            f'{top_dir}/openwrt/target/{lichee_ic}/{lichee_ic}-common/configs',
            f'{top_dir}/openwrt/target/{lichee_ic}/{lichee_ic}-common',
        ]

    openwrt_board_makefile = None
    if openwrt_defconfig:
        _mk = os.path.join(os.path.dirname(openwrt_defconfig), 'Makefile')
        if os.path.exists(_mk):
            openwrt_board_makefile = _mk

    # Env cfg paths (search in search_list)
    env_cfg_path = None
    env_nor_cfg_path = None
    kernel_version = configs.get('LICHEE_KERNEL_VERSION', '')
    kernel_ver_short = kernel_version.rsplit('.', 1)[0] if kernel_version else ''
    env_filenames = [f'env-{kernel_ver_short}.cfg', 'env.cfg']
    env_nor_filenames = [f'env-{kernel_ver_short}.cfg', 'env_nor.cfg']
    for p in search_list:
        for f in env_filenames:
            _ep = os.path.join(p, f)
            if os.path.exists(_ep):
                env_cfg_path = _ep
                break
        if env_cfg_path:
            break
    for p in search_list:
        for f in env_nor_filenames:
            _ep = os.path.join(p, f)
            if os.path.exists(_ep):
                env_nor_cfg_path = _ep
                break
        if env_nor_cfg_path:
            break

    # Boot package paths
    bootpkg_path = os.path.join(board_config_dir, 'boot_package.cfg')
    if not os.path.exists(bootpkg_path):
        bootpkg_path = os.path.join(board_config_dir, '../default/boot_package.cfg')
    if not os.path.exists(bootpkg_path):
        bootpkg_path = None

    bootpkg_nor_path = os.path.join(board_config_dir, 'boot_package_nor.cfg')
    if not os.path.exists(bootpkg_nor_path):
        bootpkg_nor_path = os.path.join(board_config_dir, '../default/boot_package_nor.cfg')
    if not os.path.exists(bootpkg_nor_path):
        bootpkg_nor_path = None

    # BoardConfig paths
    boardconfig_path = None
    boardconfig_nor_path = None
    for p in search_list:
        _bc = os.path.join(p, 'BoardConfig.mk')
        if os.path.exists(_bc):
            boardconfig_path = _bc
            break
    for p in search_list:
        _bc = os.path.join(p, 'BoardConfig_nor.mk')
        if os.path.exists(_bc):
            boardconfig_nor_path = _bc
            break

    # Partition paths
    partition_path = None
    partition_nor_path = None
    for p in search_list:
        _pp = os.path.join(p, 'sys_partition.fex')
        if os.path.exists(_pp):
            partition_path = _pp
            break
    for p in search_list:
        _pp = os.path.join(p, 'sys_partition_nor.fex')
        if os.path.exists(_pp):
            partition_nor_path = _pp
            break

    # RTOS defconfig path
    rtos_defconfig_path = None
    if rtos_project and rtos_device and rtos_plat:
        _rd = f'{top_dir}/rtos/lichee/rtos/projects/{rtos_device}/{rtos_plat}/defconfig'
        if os.path.exists(_rd):
            rtos_defconfig_path = _rd

    # RTOS sys_config path
    rtos_sysconfig_path = None
    if rtos_project and rtos_device and rtos_plat:
        _rs = f'{top_dir}/rtos/board/{rtos_device}/{rtos_plat}/configs/sys_config.fex'
        if os.path.exists(_rs):
            rtos_sysconfig_path = _rs

    return {
        'configs': configs,
        'board_config_dir': board_config_dir,
        'linux_dev': linux_dev,
        'kernel_ver': kernel_ver,
        'top_dir': top_dir,
        'bsp_path': bsp_path,
        'chip': chip,
        'search_list': search_list,
        'sysconfig_path': sysconfig_path,
        'kernel_dts_path': kernel_dts_path,
        'uboot_dts_path': uboot_dts_path,
        'spl_dts_path': spl_dts_path,
        'kernel_defconf': kernel_defconf,
        'kernel_recovery_defconf': kernel_recovery_defconf,
        'kernel_src_path': configs.get('LICHEE_KERN_DIR', ''),
        'kernel_cross_compile': kernel_cross_compile,
        'uboot_version': uboot_ver,
        'uboot_defconfig_path': uboot_defconfig_path,
        'uboot_nor_defconfig_path': uboot_nor_defconfig_path,
        'uboot_efex_defconfig_path': uboot_efex_defconfig_path,
        'uboot_dts_path': uboot_dts_path,
        'config_file': config_file,
        'common_config_file': common_config_file,
        'boot0_path': boot0_path,
        'openwrt_defconfig': openwrt_defconfig,
        'openwrt_search_path': openwrt_search_path,
        'openwrt_dir': openwrt_dir,
        'openwrt_board_makefile': openwrt_board_makefile,
        'env_cfg_path': env_cfg_path,
        'env_nor_cfg_path': env_nor_cfg_path,
        'bootpkg_path': bootpkg_path,
        'bootpkg_nor_path': bootpkg_nor_path,
        'boardconfig_path': boardconfig_path,
        'boardconfig_nor_path': boardconfig_nor_path,
        'partition_path': partition_path,
        'partition_nor_path': partition_nor_path,
        'rtos_project': rtos_project,
        'rtos_device': rtos_device,
        'rtos_plat': rtos_plat,
        'rtos_defconfig_path': rtos_defconfig_path,
        'rtos_sysconfig_path': rtos_sysconfig_path,
        'lichee_flash': configs.get('LICHEE_FLASH', 'default'),
    }
