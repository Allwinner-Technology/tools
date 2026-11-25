#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# Configuration Parser Module for Quick Build

import os
import sys

# Add pylib path for json5 (tools/quick/pylib/json5-0.9.25)
_quick_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_pylib_path = os.path.join(_quick_dir, 'pylib', 'json5-0.9.25')
sys.path.insert(0, _pylib_path)
import json5

def detect_ic(top_dir=None):
    """Auto-detect IC (chip) name from device/config/chips/ directory.

    Scans device/config/chips/ for subdirectories containing BoardConfig.mk
    files. If exactly one chip is found, returns its name. If multiple chips
    are found, prints an error and returns None.

    Args:
        top_dir: SDK root directory. If None, uses current working directory.

    Returns:
        IC name string, or None if detection fails.
    """
    if top_dir is None:
        top_dir = os.getcwd()

    chips_dir = os.path.join(top_dir, 'device', 'config', 'chips')
    if not os.path.exists(chips_dir):
        print(f"Warning: Chip config directory not found: {chips_dir}")
        return None

    chips = []
    for item in os.listdir(chips_dir):
        item_path = os.path.join(chips_dir, item)
        if os.path.isdir(item_path) and not item.startswith('.'):
            # Check if it has a configs subdirectory (valid chip directory)
            configs_path = os.path.join(item_path, 'configs')
            if os.path.exists(configs_path):
                chips.append(item)

    if len(chips) == 1:
        return chips[0]
    elif len(chips) == 0:
        print("Warning: No chip directories found in device/config/chips/")
        return None
    else:
        print(f"Warning: Multiple chips found ({', '.join(chips)}), "
              f"please specify with --ic")
        return None


def has_chip_alter_hook(ic, top_dir=None):
    """Check if the SDK has a V-series chip alter lunch hook.

    A chip alter hook (e.g. v821_select_lunch_hook.sh) adds interactive
    prompts during lunch for selecting sub-chip model and baud rate.
    When present, quick_build.json must provide lunch_args to answer
    these prompts automatically.

    This is a simple existence check — no parsing of the hook script.

    Args:
        ic: IC name (e.g. 'v821')
        top_dir: SDK root directory. If None, uses current working directory.

    Returns:
        bool: True if chip alter hook exists
    """
    if top_dir is None:
        top_dir = os.getcwd()
    hook_path = os.path.join(
        top_dir, 'openwrt', 'target', ic,
        f'{ic}-common', f'{ic}_select_lunch_hook.sh'
    )
    return os.path.exists(hook_path)


def get_config_short_name(config_name):
    """
    Get short name for config, used in directory naming.
    Handles both string and list inputs (flattens nested lists).
    """
    if isinstance(config_name, str):
        return config_name
    elif isinstance(config_name, list):
        # Flatten nested list and join with underscores
        flat_parts = []
        for item in config_name:
            if isinstance(item, str):
                flat_parts.append(item)
            elif isinstance(item, list):
                flat_parts.extend([str(x) for x in item])
            else:
                flat_parts.append(str(item))
        return '_'.join(flat_parts)
    else:
        return str(config_name)


def get_work_dir_name(board, chip, configs, max_length=128):
    """Generate work directory name from board, chip and configs.

    Args:
        board: Board name
        chip: Chip name
        configs: List of config names (may contain nested lists)
        max_length: Maximum length for directory name (default 128)

    Returns:
        Work directory name, truncated if exceeds max_length
    """
    config_parts = [get_config_short_name(c) for c in configs]
    full_name = f"{board}_{chip}_{('_').join(config_parts)}"

    # Truncate if exceeds max length
    if len(full_name) > max_length:
        # Preserve board and chip prefix, truncate config part
        prefix = f"{board}_{chip}_"
        config_str = '_'.join(config_parts)

        # Calculate available space for config part
        available = max_length - len(prefix)
        if available < 10:
            available = 10  # Minimum 10 chars for config part

        # Truncate config part from middle, preserving start and end
        if len(config_str) > available:
            half = available // 2
            truncated_config = config_str[:half] + '_' + config_str[-(half-1):]
            full_name = prefix + truncated_config

        # Final truncate if still too long
        if len(full_name) > max_length:
            full_name = full_name[:max_length]

    return full_name


def load_board_config(ic, board):
    """Load quick_build.json from board directory."""
    config_path = f"device/config/chips/{ic}/configs/{board}/quick_build.json"
    if not os.path.exists(config_path):
        return None
    try:
        with open(config_path, 'r') as f:
            return json5.load(f)
    except Exception as e:
        print(f"Error parsing {config_path}: {e}")
        return None


def load_configs_from_board_dirs(ic, boards):
    """Load configs from each board's directory and merge.

    Override logic: board config overrides default config.
    - default/quick_build.json provides base configuration
    - board/quick_build.json overrides matching keys from default

    For multi-board builds, each board can have its own config.
    """
    merged_config = {
        'boards_config': {},
        'build_options': {},
        'sdk_config': {'ic': ic},
        'black_lists': [],
    }

    # Load default config first as base
    default_config = load_default_config(ic)
    if default_config:
        # Get default black_lists
        if 'black_lists' in default_config:
            merged_config['black_lists'] = default_config.get('black_lists', [])
        # Get default build_options
        if 'build_options' in default_config:
            merged_config['build_options'] = default_config.get('build_options', {})
        # Get default sdk_config
        if 'sdk_config' in default_config:
            merged_config['sdk_config'].update(default_config['sdk_config'])

    default_sdk_config = default_config.get('sdk_config', {}) if default_config else {}

    for board in boards:
        board_config = load_board_config(ic, board)
        if board_config:
            board_sdk_config = board_config.get('sdk_config', {})
            # Merge board-specific config
            merged_config['boards_config'][board] = {
                'config_lists': board_config.get('config_lists', [[]]),
                'chips': board_config.get('chips', [ic]),
                'lunch_args': board_sdk_config.get('lunch_args', None),
                'include_quick_config': board_sdk_config.get(
                    'include_quick_config',
                    default_sdk_config.get('include_quick_config', []),
                ),
                'board': board_sdk_config.get('board', None),
            }

            # Keep the entry so task generation still skips this board, but do
            # not let an invalid copied config affect other boards.
            configured_board = board_sdk_config.get('board')
            if configured_board and configured_board != board:
                print(
                    f"Warning: Skipping board '{board}': sdk_config.board is "
                    f"'{configured_board}'"
                )
                merged_config['boards_config'][board]['board_warning_reported'] = True
                continue

            # Board config overrides default config (not just fill missing)
            # build_options: board overrides matching keys in default
            if 'build_options' in board_config:
                merged_config['build_options'].update(board_config.get('build_options', {}))

            # sdk_config: board overrides matching keys in default
            if 'sdk_config' in board_config:
                # board identifies this specific quick_build.json and is kept
                # in boards_config; it is not a meaningful global setting.
                global_sdk_config = dict(board_sdk_config)
                global_sdk_config.pop('board', None)
                merged_config['sdk_config'].update(global_sdk_config)
                merged_config['sdk_config']['ic'] = ic  # Ensure ic is set

            # black_lists: board extends default (not replace)
            if 'black_lists' in board_config:
                extra_bl = board_config.get('black_lists', [])
                if extra_bl:
                    merged_config['black_lists'].extend(extra_bl)
        else:
            # No board config file, use default config_lists
            merged_config['boards_config'][board] = {
                'config_lists': default_config.get('config_lists', [[]]) if default_config else [[]],
                'chips': default_config.get('chips', [ic]) if default_config else [ic],
                'lunch_args': default_config.get('sdk_config', {}).get('lunch_args', None) if default_config else None,
                'include_quick_config': default_sdk_config.get('include_quick_config', []),
                'board': None,
            }

    return merged_config


def load_config_file(config_path):
    """Load and parse quick_build.json configuration file."""
    if not os.path.exists(config_path):
        print(f"Error: Config file not found: {config_path}")
        sys.exit(1)

    try:
        with open(config_path, 'r') as f:
            config = json5.load(f)
        return config
    except Exception as e:
        print(f"Error parsing config file: {e}")
        sys.exit(1)


def validate_config(config, args):
    """Validate configuration and override with command line args if specified."""
    # Get boards from boards_config keys if 'boards' not defined
    if 'boards' not in config:
        boards_config = config.get('boards_config', {})
        config['boards'] = list(boards_config.keys())

    # Override boards if specified via command line
    if args and hasattr(args, 'boards') and args.boards:
        config['boards'] = args.boards.split(',')

    # Override build options
    if 'build_options' not in config:
        config['build_options'] = {}

    # Only override if explicitly specified via command line (not None)
    if args and hasattr(args, 'jobs') and args.jobs is not None:
        config['build_options']['parallel_jobs'] = args.jobs
    elif 'parallel_jobs' not in config['build_options']:
        config['build_options']['parallel_jobs'] = 32  # fallback default

    if args and hasattr(args, 'verbose'):
        config['build_options']['verbose'] = args.verbose
    if args and hasattr(args, 'debug'):
        config['build_options']['debug'] = args.debug
    if args and hasattr(args, 'skip_reset'):
        config['build_options']['skip_reset'] = args.skip_reset
    if args and hasattr(args, 'skip_distclean'):
        config['build_options']['skip_distclean'] = args.skip_distclean

    # Default: no artifact collection (user configures via quick_build.json)
    if 'collect_artifacts' not in config['build_options']:
        config['build_options']['collect_artifacts'] = []

    # Override SDK config (only if explicitly specified via command line)
    if 'sdk_config' not in config:
        config['sdk_config'] = {}

    if args:
        # Only override if args explicitly specifies a value (not None)
        if hasattr(args, 'ic') and args.ic is not None:
            config['sdk_config']['ic'] = args.ic
        elif 'ic' not in config['sdk_config']:
            config['sdk_config']['ic'] = detect_ic() or 'v861'  # fallback default

        if hasattr(args, 'linux_dev') and args.linux_dev is not None:
            config['sdk_config']['linux_dev'] = args.linux_dev
        elif 'linux_dev' not in config['sdk_config']:
            config['sdk_config']['linux_dev'] = 'openwrt'  # fallback default

    return config


def generate_task_list(config):
    """
    Generate list of all build tasks from config.

    Supports three config formats (priority order):

    1. config_lists (推荐): 直接列出所有配置组合
       [
           [],                                     # 默认配置（不执行 quick_config）
           ["system_set_to_rv32i_musl", "mpp_compile_dynamic_lib"],
           ["system_set_to_rv32i_musl", "mpp_compile_static_lib"],
       ]

       或矩阵排列组合格式（笛卡尔积）:
       [
           ["arch1", "arch2", "arch3"],   # 第一维 - 选择一个
           ["lib1", "lib2"],              # 第二维 - 选择一个
           "fixed_config"                 # 固定配置 - 总是包含
       ]
       生成: arch1+lib1+fixed, arch1+lib2+fixed, arch2+lib1+fixed, ...

    2. config_matrix (dict格式): 架构→库列表映射
       {
           "default": [],
           "system_set_to_rv32i_musl": ["mpp_compile_dynamic_lib", "mpp_compile_static_lib"],
       }

    3. config_matrix (2D array格式): 笛卡尔积
       [
           ["arch1", "arch2"],
           ["lib1", "lib2"]
       ]

    black_lists: 排除特定 work_dir 或 board 的编译任务
       支持两种匹配模式:
         1. 完整 work_dir 匹配: "bga_perf1_v861_default"
         2. 板级名称匹配: "bga_perf1" 会屏蔽该板的所有配置组合

    work_dir 命名: 添加序号前缀便于排序
       "1_bga_perf1_v861_default", "2_perf2_v861_musl"
    """
    tasks = []
    boards = config.get('boards', [])
    boards_config = config.get('boards_config', {})
    sdk_config = config.get('sdk_config', {})

    # Get global black_lists from config
    black_lists = config.get('black_lists', [])
    # Also check sdk_config or build_options for black_lists
    if not black_lists and 'sdk_config' in config:
        black_lists = config['sdk_config'].get('black_lists', [])

    for board in boards:
        # Skip empty board names
        if not board or not board.strip():
            continue

        # Get config source for this board
        if board in boards_config:
            board_specific = boards_config[board]
            configured_board = board_specific.get('board')
            raw_config_lists = board_specific.get('config_lists', [])
            chips = board_specific.get('chips', [])
        elif 'config_lists' in config:
            configured_board = sdk_config.get('board')
            raw_config_lists = config.get('config_lists', [])
            chips = sdk_config.get('chips', [sdk_config.get('ic', 'unknown')])
        elif 'config_matrix' in config:
            configured_board = sdk_config.get('board')
            config_matrix = config.get('config_matrix', [])
            raw_config_lists = []

            # Detect config_matrix format
            if isinstance(config_matrix, dict):
                for arch_config, lib_configs in config_matrix.items():
                    if not lib_configs:
                        raw_config_lists.append([arch_config])
                    else:
                        for lib_config in lib_configs:
                            raw_config_lists.append([arch_config, lib_config])
            elif len(config_matrix) >= 2 and isinstance(config_matrix[0], list) and isinstance(config_matrix[1], list):
                dim1 = config_matrix[0]
                dim2 = config_matrix[1]
                raw_config_lists = [[d1, d2] for d1 in dim1 for d2 in dim2]
            else:
                raw_config_lists = config_matrix
            chips = sdk_config.get('chips', [sdk_config.get('ic', 'unknown')])
        else:
            configured_board = sdk_config.get('board')
            raw_config_lists = []
            chips = []

        # A copied quick_build.json keeps the source board name. Do not build
        # its config matrix until sdk_config.board is updated for the new board.
        if configured_board and configured_board != board:
            warning_reported = (
                board_specific.get('board_warning_reported', False)
                if board in boards_config else False
            )
            if not warning_reported:
                print(
                    f"Warning: Skipping board '{board}': sdk_config.board is "
                    f"'{configured_board}'"
                )
            continue

        # Fallback: if no chips defined, use SDK default IC
        if not chips:
            chips = [sdk_config.get('ic', 'unknown')]

        # Parse config_lists: detect matrix format and generate combinations
        combinations = parse_config_lists(raw_config_lists)

        # Generate tasks for each chip variant
        for chip in chips:
            for configs in combinations:
                # Handle empty configs (default build)
                if not configs:
                    configs = ['default']
                work_dir = get_work_dir_name(board, chip, configs)

                # Check if work_dir is in black_lists
                # Supports two match modes:
                #   1. Full work_dir match: e.g. "bga_perf1_fastnand_v861_default"
                #   2. Board-only match: e.g. "bga_perf1" blocks ALL configs for that board
                if black_lists and (work_dir in black_lists or board in black_lists):
                    continue  # Skip this task

                task = {
                    'board': board,
                    'chip': chip,
                    'configs': configs,
                    'work_dir': work_dir,  # Will add index prefix later
                    'status': 'pending',
                }
                tasks.append(task)

    # Add index prefix to work_dir for sorting (1_xxx, 2_xxx, ...)
    for i, task in enumerate(tasks, 1):
        original_work_dir = task['work_dir']
        task['work_dir'] = f"{i}_{original_work_dir}"

    return tasks


def parse_config_lists(raw_config_lists):
    """
    Parse config_lists and generate all combinations.

    Supports three formats:

    1. Explicit list: each element is a complete config combination
       [
           [],                                     # Empty - default build
           ["config1", "config2"],                 # Explicit combination
           ["config3"],                            # Single config
       ]

    2. Matrix format: generate Cartesian product
       [
           ["arch1", "arch2", "arch3"],   # Dimension 1 - pick one
           ["lib1", "lib2"],              # Dimension 2 - pick one
           "fixed_config"                 # Fixed config - always included
       ]
       Generates: arch1+lib1+fixed, arch1+lib2+fixed, ...

    3. Mixed format: explicit configs + wrapped matrices
       [
           [],                                     # Explicit: default build
           ["config1"],                            # Explicit: single config
           [                                       # Wrapped matrix: expand to 4 tasks
               ["arch1", "arch2"],
               ["lib1", "lib2"]
           ],
           ["config2"],                            # Explicit: another single config
       ]
       Generates 7 tasks: [], [config1], [arch1+lib1], [arch1+lib2], [arch2+lib1], [arch2+lib2], [config2]

    Detection logic:
    - First check if entire list is a wrapped matrix (single element containing matrix)
    - Then check if it's pure matrix format (2+ string-list dimensions)
    - Otherwise, process each element: unwrap wrapped matrices, keep explicit configs

    Returns:
        List of config combinations (each is a list of config names)
    """
    if not raw_config_lists:
        return [[]]  # Default: empty config list

    # Case 1: Entire list is a wrapped matrix: [[[dim1], [dim2], ...]]
    # This happens when user writes: config_lists: [[["a","b"], ["1","2"]]]
    if len(raw_config_lists) == 1 and isinstance(raw_config_lists[0], list):
        inner = raw_config_lists[0]
        if _is_valid_matrix(inner):
            # Unwrap and process as pure matrix
            return _generate_cartesian_product(inner)

    # Case 2: Pure matrix format: [[dim1], [dim2], "fixed"]
    # All elements are string-lists or strings, with 2+ dimensions
    if _is_valid_matrix(raw_config_lists):
        dimension_count = sum(1 for item in raw_config_lists
                             if isinstance(item, list) and len(item) > 0
                             and all(isinstance(x, str) for x in item))
        if dimension_count >= 2:
            return _generate_cartesian_product(raw_config_lists)

    # Case 3: Mixed format or explicit list
    # Process each element: unwrap wrapped matrices, keep explicit configs
    all_combinations = []
    for item in raw_config_lists:
        if isinstance(item, list):
            if len(item) == 0:
                # Empty list = default build
                all_combinations.append([])
            elif _is_valid_matrix(item) and len(item) >= 2:
                # Wrapped matrix element: expand it
                expanded = _generate_cartesian_product(item)
                all_combinations.extend(expanded)
            elif all(isinstance(x, str) for x in item):
                # Simple string list = explicit config combination
                all_combinations.append(item)
            else:
                # Unknown format, keep as-is
                all_combinations.append(item)
        elif isinstance(item, str):
            # String alone = single config
            all_combinations.append([item])
        else:
            # Other types, try to keep
            all_combinations.append([str(item)])

    return all_combinations


def _is_valid_matrix(items):
    """Check if items is a valid matrix (list of string-lists and/or strings).

    A valid matrix must contain at least one non-empty list dimension.
    Empty lists [] and pure string lists like ["a","b"] are NOT matrices.
    Only items that contain nested lists like [["a","b"], ["1","2"]]
    qualify as matrices (Cartesian product dimensions)."""
    if not isinstance(items, list) or len(items) < 2:
        return False

    has_dimension = False
    for item in items:
        if isinstance(item, list):
            if len(item) == 0:
                return False  # Empty list is not a valid dimension
            if not all(isinstance(x, str) for x in item):
                return False
            has_dimension = True
        elif isinstance(item, str):
            pass  # Fixed config, OK
        else:
            return False

    return has_dimension


def _generate_cartesian_product(items):
    """Generate Cartesian product from matrix dimensions."""
    dimension_lists = []
    fixed_configs = []

    for item in items:
        if isinstance(item, list) and len(item) > 0:
            if all(isinstance(x, str) for x in item):
                dimension_lists.append(item)
        elif isinstance(item, str):
            fixed_configs.append(item)

    if len(dimension_lists) < 2:
        # Not enough dimensions, return as explicit list
        return [item if isinstance(item, list) else [item] for item in items]

    # Generate Cartesian product
    combinations = [[]]
    for dim in dimension_lists:
        new_combinations = []
        for combo in combinations:
            for choice in dim:
                new_combinations.append(combo + [choice])
        combinations = new_combinations

    # Append fixed configs to each combination
    if fixed_configs:
        combinations = [combo + fixed_configs for combo in combinations]

    return combinations


def load_default_config(ic):
    """Load default quick_build.json to get global settings like black_lists."""
    config_path = f"device/config/chips/{ic}/configs/default/quick_build.json"
    if not os.path.exists(config_path):
        return None
    try:
        with open(config_path, 'r') as f:
            return json5.load(f)
    except Exception as e:
        print(f"Error parsing default config {config_path}: {e}")
        return None


def get_available_boards(ic):
    """Get list of available board configurations.

    Note: black_lists filtering is done in generate_task_list at task level,
    not at board level, since black_lists contains work_dir patterns.
    """
    config_dir = f"device/config/chips/{ic}/configs"
    if not os.path.exists(config_dir):
        print(f"Error: Config directory not found: {config_dir}")
        return []

    boards = []
    for item in os.listdir(config_dir):
        # Skip 'default' — it's a config template, not a real board
        if item == 'default':
            continue
        item_path = os.path.join(config_dir, item)
        if not os.path.isdir(item_path):
            continue
        # Include if it has BoardConfig.mk OR quick_build.json
        if (os.path.exists(os.path.join(item_path, 'BoardConfig.mk'))
                or os.path.exists(os.path.join(item_path, 'quick_build.json'))):
            boards.append(item)

    return sorted(boards)


def print_config_summary(config, total_tasks):
    """Print configuration summary."""
    boards_config = config.get('boards_config', {})

    # Calculate config combinations from boards_config
    if boards_config:
        total_combos = 0
        for board, board_cfg in boards_config.items():
            combos = len(board_cfg.get('config_lists', []))
            total_combos += combos
        combo_str = f"{len(boards_config)} boards × varying configs = {total_combos} total"
    elif 'config_lists' in config:
        config_lists = config.get('config_lists', [])
        combo_str = f"{len(config_lists)} config combinations"
    elif 'config_matrix' in config:
        config_matrix = config.get('config_matrix', [])

        # Calculate actual combinations based on format
        if isinstance(config_matrix, dict):
            # Dict format: count total combinations
            total_combos = 0
            for arch_config, lib_configs in config_matrix.items():
                if not lib_configs:
                    total_combos += 1  # Default or single arch config
                else:
                    total_combos += len(lib_configs)
            combo_str = f"{total_combos} combinations (dict format)"
        elif len(config_matrix) >= 2 and isinstance(config_matrix[0], list) and isinstance(config_matrix[1], list):
            # 2D matrix format
            dim1_count = len(config_matrix[0])
            dim2_count = len(config_matrix[1])
            combo_str = f"{dim1_count} × {dim2_count} = {dim1_count * dim2_count} combinations"
        else:
            combo_str = f"{len(config_matrix)} combinations"
    else:
        combo_str = "no config defined"

    print(f"\n{'='*60}")
    print(f" Build Configuration Summary")
    print(f"{'='*60}")
    print(f"  IC:           {config['sdk_config'].get('ic', 'unknown')}")
    print(f"  Linux Dev:    {config['sdk_config'].get('linux_dev', 'unknown')}")
    print(f"  Boards:       {', '.join(config.get('boards', []))}")
    print(f"  Config Lists: {combo_str}")
    print(f"  Total Tasks:  {total_tasks}")
    print(f"  Output Dir:   {config['build_options'].get('output_dir', '.quick_build')}")
    print(f"  Parallel Jobs: {config['build_options'].get('parallel_jobs', 32)}")
    collect_art = config['build_options'].get('collect_artifacts', [])
    if collect_art:
        print(f"  Collect Artifacts: {len(collect_art)} pattern(s)")
    print(f"{'='*60}\n")
