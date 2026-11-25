#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# Reporter Module for Quick Build - Report Generation

import os
import json
from datetime import datetime


def generate_report(output_dir, tasks, start_time, end_time):
    """
    Generate final report.json with build summary.

    Args:
        output_dir: Output directory path
        tasks: List of all tasks with final_status set
        start_time: Build session start datetime
        end_time: Build session end datetime

    Returns:
        Report dictionary
    """
    total_duration = int((end_time - start_time).total_seconds())

    report = {
        'session': {
            'start_time': start_time.strftime('%Y-%m-%d %H:%M:%S'),
            'end_time': end_time.strftime('%Y-%m-%d %H:%M:%S'),
            'duration_seconds': total_duration,
            'duration_minutes': int(total_duration / 60),
        },
        'summary': {
            'total_tasks': len(tasks),
            'completed_tasks': sum(1 for t in tasks if t.get('final_status') == 'success'),
            'failed_tasks': sum(1 for t in tasks if t.get('final_status') == 'failed'),
            'skipped_tasks': sum(1 for t in tasks if t.get('final_status') == 'skipped'),
        },
        'tasks': [],
    }

    for task in tasks:
        task_info = {
            'board': task['board'],
            'chip': task.get('chip', 'unknown'),
            'configs': task['configs'],
            'work_dir': task['work_dir'],
            'status': task.get('final_status', 'unknown'),
            'duration': task.get('duration', 0),
            'error': task.get('error', None),
            'artifacts_count': task.get('artifacts_count', 0),
        }
        report['tasks'].append(task_info)

    report_file = os.path.join(output_dir, 'report.json')
    with open(report_file, 'w') as f:
        json.dump(report, f, indent=2)

    return report


def print_report_summary(report, output_dir):
    """Print human-readable summary from report."""
    summary = report['summary']
    session = report['session']

    print(f"\n{'='*60}")
    print(" Build Summary")
    print(f"{'='*60}")
    print(f"  Total:     {summary['total_tasks']}")
    print(f"  Success:   \033[32m{summary['completed_tasks']}\033[0m")
    print(f"  Failed:    \033[31m{summary['failed_tasks']}\033[0m")
    print(f"  Skipped:   {summary['skipped_tasks']}")
    print(f"  Duration:  {session['duration_seconds']}s ({session['duration_minutes']}m)")
    print(f"  Report:    {output_dir}/report.json")
    print(f"{'='*60}\n")


def flatten_configs(configs):
    """Flatten nested config lists into a list of strings."""
    flat = []
    for item in configs:
        if isinstance(item, str):
            flat.append(item)
        elif isinstance(item, list):
            flat.extend([str(x) for x in item])
        else:
            flat.append(str(item))
    return flat


def print_task_list(tasks):
    """Print task list before build starts."""
    print("Task List:")
    for i, task in enumerate(tasks, 1):
        configs_str = ', '.join(flatten_configs(task['configs']))
        print(f"  {i:3d}. {task['work_dir']} ({configs_str})")


def print_task_progress(task, task_index, total_tasks):
    """Print progress for current task."""
    work_dir = task['work_dir']

    print(f"\n{'='*60}")
    print(f"[{task_index}/{total_tasks}] Building: {work_dir}")
    print(f"  Board: {task['board']}")
    print(f"  Chip:  {task.get('chip', 'unknown')}")
    configs_str = ', '.join(flatten_configs(task['configs']))
    print(f"  Configs: {configs_str}")
    print(f"{'='*60}")


def print_task_result(work_dir, success, error=None, artifacts_count=0):
    """Print result for completed task."""
    if success:
        extra = ''
        if artifacts_count > 0:
            extra = f' (artifacts: {artifacts_count})'
        print(f"\n\033[32m[{work_dir}] SUCCESS{extra}\033[0m")
    else:
        print(f"\n\033[31m[{work_dir}] FAILED: {error}\033[0m")