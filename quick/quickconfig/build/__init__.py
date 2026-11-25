#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# Quick Build Module - Batch Build Automation for Tina SDK

from .config_parser import (
    detect_ic,
    has_chip_alter_hook,
    load_config_file,
    load_configs_from_board_dirs,
    validate_config,
    generate_task_list,
    get_available_boards,
    get_config_short_name,
    get_work_dir_name,
    print_config_summary,
)

from .status_manager import (
    init_output_dir,
    check_task_completed,
    update_root_status,
    get_root_status,
    update_task_status,
    get_task_status,
    save_task_config,
    log_progress,
    create_initial_root_status,
    create_running_task_status,
    create_completed_task_status,
    create_current_task_info,
)

from .workflow import build_one_task, rebuild_one_task
from .runner import CommandRunner

from .reporter import (
    generate_report,
    print_report_summary,
    print_task_list,
    print_task_progress,
    print_task_result,
)

from .scheduler import (
    run_build_tasks,
    finalize_build,
    run_quick_build,
    run_continue_build,
    run_rebuild,
    find_latest_build_session,
    load_result_json,
    get_pending_tasks,
)

from .gen_report import (
    generate_html_report,
    load_result_data,
)

__all__ = [
    'detect_ic',
    'has_chip_alter_hook',
    'load_config_file',
    'load_configs_from_board_dirs',
    'validate_config',
    'generate_task_list',
    'get_available_boards',
    'get_config_short_name',
    'get_work_dir_name',
    'print_config_summary',
    'init_output_dir',
    'check_task_completed',
    'update_root_status',
    'get_root_status',
    'update_task_status',
    'get_task_status',
    'save_task_config',
    'log_progress',
    'create_initial_root_status',
    'create_running_task_status',
    'create_completed_task_status',
    'create_current_task_info',
    'build_one_task',
    'rebuild_one_task',
    'CommandRunner',
    'generate_report',
    'print_report_summary',
    'print_task_list',
    'print_task_progress',
    'print_task_result',
    'run_build_tasks',
    'finalize_build',
    'run_quick_build',
    'run_continue_build',
    'run_rebuild',
    'find_latest_build_session',
    'load_result_json',
    'get_pending_tasks',
    'generate_html_report',
    'load_result_data',
]