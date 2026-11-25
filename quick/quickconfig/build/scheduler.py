#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# Scheduler Module for Quick Build - Task Scheduling and Execution

import os
import sys
import json
import glob
from datetime import datetime

# Import from sibling modules
from .config_parser import detect_ic, generate_task_list, print_config_summary
from .status_manager import (
    init_output_dir,
    check_task_completed,
    update_root_status,
    get_root_status,
    get_task_status,
    create_initial_root_status,
    create_current_task_info,
    log_progress,
)
from .workflow import build_one_task, rebuild_one_task
from .reporter import (
    print_task_list,
    print_task_progress,
    print_task_result,
    generate_report,
    print_report_summary,
)
from .gen_report import generate_html_report


def find_latest_build_session(base_output_dir='.quick_build'):
    """
    Find the latest build session directory in .quick_build.

    Returns:
        Path to the latest session directory, or None if not found
    """
    if not os.path.exists(base_output_dir):
        return None

    # Find all directories matching date_time format (YYYYMMDD_HHMMSS)
    session_dirs = glob.glob(os.path.join(base_output_dir, '*'))
    session_dirs = [d for d in session_dirs if os.path.isdir(d)]

    if not session_dirs:
        return None

    # Sort by modification time (latest first)
    session_dirs.sort(key=lambda x: os.path.getmtime(x), reverse=True)

    # Check if it has result.json (valid build session)
    for session_dir in session_dirs:
        result_file = os.path.join(session_dir, 'result.json')
        if os.path.exists(result_file):
            return session_dir

    return None


def load_result_json(output_dir):
    """
    Load result.json from build session directory.

    Returns:
        result_data dict, or None if not found/invalid
    """
    result_file = os.path.join(output_dir, 'result.json')
    if not os.path.exists(result_file):
        return None

    try:
        with open(result_file, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading result.json: {e}")
        return None


def get_pending_tasks(output_dir, result_data):
    """
    Get list of pending/failed tasks from previous build session.

    Args:
        output_dir: Previous build session directory
        result_data: Loaded result.json data

    Returns:
        List of tasks that need to be rebuilt (pending or failed)
    """
    pending_tasks = []

    if not result_data or 'tasks' not in result_data:
        return pending_tasks

    for task_result in result_data['tasks']:
        # Tasks with status 'pending', 'failed', or not 'success' need rebuild
        status = task_result.get('status', 'unknown')
        if status not in ['success', 'skipped']:
            # Reconstruct task dict from result
            task = {
                'board': task_result['board'],
                'chip': task_result.get('chip', 'unknown'),
                'configs': task_result['configs'],
                'work_dir': task_result['work_dir'],
                'status': 'pending',
            }
            pending_tasks.append(task)

    return pending_tasks


def print_continue_summary(output_dir, result_data, pending_tasks):
    """Print summary of previous build and tasks to continue."""
    print(f"\n{'='*60}")
    print(f" Continue Build Summary")
    print(f"{'='*60}")
    print(f"  Previous Session: {output_dir}")

    if result_data and 'build_info' in result_data:
        print(f"  Started: {result_data['build_info'].get('start_time', 'unknown')}")
        print(f"  IC: {result_data['build_info'].get('ic', 'unknown')}")
        print(f"  Linux Dev: {result_data['build_info'].get('linux_dev', 'unknown')}")

    if result_data and 'summary' in result_data:
        summary = result_data['summary']
        print(f"\n  Previous Results:")
        print(f"    Completed: {summary.get('completed', 0)}")
        print(f"    Failed: {summary.get('failed', 0)}")
        print(f"    Skipped: {summary.get('skipped', 0)}")

    print(f"\n  Tasks to Continue: {len(pending_tasks)}")
    print(f"{'='*60}\n")


def run_continue_build(args, top_dir):
    """
    Continue build from latest session.

    Args:
        args: Command line arguments
        top_dir: SDK root directory

    Returns:
        Exit code (0 for success, 1 for failure)
    """
    base_output_dir = '.quick_build'

    # Find latest build session
    output_dir = find_latest_build_session(base_output_dir)
    if not output_dir:
        print("Error: No previous build session found in .quick_build")
        return 1

    # Load result.json
    result_data = load_result_json(output_dir)
    if not result_data:
        print(f"Error: Cannot load result.json from {output_dir}")
        return 1

    # Get pending tasks
    pending_tasks = get_pending_tasks(output_dir, result_data)
    if not pending_tasks:
        print("All tasks completed successfully. No tasks to continue.")
        return 0

    # Print continue summary
    print_continue_summary(output_dir, result_data, pending_tasks)

    # Reconstruct config from result_data
    config = {
        'sdk_config': {
            'ic': result_data['build_info'].get('ic', detect_ic() or 'v861'),
            'linux_dev': result_data['build_info'].get('linux_dev', 'openwrt'),
        },
        'build_options': {
            'output_dir': base_output_dir,
            'date_output_dir': output_dir,  # Use existing output_dir
            'date_folder': os.path.basename(output_dir),
        },
        'boards': list(set(t['board'] for t in pending_tasks)),
    }

    # Apply command line overrides
    if hasattr(args, 'jobs') and args.jobs is not None:
        config['build_options']['parallel_jobs'] = args.jobs
    else:
        config['build_options']['parallel_jobs'] = 32

    if hasattr(args, 'verbose'):
        config['build_options']['verbose'] = args.verbose
    if hasattr(args, 'debug'):
        config['build_options']['debug'] = args.debug
    if hasattr(args, 'skip_reset'):
        config['build_options']['skip_reset'] = args.skip_reset
    if hasattr(args, 'skip_distclean'):
        config['build_options']['skip_distclean'] = args.skip_distclean

    # Print task list
    print_task_list(pending_tasks)

    # Check dry run
    if hasattr(args, 'dry_run') and args.dry_run:
        print("\n[Dry run mode] Tasks listed above, no actual build.")
        return 0

    # Run pending tasks (continue in same output_dir)
    print(f"\n[Continue Mode] Building {len(pending_tasks)} pending/failed tasks...")
    print(f"Output directory: {output_dir}")

    # Use existing result_data for continuation
    start_time = datetime.now()
    completed, failed, skipped, _, updated_result_data, interrupted = run_continue_tasks(
        config, args, top_dir, pending_tasks, output_dir, result_data
    )

    # If interrupted, handle_interrupt already did cleanup and report generation
    if interrupted:
        return 2

    # Finalize
    end_time = datetime.now()
    report = finalize_build(output_dir, pending_tasks, start_time, end_time, config, updated_result_data)

    # Generate HTML report
    generate_html_report(output_dir, updated_result_data)

    # Print summary
    print_report_summary(report, output_dir)

    # Return exit code
    if failed > 0:
        return 1
    return 0


def run_continue_tasks(config, args, top_dir, tasks, output_dir, result_data):
    """
    Execute pending tasks in existing output directory.

    Args:
        config: Configuration dict
        args: Command line arguments
        top_dir: SDK root directory
        tasks: List of pending tasks
        output_dir: Existing output directory
        result_data: Existing result.json data

    Returns:
        Tuple of (completed_count, failed_count, skipped_count, output_dir, updated_result_data, interrupted)
    """
    stop_on_error = config['build_options'].get('stop_on_error', False)
    force = args.force if hasattr(args, 'force') else False

    total_tasks = len(tasks)

    # Update result_data for continuation
    # Reset counters for this session
    session_completed = 0
    session_failed = 0
    session_skipped = 0
    interrupted = False
    current_task = None

    # Keep existing task results, add new ones
    existing_tasks = result_data.get('tasks', [])

    log_progress(output_dir, f"Continue build started. Pending tasks: {total_tasks}")

    try:
        # Process each task
        for i, task in enumerate(tasks, 1):
            work_dir = task['work_dir']
            current_task = task  # Track current task for interrupt handling

            # Update current task in root status
            current_task_info = create_current_task_info(
                task['board'], task.get('chip', 'unknown'), task['configs'], work_dir
            )
            root_status = get_root_status(output_dir) or {}
            root_status['current_task'] = current_task_info
            root_status['remaining_tasks'] = [t['work_dir'] for t in tasks[i:]]
            update_root_status(output_dir, root_status)

            # Print task progress
            print_task_progress(task, i, total_tasks)

            # Execute build
            success, error = build_one_task(task, config, top_dir)

            # Record result
            if success:
                task['final_status'] = 'success'
                session_completed += 1
            else:
                task['final_status'] = 'failed'
                task['error'] = error
                session_failed += 1

            # Print result
            art_cnt = 0
            if success:
                st = get_task_status(output_dir, work_dir)
                if st:
                    art_cnt = st.get('artifacts_count', 0)
            print_task_result(work_dir, success, error, artifacts_count=art_cnt)

            # Update result.json (replace existing task result or add new)
            task_result = build_task_result(task, output_dir)

            # Find and replace existing task result if exists
            found_existing = False
            for idx, existing_task in enumerate(result_data['tasks']):
                if existing_task['work_dir'] == work_dir:
                    result_data['tasks'][idx] = task_result
                    found_existing = True
                    break

            if not found_existing:
                result_data['tasks'].append(task_result)

            # Update summary
            result_data['summary']['completed'] = sum(
                1 for t in result_data['tasks'] if t.get('status') == 'success'
            )
            result_data['summary']['failed'] = sum(
                1 for t in result_data['tasks'] if t.get('status') == 'failed'
            )
            result_data['summary']['skipped'] = sum(
                1 for t in result_data['tasks'] if t.get('status') == 'skipped'
            )
            result_data['summary']['total_tasks'] = len(result_data['tasks'])
            result_data['summary']['success_rate'] = (
                f"{result_data['summary']['completed']}/{result_data['summary']['total_tasks']}"
            )

            # Write updated result.json
            result_file = os.path.join(output_dir, 'result.json')
            with open(result_file, 'w') as f:
                json.dump(result_data, f, indent=2)

            # Stop on error if configured
            if not success and stop_on_error:
                print("\nStopping due to error (stop_on_error=true)")
                break

            # Update root status
            root_status = get_root_status(output_dir) or {}
            root_status['current_task'] = None
            update_root_status(output_dir, root_status)

            current_task = None  # Clear after task completes

    except KeyboardInterrupt:
        interrupted = True
        # Get counts from existing result_data
        completed = result_data['summary'].get('completed', 0)
        failed = result_data['summary'].get('failed', 0)
        skipped = result_data['summary'].get('skipped', 0)
        result_data = handle_interrupt(
            output_dir, result_data, tasks, completed, failed, skipped, current_task
        )

    return session_completed, session_failed, session_skipped, output_dir, result_data, interrupted


def init_result_json(output_dir, config, start_time):
    """
    Initialize result.json at build start.

    Args:
        output_dir: Output directory path
        config: Build configuration
        start_time: Build session start datetime

    Returns:
        Initial result data structure
    """
    result_data = {
        'build_info': {
            'start_time': start_time.strftime('%Y-%m-%d %H:%M:%S'),
            'end_time': None,
            'total_duration_seconds': 0,
            'ic': config['sdk_config'].get('ic', 'unknown'),
            'linux_dev': config['sdk_config'].get('linux_dev', 'unknown'),
        },
        'summary': {
            'total_tasks': 0,
            'completed': 0,
            'failed': 0,
            'skipped': 0,
            'success_rate': '0/0',
        },
        'tasks': [],
    }

    result_file = os.path.join(output_dir, 'result.json')
    with open(result_file, 'w') as f:
        json.dump(result_data, f, indent=2)

    return result_data


def build_task_result(task, output_dir):
    """
    Build result dictionary for a single task.

    Args:
        task: Task dictionary with final_status
        output_dir: Output directory path

    Returns:
        Result dictionary for this task
    """
    result = {
        'board': task['board'],
        'chip': task.get('chip', 'unknown'),
        'configs': task['configs'],
        'work_dir': task['work_dir'],
        'status': task.get('final_status', 'unknown'),
    }

    # Load task-specific status.json for more details
    task_status_file = os.path.join(output_dir, task['work_dir'], 'status.json')
    if os.path.exists(task_status_file):
        try:
            with open(task_status_file, 'r') as f:
                task_status = json.load(f)
                result['start_time'] = task_status.get('start_time')
                result['end_time'] = task_status.get('end_time')
                result['duration_seconds'] = task_status.get('duration_seconds', 0)
                if task_status.get('firmware_path'):
                    result['firmware'] = os.path.join(task['work_dir'], task_status['firmware_path'])
                if task_status.get('artifacts_count', 0) > 0:
                    result['artifacts_count'] = task_status['artifacts_count']
                if task_status.get('error_message'):
                    result['error'] = task_status['error_message']
        except:
            pass

    # Add error from task dict if not loaded from status.json
    if task.get('error') and 'error' not in result:
        result['error'] = task['error']

    return result


def update_result_json(output_dir, result_data, task, task_result):
    """
    Update result.json with a single task result (real-time update).

    Args:
        output_dir: Output directory path
        result_data: Current result data structure
        task: Task dictionary
        task_result: Result dictionary for this task

    Returns:
        Updated result data structure
    """
    # Update summary counters
    if task.get('final_status') == 'success':
        result_data['summary']['completed'] += 1
    elif task.get('final_status') == 'failed':
        result_data['summary']['failed'] += 1
    elif task.get('final_status') == 'skipped':
        result_data['summary']['skipped'] += 1

    result_data['summary']['total_tasks'] = (
        result_data['summary']['completed'] +
        result_data['summary']['failed'] +
        result_data['summary']['skipped']
    )
    result_data['summary']['success_rate'] = (
        f"{result_data['summary']['completed']}/{result_data['summary']['total_tasks']}"
    )

    # Append task result
    result_data['tasks'].append(task_result)

    # Write updated result.json
    result_file = os.path.join(output_dir, 'result.json')
    with open(result_file, 'w') as f:
        json.dump(result_data, f, indent=2)

    return result_data


def finalize_result_json(output_dir, result_data, end_time):
    """
    Finalize result.json with end time and total duration.

    Args:
        output_dir: Output directory path
        result_data: Current result data structure
        end_time: Build session end datetime

    Returns:
        Finalized result data structure
    """
    # Parse start time from result_data
    start_time_str = result_data['build_info']['start_time']
    start_time = datetime.strptime(start_time_str, '%Y-%m-%d %H:%M:%S')
    total_duration = int((end_time - start_time).total_seconds())

    result_data['build_info']['end_time'] = end_time.strftime('%Y-%m-%d %H:%M:%S')
    result_data['build_info']['total_duration_seconds'] = total_duration

    # Write finalized result.json
    result_file = os.path.join(output_dir, 'result.json')
    with open(result_file, 'w') as f:
        json.dump(result_data, f, indent=2)

    print(f"\nResult saved to: {result_file}")
    return result_data


def handle_interrupt(output_dir, result_data, tasks, completed, failed, skipped, current_task=None):
    """
    Handle KeyboardInterrupt - save state, logs, and generate report.

    Args:
        output_dir: Output directory path
        result_data: Current result.json data
        tasks: List of all tasks
        completed: Count of completed tasks
        failed: Count of failed tasks
        skipped: Count of skipped tasks
        current_task: Currently running task (if any)

    Returns:
        Updated result_data
    """
    interrupt_time = datetime.now()

    print("\n")
    print("=" * 60)
    print("  BUILD INTERRUPTED BY USER (Ctrl+C)")
    print("=" * 60)

    # Log interrupt event
    log_progress(output_dir, "Build interrupted by user (KeyboardInterrupt)")

    # Mark current task as interrupted if running
    if current_task:
        work_dir = current_task.get('work_dir')
        board = current_task.get('board')
        print(f"\n  Current task interrupted: {board} ({work_dir})")

        # Update current task status to interrupted
        interrupted_result = {
            'board': current_task['board'],
            'chip': current_task.get('chip', 'unknown'),
            'configs': current_task['configs'],
            'work_dir': work_dir,
            'status': 'interrupted',
            'error': 'Build interrupted by user',
        }

        # Add to result_data
        result_data['tasks'].append(interrupted_result)

        # Update task status.json if exists
        task_dir = os.path.join(output_dir, work_dir)
        if os.path.exists(task_dir):
            status_file = os.path.join(task_dir, 'status.json')
            interrupt_status = {
                'board': board,
                'chip': current_task.get('chip', 'unknown'),
                'configs': current_task['configs'],
                'status': 'interrupted',
                'error_message': 'Build interrupted by user',
                'interrupt_time': interrupt_time.strftime('%Y-%m-%d %H:%M:%S'),
            }
            with open(status_file, 'w') as f:
                json.dump(interrupt_status, f, indent=2)

    # Update summary with interrupted count
    interrupted_count = 1 if current_task else 0
    result_data['summary']['completed'] = completed
    result_data['summary']['failed'] = failed
    result_data['summary']['skipped'] = skipped
    result_data['summary']['interrupted'] = interrupted_count
    result_data['summary']['total_tasks'] = completed + failed + skipped + interrupted_count
    result_data['summary']['success_rate'] = f"{completed}/{result_data['summary']['total_tasks']}"

    # Update build_info end time
    start_time_str = result_data['build_info']['start_time']
    start_time = datetime.strptime(start_time_str, '%Y-%m-%d %H:%M:%S')
    total_duration = int((interrupt_time - start_time).total_seconds())
    result_data['build_info']['end_time'] = interrupt_time.strftime('%Y-%m-%d %H:%M:%S')
    result_data['build_info']['total_duration_seconds'] = total_duration
    result_data['build_info']['interrupted'] = True

    # Write result.json
    result_file = os.path.join(output_dir, 'result.json')
    with open(result_file, 'w') as f:
        json.dump(result_data, f, indent=2)
    print(f"\n  Result saved to: {result_file}")

    # Update root status
    root_status = get_root_status(output_dir) or {}
    root_status['end_time'] = interrupt_time.strftime('%Y-%m-%d %H:%M:%S')
    root_status['total_duration_seconds'] = total_duration
    root_status['interrupted'] = True
    root_status['current_task'] = None
    update_root_status(output_dir, root_status)

    # Print completed tasks summary
    print("\n" + "-" * 60)
    print("  COMPLETED TASKS SUMMARY")
    print("-" * 60)

    if completed > 0:
        print(f"\n  Successfully built ({completed}):")
        for t in result_data['tasks']:
            if t.get('status') == 'success':
                board = t.get('board')
                work_dir = t.get('work_dir')
                dur = t.get('duration_seconds', 0)
                fw = t.get('firmware', '')
                print(f"    + {board} ({work_dir}) - {dur}s")
                if fw:
                    print(f"      firmware: {fw}")
                if t.get('artifacts_count', 0) > 0:
                    print(f"      artifacts: {t['artifacts_count']} items")

    if failed > 0:
        print(f"\n  Failed ({failed}):")
        for t in result_data['tasks']:
            if t.get('status') == 'failed':
                board = t.get('board')
                work_dir = t.get('work_dir')
                err = t.get('error', 'unknown error')
                print(f"    - {board} ({work_dir})")
                print(f"      error: {err[:50]}...")

    if skipped > 0:
        print(f"\n  Skipped ({skipped}):")
        for t in result_data['tasks']:
            if t.get('status') == 'skipped':
                board = t.get('board')
                work_dir = t.get('work_dir')
                print(f"    o {board} ({work_dir})")

    if current_task:
        print(f"\n  Interrupted:")
        print(f"    ! {current_task.get('board')} ({current_task.get('work_dir')})")

    print("\n" + "-" * 60)
    print(f"  Total duration: {total_duration}s")
    print(f"  Output directory: {output_dir}")
    print("-" * 60)

    # Generate HTML report
    print("\n  Generating HTML report...")
    generate_html_report(output_dir, result_data)

    print("\n  Build interrupted. Use --resume to continue later.")

    return result_data


def run_build_tasks(config, args, top_dir, tasks, progress_callback=None):
    """
    Execute all build tasks sequentially with real-time result.json updates.

    Args:
        config: Validated configuration dict
        args: Command line arguments
        top_dir: SDK root directory
        tasks: List of tasks to execute
        progress_callback: Optional callback(step_name) for CI progress reporting

    Returns:
        Tuple of (completed_count, failed_count, skipped_count, output_dir, result_data, interrupted)
    """
    base_output_dir = config['build_options'].get('output_dir', '.quick_build')
    stop_on_error = config['build_options'].get('stop_on_error', False)
    force = args.force if hasattr(args, 'force') else False

    # Create date+time output directory for this build session
    start_time = datetime.now()
    date_folder = start_time.strftime('%Y%m%d_%H%M%S')
    output_dir = os.path.join(base_output_dir, date_folder)

    # Update config with date folder path
    config['build_options']['date_output_dir'] = output_dir
    config['build_options']['date_folder'] = date_folder

    total_tasks = len(tasks)
    task_work_dirs = [t['work_dir'] for t in tasks]

    # Initialize output directory
    init_output_dir(output_dir)

    # Initialize root status
    root_status = create_initial_root_status(total_tasks, task_work_dirs)
    update_root_status(output_dir, root_status)

    # Initialize result.json for real-time updates
    result_data = init_result_json(output_dir, config, start_time)

    log_progress(output_dir, f"Build started. Total tasks: {total_tasks}")

    # Statistics counters
    completed = 0
    failed = 0
    skipped = 0
    interrupted = False
    current_task = None

    try:
        # Process each task
        for i, task in enumerate(tasks, 1):
            work_dir = task['work_dir']
            current_task = task  # Track current task for interrupt handling

            # Check if already completed (resume mode)
            if check_task_completed(output_dir, work_dir, force):
                print(f"\n[{i}/{total_tasks}] Skipping completed: {work_dir}")
                task['final_status'] = 'skipped'
                skipped += 1
                # Real-time update result.json
                task_result = build_task_result(task, output_dir)
                result_data = update_result_json(output_dir, result_data, task, task_result)
                current_task = None
                continue

            # Update current task in root status
            task_start = datetime.now()
            current_task_info = create_current_task_info(
                task['board'], task.get('chip', 'unknown'), task['configs'], work_dir
            )
            root_status['current_task'] = current_task_info
            root_status['remaining_tasks'] = [t['work_dir'] for t in tasks[i:]]
            update_root_status(output_dir, root_status)

            # Print task progress
            print_task_progress(task, i, total_tasks)

            # Execute build
            success, error = build_one_task(task, config, top_dir,
                                           progress_callback=progress_callback)

            # Record result
            if success:
                task['final_status'] = 'success'
                completed += 1
            else:
                task['final_status'] = 'failed'
                task['error'] = error
                failed += 1

            # Print result
            art_cnt = 0
            if success:
                st = get_task_status(output_dir, work_dir)
                if st:
                    art_cnt = st.get('artifacts_count', 0)
            print_task_result(work_dir, success, error, artifacts_count=art_cnt)

            # Real-time update result.json
            task_result = build_task_result(task, output_dir)
            result_data = update_result_json(output_dir, result_data, task, task_result)

            # Stop on error if configured
            if not success and stop_on_error:
                print("\nStopping due to error (stop_on_error=true)")
                break

            # Update root status progress
            root_status['completed_tasks'] = completed
            root_status['failed_tasks'] = failed
            root_status['skipped_tasks'] = skipped
            root_status['current_task'] = None
            update_root_status(output_dir, root_status)

            current_task = None  # Clear after task completes

    except KeyboardInterrupt:
        interrupted = True
        result_data = handle_interrupt(
            output_dir, result_data, tasks, completed, failed, skipped, current_task
        )

    return completed, failed, skipped, output_dir, result_data, interrupted


def finalize_build(output_dir, tasks, start_time, end_time, config, result_data=None):
    """
    Finalize build session: update final status, finalize result.json and report.

    Args:
        output_dir: Output directory path
        tasks: List of all tasks
        start_time: Build session start datetime
        end_time: Build session end datetime
        config: Build configuration
        result_data: Existing result_data from real-time updates (optional)

    Returns:
        Report dictionary
    """
    # Update root status
    root_status = get_root_status(output_dir)
    if root_status:
        root_status['end_time'] = end_time.strftime('%Y-%m-%d %H:%M:%S')
        root_status['total_duration_seconds'] = int((end_time - start_time).total_seconds())
        update_root_status(output_dir, root_status)

    # Finalize result.json with end time
    if result_data:
        finalize_result_json(output_dir, result_data, end_time)
    else:
        # Legacy fallback: generate from scratch
        generate_result_json(output_dir, tasks, start_time, end_time, config)

    # Generate and return report
    report = generate_report(output_dir, tasks, start_time, end_time)
    return report


def generate_result_json(output_dir, tasks, start_time, end_time, config):
    """
    Generate result.json summarizing all build tasks.
    (Legacy function - kept for fallback compatibility)

    Args:
        output_dir: Output directory path
        tasks: List of all tasks with final_status
        start_time: Build session start datetime
        end_time: Build session end datetime
        config: Build configuration
    """
    total_duration = int((end_time - start_time).total_seconds())

    # Count statistics
    completed = sum(1 for t in tasks if t.get('final_status') == 'success')
    failed = sum(1 for t in tasks if t.get('final_status') == 'failed')
    skipped = sum(1 for t in tasks if t.get('final_status') == 'skipped')

    # Build task results
    task_results = [build_task_result(t, output_dir) for t in tasks]

    # Build final result structure
    result_data = {
        'build_info': {
            'start_time': start_time.strftime('%Y-%m-%d %H:%M:%S'),
            'end_time': end_time.strftime('%Y-%m-%d %H:%M:%S'),
            'total_duration_seconds': total_duration,
            'ic': config['sdk_config'].get('ic', 'unknown'),
            'linux_dev': config['sdk_config'].get('linux_dev', 'unknown'),
        },
        'summary': {
            'total_tasks': len(tasks),
            'completed': completed,
            'failed': failed,
            'skipped': skipped,
            'success_rate': f"{completed}/{len(tasks)}",
        },
        'tasks': task_results,
    }

    # Write result.json
    result_file = os.path.join(output_dir, 'result.json')
    with open(result_file, 'w') as f:
        json.dump(result_data, f, indent=2)

    print(f"\nResult saved to: {result_file}")
    return result_data


def run_quick_build(config, args, top_dir):
    """
    Main entry point for running quick build.

    Args:
        config: Loaded configuration dict
        args: Command line arguments
        top_dir: SDK root directory

    Returns:
        Exit code (0 for success, 1 for failure, 2 for interrupted)
    """
    # Check resume mode first
    if hasattr(args, 'resume') and args.resume:
        return run_continue_build(args, top_dir)

    # Validate config with args
    from .config_parser import validate_config
    config = validate_config(config, args)

    # Generate task list
    tasks = generate_task_list(config)

    # Filter: --default mode, only keep default config tasks (no quick_config)
    if hasattr(args, 'default') and args.default:
        before_count = len(tasks)
        tasks = [t for t in tasks if t['configs'] == ['default']]
        after_count = len(tasks)
        print(f"\n[--default mode] Filtered tasks: {before_count} -> {after_count} (only default config, no quick_config variants)")

    total_tasks = len(tasks)

    # Print config summary
    print_config_summary(config, total_tasks)

    # Print task list
    print_task_list(tasks)

    # Check dry run
    if hasattr(args, 'dry_run') and args.dry_run:
        print("\n[Dry run mode] Tasks listed above, no actual build.")
        return 0

    # Run tasks with real-time result.json updates
    start_time = datetime.now()
    completed, failed, skipped, output_dir, result_data, interrupted = run_build_tasks(
        config, args, top_dir, tasks
    )

    # If interrupted, handle_interrupt already did cleanup and report generation
    if interrupted:
        return 2

    # Finalize
    end_time = datetime.now()
    report = finalize_build(output_dir, tasks, start_time, end_time, config, result_data)

    # Generate HTML report
    generate_html_report(output_dir, result_data)

    # Print summary
    print_report_summary(report, output_dir)

    # Return exit code
    if failed > 0:
        return 1
    return 0


def print_rebuild_summary(output_dir, result_data, pending_tasks):
    """Print summary of previous build and tasks to rebuild."""
    print(f"\n{'='*60}")
    print(f" Rebuild Summary (Failed Tasks Only — Full Build Workflow)")
    print(f"{'='*60}")
    print(f"  Previous Session: {output_dir}")

    if result_data and 'build_info' in result_data:
        print(f"  Started: {result_data['build_info'].get('start_time', 'unknown')}")
        print(f"  IC: {result_data['build_info'].get('ic', 'unknown')}")
        print(f"  Linux Dev: {result_data['build_info'].get('linux_dev', 'unknown')}")

    if result_data and 'summary' in result_data:
        summary = result_data['summary']
        print(f"\n  Previous Results:")
        print(f"    Completed: {summary.get('completed', 0)}")
        print(f"    Failed: {summary.get('failed', 0)}")
        print(f"    Skipped: {summary.get('skipped', 0)}")

    print(f"\n  Tasks to Rebuild: {len(pending_tasks)}")
    print(f"  Build Mode: Full build (autoconfig + distclean + quick_config + build + pack)")
    print(f"{'='*60}\n")


def run_rebuild(args, top_dir):
    """
    Rebuild only the failed tasks from the latest build session.

    Runs the full build workflow (autoconfig + distclean + quick_config + build + pack + collect)
    for each failed task. After build, parses the log to report which OpenWrt packages still fail.
    Successful tasks from the previous session are skipped — only failed/interrupted ones are rebuilt.

    Args:
        args: Command line arguments
        top_dir: SDK root directory

    Returns:
        Exit code (0 for success, 1 for failure)
    """
    base_output_dir = '.quick_build'

    # Find latest build session
    output_dir = find_latest_build_session(base_output_dir)
    if not output_dir:
        print("Error: No previous build session found in .quick_build")
        return 1

    # Load result.json
    result_data = load_result_json(output_dir)
    if not result_data:
        print(f"Error: Cannot load result.json from {output_dir}")
        return 1

    # Get pending (failed/interrupted) tasks
    pending_tasks = get_pending_tasks(output_dir, result_data)
    if not pending_tasks:
        print("All tasks completed successfully. Nothing to rebuild.")
        return 0

    # Print rebuild summary
    print_rebuild_summary(output_dir, result_data, pending_tasks)

    # List-only mode
    if hasattr(args, 'list_mode') and args.list_mode:
        print("\n[--list mode] Tasks that would be rebuilt:")
        for i, task in enumerate(pending_tasks, 1):
            work_dir = task['work_dir']
            board = task['board']
            configs = task['configs']
            print(f"  {i}. {board} ({', '.join(configs)})")
            print(f"     work_dir: {work_dir}")
        print(f"\nTotal: {len(pending_tasks)} tasks would be rebuilt (dry run)")
        return 0

    # Reconstruct config from result_data
    config = {
        'sdk_config': {
            'ic': result_data['build_info'].get('ic', detect_ic() or 'v861'),
            'linux_dev': result_data['build_info'].get('linux_dev', 'openwrt'),
        },
        'build_options': {
            'output_dir': base_output_dir,
            'date_output_dir': output_dir,  # Use existing output_dir
            'date_folder': os.path.basename(output_dir),
        },
        'boards': list(set(t['board'] for t in pending_tasks)),
    }

    # Apply command line overrides
    if hasattr(args, 'jobs') and args.jobs is not None:
        config['build_options']['parallel_jobs'] = args.jobs
    else:
        config['build_options']['parallel_jobs'] = 32

    if hasattr(args, 'verbose'):
        config['build_options']['verbose'] = args.verbose
    if hasattr(args, 'debug'):
        config['build_options']['debug'] = args.debug
    if hasattr(args, 'skip_reset'):
        config['build_options']['skip_reset'] = args.skip_reset

    # Rebuild each pending task incrementally
    print(f"\n[Rebuild Mode] Rebuilding {len(pending_tasks)} failed tasks incrementally...")
    print(f"Output directory: {output_dir}")

    start_time = datetime.now()
    log_progress(output_dir, f"Rebuild started. Pending tasks: {len(pending_tasks)}")

    interrupted = False
    current_task = None
    success_count = 0
    fail_count = 0

    try:
        for i, task in enumerate(pending_tasks, 1):
            work_dir = task['work_dir']
            board = task['board']
            configs = task['configs']
            current_task = task

            # Update current task in root status
            root_status = get_root_status(output_dir) or {}
            current_task_info = create_current_task_info(
                task['board'], task.get('chip', 'unknown'), task['configs'], work_dir
            )
            root_status['current_task'] = current_task_info
            root_status['remaining_tasks'] = [t['work_dir'] for t in pending_tasks[i:]]
            root_status['rebuild_mode'] = True
            update_root_status(output_dir, root_status)

            # Print task progress
            print(f"\n[{i}/{len(pending_tasks)}] Rebuilding: {board} ({', '.join(configs)})")
            print(f"  Work dir: {work_dir}")

            # Check if already rebuilt successfully
            task_status = get_task_status(output_dir, work_dir)
            if task_status and task_status.get('status') == 'success':
                print(f"  [Skipped] Already rebuilt successfully")
                task['final_status'] = 'success'
                success_count += 1
                continue

            # Execute rebuild (full workflow: autoconfig + distclean + build + pack)
            success, error = rebuild_one_task(task, config, top_dir)

            # Record result
            if success:
                task['final_status'] = 'success'
                success_count += 1
                print(f"  [OK] Rebuild successful")
            else:
                task['final_status'] = 'failed'
                task['error'] = error
                fail_count += 1
                print(f"  [FAIL] Rebuild failed: {error}")

            # Update result.json
            task_result = build_task_result(task, output_dir)

            # Find and replace existing task result if exists
            found_existing = False
            for idx, existing_task in enumerate(result_data['tasks']):
                if existing_task['work_dir'] == work_dir:
                    result_data['tasks'][idx] = task_result
                    found_existing = True
                    break

            if not found_existing:
                result_data['tasks'].append(task_result)

            # Update summary
            result_data['summary']['completed'] = sum(
                1 for t in result_data['tasks'] if t.get('status') == 'success'
            )
            result_data['summary']['failed'] = sum(
                1 for t in result_data['tasks'] if t.get('status') == 'failed'
            )
            result_data['summary']['skipped'] = sum(
                1 for t in result_data['tasks'] if t.get('status') == 'skipped'
            )
            result_data['summary']['total_tasks'] = len(result_data['tasks'])
            result_data['summary']['success_rate'] = (
                f"{result_data['summary']['completed']}/{result_data['summary']['total_tasks']}"
            )

            # Write updated result.json
            result_file = os.path.join(output_dir, 'result.json')
            with open(result_file, 'w') as f:
                json.dump(result_data, f, indent=2)

            # Update root status
            root_status = get_root_status(output_dir) or {}
            root_status['current_task'] = None
            root_status['completed_tasks'] = success_count
            root_status['failed_tasks'] = fail_count
            update_root_status(output_dir, root_status)

            current_task = None

    except KeyboardInterrupt:
        interrupted = True
        print("\n")
        print("=" * 60)
        print("  REBUILD INTERRUPTED BY USER (Ctrl+C)")
        print("=" * 60)
        log_progress(output_dir, "Rebuild interrupted by user (KeyboardInterrupt)")

    # Finalize
    end_time = datetime.now()
    log_progress(output_dir, f"Rebuild completed. Success: {success_count}, Failed: {fail_count}")

    # Print summary
    print(f"\n{'='*60}")
    print(f" Rebuild Complete")
    print(f"{'='*60}")
    print(f"  Total tasks:   {len(pending_tasks)}")
    print(f"  Succeeded:     {success_count}")
    print(f"  Failed:        {fail_count}")
    total_duration = int((end_time - start_time).total_seconds())
    print(f"  Duration:      {total_duration}s")
    print(f"  Output dir:    {output_dir}")
    print(f"{'='*60}\n")

    if interrupted:
        return 2
    if fail_count > 0:
        return 1
    return 0