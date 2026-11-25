#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# Status Manager Module for Quick Build

import os
import json
from datetime import datetime


def init_output_dir(output_dir):
    """Initialize output directory structure."""
    os.makedirs(output_dir, exist_ok=True)


def check_task_completed(output_dir, work_dir, force=False):
    """Check if a task has already been completed."""
    if force:
        return False

    status_file = os.path.join(output_dir, work_dir, 'status.json')
    try:
        with open(status_file, 'r') as f:
            status = json.load(f)
        return status.get('status') == 'success'
    except (FileNotFoundError, json.JSONDecodeError):
        return False


def update_root_status(output_dir, status_data):
    """Update root status.json file."""
    status_file = os.path.join(output_dir, 'status.json')
    with open(status_file, 'w') as f:
        json.dump(status_data, f, indent=2)


def get_root_status(output_dir):
    """Read root status.json file."""
    status_file = os.path.join(output_dir, 'status.json')
    try:
        with open(status_file, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def update_task_status(output_dir, work_dir, task_status):
    """Update task-specific status.json file."""
    status_file = os.path.join(output_dir, work_dir, 'status.json')
    os.makedirs(os.path.dirname(status_file), exist_ok=True)
    with open(status_file, 'w') as f:
        json.dump(task_status, f, indent=2)


def get_task_status(output_dir, work_dir):
    """Read task-specific status.json file."""
    status_file = os.path.join(output_dir, work_dir, 'status.json')
    try:
        with open(status_file, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def save_task_config(output_dir, work_dir, board, chip, configs, config_name=None):
    """Save config.json for a task."""
    config_file = os.path.join(output_dir, work_dir, 'config.json')
    os.makedirs(os.path.dirname(config_file), exist_ok=True)
    config_data = {
        'board': board,
        'chip': chip,
        'configs': configs,
        'config_name': config_name,  # Original config-based name for reference
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }
    with open(config_file, 'w') as f:
        json.dump(config_data, f, indent=2)


def log_progress(output_dir, message):
    """Append progress message to progress.log."""
    log_file = os.path.join(output_dir, 'progress.log')
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open(log_file, 'a') as f:
        f.write(f"[{timestamp}] {message}\n")


def create_initial_root_status(total_tasks, task_work_dirs):
    """Create initial root status structure."""
    start_time = datetime.now()
    return {
        'start_time': start_time.strftime('%Y-%m-%d %H:%M:%S'),
        'current_task': None,
        'total_tasks': total_tasks,
        'completed_tasks': 0,
        'failed_tasks': 0,
        'skipped_tasks': 0,
        'remaining_tasks': task_work_dirs,
    }


def create_running_task_status(board, chip, configs):
    """Create running task status structure."""
    start_time = datetime.now()
    return {
        'board': board,
        'chip': chip,
        'configs': configs,
        'start_time': start_time.strftime('%Y-%m-%d %H:%M:%S'),
        'status': 'running',
    }


def create_completed_task_status(board, chip, configs, start_time_str, success, error=None, duration=0, firmware_path=None, artifacts_count=0):
    """Create completed (success or failed) task status structure."""
    end_time = datetime.now()
    return {
        'board': board,
        'chip': chip,
        'configs': configs,
        'start_time': start_time_str,
        'end_time': end_time.strftime('%Y-%m-%d %H:%M:%S'),
        'status': 'success' if success else 'failed',
        'duration_seconds': duration,
        'firmware_path': firmware_path if success else None,
        'artifacts_count': artifacts_count if success else 0,
        'error_message': error if not success else None,
    }


def create_current_task_info(board, chip, configs, work_dir):
    """Create current task info for root status."""
    start_time = datetime.now()
    return {
        'board': board,
        'chip': chip,
        'configs': configs,
        'work_dir': work_dir,
        'status': 'building',
        'start_time': start_time.strftime('%Y-%m-%d %H:%M:%S'),
    }