#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# CI Module for Quick Build - Machine-readable stdio Interface

import os
import sys
import json
import subprocess
from datetime import datetime

from .config_parser import (
    detect_ic,
    get_available_boards,
    load_board_config,
    load_default_config,
    load_config_file,
    load_configs_from_board_dirs,
    validate_config,
    generate_task_list,
    get_config_short_name,
    print_config_summary,
)
from .scheduler import (
    find_latest_build_session,
    load_result_json,
    run_build_tasks,
    init_result_json,
    finalize_build,
    build_task_result,
)
from .workflow import build_one_task
from .status_manager import (
    init_output_dir,
    update_root_status,
    get_root_status,
    log_progress,
    create_initial_root_status,
    create_current_task_info,
    check_task_completed,
    update_task_status,
    save_task_config,
)
from .reporter import (
    print_task_list,
    print_task_progress,
    print_task_result,
    generate_report,
    print_report_summary,
)
from .gen_report import generate_html_report


def ci_log(level, data_dict):
    """Output a structured CI progress marker to stderr.

    Format: [CI_JSON]{"type":"...","timestamp":"...","key":"value",...}

    CI systems can filter these lines with: grep '\[CI_JSON\]'
    """
    entry = dict(data_dict)
    entry['timestamp'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[CI_JSON]{json.dumps(entry, ensure_ascii=False)}"
    print(line, file=sys.stderr, flush=True)


def ci_list_projects(ic, top_dir):
    """List all available build projects (boards and their config combinations).

    Args:
        ic: IC name (e.g. 'v821')
        top_dir: SDK root directory

    Returns:
        dict with schema: {ic, linux_dev, total_boards, boards:[...]}
    """
    boards = get_available_boards(ic)
    if not boards:
        return {
            'error': f'No boards found for IC {ic}',
            'ic': ic,
            'total_boards': 0,
            'boards': [],
        }

    # Load default config for base settings
    from .config_parser import load_default_config
    default_config = load_default_config(ic)
    default_linux_dev = 'openwrt'
    if default_config and 'sdk_config' in default_config:
        default_linux_dev = default_config['sdk_config'].get('linux_dev', 'openwrt')

    result = {
        'ic': ic,
        'linux_dev': default_linux_dev,
        'total_boards': len(boards),
        'boards': [],
    }

    # Get default black_lists from default config (work_dir patterns to exclude)
    default_black_lists = []
    if default_config:
        default_black_lists = default_config.get('black_lists', [])

    for board in boards:
        board_config = load_board_config(ic, board)
        board_entry = {
            'name': board,
            'chip': ic,
            'has_quick_build_config': board_config is not None,
            'lunch_args': None,
            'parallel_jobs': None,
            'build_combinations': [],
            'total_combinations': 0,
        }

        # Determine effective config for this board.
        # Board config overrides default config (same as load_configs_from_board_dirs).
        effective_config = board_config if board_config else default_config

        if board_config:
            configured_board = board_config.get('sdk_config', {}).get('board')
            if configured_board and configured_board != board:
                print(
                    f"Warning: Skipping board '{board}': sdk_config.board is "
                    f"'{configured_board}'",
                    file=sys.stderr,
                )
                continue

        # Board config overrides black_lists: use board-level if present, else use default
        board_black_lists = []
        if board_config and 'black_lists' in board_config:
            board_black_lists = board_config.get('black_lists', [])
        elif default_config:
            board_black_lists = default_config.get('black_lists', [])

        if effective_config:
            sdk_cfg = effective_config.get('sdk_config', {})
            board_entry['lunch_args'] = sdk_cfg.get('lunch_args', None)
            build_opts = effective_config.get('build_options', {})
            board_entry['parallel_jobs'] = build_opts.get('parallel_jobs', None)

            # Parse config_lists to enumerate build combinations
            config_lists = effective_config.get('config_lists', [[]])
            from .config_parser import parse_config_lists
            combinations = parse_config_lists(config_lists)

            for combo in combinations:
                if not combo:
                    combo = ['default']

                # Check black_lists: work_dir = {board}_{chip}_{config_suffix}
                config_suffix = '_'.join(get_config_short_name(c) for c in combo)
                work_dir = f"{board}_{ic}_{config_suffix}"
                if board_black_lists and work_dir in board_black_lists:
                    continue  # Skip blacklisted config

                combo_entry = {
                    'configs': combo,
                    'work_dir_suffix': config_suffix,
                }
                board_entry['build_combinations'].append(combo_entry)
        else:
            # No config at all - just default build
            work_dir = f"{board}_{ic}_default"
            if black_lists and work_dir in black_lists:
                continue  # Skip blacklisted board

            board_entry['build_combinations'] = [
                {'configs': ['default'], 'work_dir_suffix': 'default'}
            ]

        board_entry['total_combinations'] = len(board_entry['build_combinations'])
        result['boards'].append(board_entry)

    # Remove boards that have zero combinations (all blacklisted)
    result['boards'] = [b for b in result['boards'] if b['total_combinations'] > 0]
    result['total_boards'] = len(result['boards'])

    return result


def _load_single_board_config(ic, board):
    """Load config for a single board without scanning all boards.

    Returns a config dict compatible with the full config format.
    """
    config = load_configs_from_board_dirs(ic, [board])
    config['boards'] = [board]
    return config


def ci_build(args, top_dir):
    """Run a build in CI mode.

    stdout = real-time build logs (verbose mode forced)
    stderr = [CI_JSON] structured progress markers
    result.json still written to .quick_build/{session}/

    CI always specifies --board, so load only that board's config.
    Falls back to scanning all boards if --board is missing.

    Args:
        args: Command line arguments (Argparse namespace)
        top_dir: SDK root directory

    Returns:
        Exit code (0=success, 1=failure, 2=interrupted)
    """
    # Force verbose mode in CI so build output streams to stdout
    args.verbose = True

    # Determine IC
    ic = args.ic if args.ic else detect_ic(top_dir)
    if not ic:
        print("Error: Could not detect IC. Please specify --ic", file=sys.stderr)
        return 1

    # Load config: single-board fast path (CI always specifies --board)
    if args.config and os.path.exists(args.config):
        config = load_config_file(args.config)
        print(f"Loading config: {args.config}", file=sys.stderr)
    elif args.boards:
        # CI mode: load only the requested board(s) without scanning all
        board_list = [b.strip() for b in args.boards.split(',') if b.strip()]
        if len(board_list) == 1:
            # Single board: direct load, no full scan needed
            config = _load_single_board_config(ic, board_list[0])
        else:
            # Multiple boards: merge configs
            config = load_configs_from_board_dirs(ic, board_list)
    else:
        # No --board: scan all (fallback, not typical CI usage)
        boards = get_available_boards(ic)
        if not boards:
            ci_log('error', {'type': 'error', 'message': f'No boards found for IC {ic}'})
            return 1
        print(f"Auto-loading configs from board directories for IC: {ic}", file=sys.stderr)
        print(f"Boards: {', '.join(boards)}", file=sys.stderr)
        config = load_configs_from_board_dirs(ic, boards)

    # Validate config
    config = validate_config(config, args)

    # Filter boards if specified
    if args.boards:
        config['boards'] = [b.strip() for b in args.boards.split(',') if b.strip()]

    # Generate task list
    tasks = generate_task_list(config)

    # Filter: --default mode
    if hasattr(args, 'default') and args.default:
        tasks = [t for t in tasks if t['configs'] == ['default']]

    # Filter: --configs (exact match: CI passes the full config combination)
    if hasattr(args, 'configs') and args.configs:
        requested_configs = [c.strip() for c in args.configs.split(',') if c.strip()]
        tasks = [t for t in tasks if t['configs'] == requested_configs]

    total_tasks = len(tasks)
    if total_tasks == 0:
        ci_log('error', {'type': 'error', 'message': 'No tasks match the specified filters'})
        return 1

    # Print config summary to stderr
    print_config_summary(config, total_tasks)

    # Check dry run
    if hasattr(args, 'dry_run') and args.dry_run:
        ci_log('info', {
            'type': 'dry_run',
            'total_tasks': total_tasks,
            'tasks': [
                {
                    'board': t['board'],
                    'chip': t.get('chip', ic),
                    'configs': t['configs'],
                    'work_dir': t['work_dir'],
                }
                for t in tasks
            ],
        })
        return 0

    # Run build with CI progress callback
    start_time = datetime.now()

    # Determine output directory: --output flag takes priority
    if hasattr(args, 'output') and args.output:
        output_dir = os.path.join(top_dir, args.output)
        os.makedirs(output_dir, exist_ok=True)
        date_folder = os.path.basename(output_dir.rstrip('/'))
        if not date_folder:
            date_folder = start_time.strftime('%Y%m%d_%H%M%S')
            output_dir = os.path.join(output_dir, date_folder)
            os.makedirs(output_dir, exist_ok=True)
    else:
        base_output_dir = config['build_options'].get('output_dir', '.quick_build')
        date_folder = start_time.strftime('%Y%m%d_%H%M%S')
        output_dir = os.path.join(base_output_dir, date_folder)

    config['build_options']['date_output_dir'] = output_dir
    config['build_options']['date_folder'] = date_folder

    # Initialize output directory
    init_output_dir(output_dir)
    root_status = create_initial_root_status(total_tasks, [t['work_dir'] for t in tasks])
    update_root_status(output_dir, root_status)
    result_data = init_result_json(output_dir, config, start_time)

    ci_log('build_start', {
        'type': 'build_start',
        'session': date_folder,
        'output_dir': output_dir,
        'total_tasks': total_tasks,
        'ic': ic,
        'linux_dev': config['sdk_config'].get('linux_dev', 'openwrt'),
        'boards': config.get('boards', []),
    })

    log_progress(output_dir, f"CI build started. Total tasks: {total_tasks}")

    stop_on_error = config['build_options'].get('stop_on_error', False)
    force = args.force if hasattr(args, 'force') else False
    completed = 0
    failed = 0
    skipped = 0
    interrupted = False
    current_task = None

    try:
        for i, task in enumerate(tasks, 1):
            work_dir = task['work_dir']
            current_task = task

            # Check if already completed
            if check_task_completed(output_dir, work_dir, force):
                print(f"\n[{i}/{total_tasks}] Skipping completed: {work_dir}", file=sys.stderr)
                task['final_status'] = 'skipped'
                skipped += 1
                task_result = build_task_result(task, output_dir)
                result_data['tasks'].append(task_result)
                ci_log('task_skip', {
                    'type': 'task_skip',
                    'board': task['board'],
                    'work_dir': work_dir,
                    'task_index': i,
                    'total_tasks': total_tasks,
                })
                current_task = None
                continue

            # Update root status
            current_task_info = create_current_task_info(
                task['board'], task.get('chip', ic), task['configs'], work_dir
            )
            root_status['current_task'] = current_task_info
            root_status['remaining_tasks'] = [t['work_dir'] for t in tasks[i:]]
            update_root_status(output_dir, root_status)

            # Print and log task start
            print_task_progress(task, i, total_tasks)
            ci_log('task_start', {
                'type': 'task_start',
                'board': task['board'],
                'chip': task.get('chip', ic),
                'configs': task['configs'],
                'work_dir': work_dir,
                'task_index': i,
                'total_tasks': total_tasks,
            })

            # CI progress callback for build_one_task
            def ci_progress(step_name):
                ci_log('task_progress', {
                    'type': 'task_progress',
                    'board': task['board'],
                    'work_dir': work_dir,
                    'step': step_name,
                })

            # Execute build
            success, error = build_one_task(task, config, top_dir,
                                           progress_callback=ci_progress)

            # Record result
            if success:
                task['final_status'] = 'success'
                completed += 1
            else:
                task['final_status'] = 'failed'
                task['error'] = error
                failed += 1

            # Print result
            print_task_result(work_dir, success, error)

            # Update result.json
            task_result = build_task_result(task, output_dir)
            result_data['tasks'].append(task_result)
            result_data['summary']['completed'] = completed
            result_data['summary']['failed'] = failed
            result_data['summary']['skipped'] = skipped
            result_data['summary']['total_tasks'] = completed + failed + skipped
            result_data['summary']['success_rate'] = f"{completed}/{completed + failed + skipped}"

            result_file = os.path.join(output_dir, 'result.json')
            with open(result_file, 'w') as f:
                json.dump(result_data, f, indent=2)

            ci_log('task_complete', {
                'type': 'task_complete',
                'board': task['board'],
                'configs': task['configs'],
                'work_dir': work_dir,
                'status': task['final_status'],
                'duration_seconds': task_result.get('duration_seconds', 0),
                'firmware': task_result.get('firmware'),
                'error': error if not success else None,
            })

            # Update root status
            root_status['completed_tasks'] = completed
            root_status['failed_tasks'] = failed
            root_status['skipped_tasks'] = skipped
            root_status['current_task'] = None
            update_root_status(output_dir, root_status)

            current_task = None

            # Stop on error if configured
            if not success and stop_on_error:
                print("\nStopping due to error (stop_on_error=true)", file=sys.stderr)
                break

    except KeyboardInterrupt:
        interrupted = True
        ci_log('build_interrupted', {
            'type': 'build_interrupted',
            'current_task': {
                'board': current_task['board'] if current_task else None,
                'work_dir': current_task['work_dir'] if current_task else None,
            },
        })

    # Finalize
    end_time = datetime.now()
    finalize_build(output_dir, tasks, start_time, end_time, config, result_data)
    generate_html_report(output_dir, result_data)

    exit_code = 1 if failed > 0 else 0
    if interrupted:
        exit_code = 2

    ci_log('build_end', {
        'type': 'build_end',
        'session': date_folder,
        'output_dir': output_dir,
        'summary': {
            'total': total_tasks,
            'completed': completed,
            'failed': failed,
            'skipped': skipped,
            'interrupted': 1 if interrupted else 0,
        },
        'exit_code': exit_code,
        'total_duration_seconds': int((end_time - start_time).total_seconds()),
    })

    return exit_code


def ci_status(output_dir=None):
    """Get current or specified build session progress.

    Args:
        output_dir: Optional specific session directory

    Returns:
        dict with current build progress
    """
    if not output_dir:
        output_dir = find_latest_build_session('.quick_build')

    if not output_dir:
        return {'error': 'No build session found', 'session': None}

    root_status = get_root_status(output_dir)
    if not root_status:
        return {
            'error': 'Cannot read status.json',
            'session': os.path.basename(output_dir),
        }

    result = {
        'session': os.path.basename(output_dir),
        'start_time': root_status.get('start_time'),
        'end_time': root_status.get('end_time'),
        'total_tasks': root_status.get('total_tasks', 0),
        'completed_tasks': root_status.get('completed_tasks', 0),
        'failed_tasks': root_status.get('failed_tasks', 0),
        'skipped_tasks': root_status.get('skipped_tasks', 0),
        'interrupted': root_status.get('interrupted', False),
        'total_duration_seconds': root_status.get('total_duration_seconds', 0),
        'current_task': root_status.get('current_task'),
        'remaining_tasks': root_status.get('remaining_tasks', []),
    }

    # Also include result.json summary if available
    result_data = load_result_json(output_dir)
    if result_data and 'summary' in result_data:
        result['build_summary'] = result_data['summary']

    return result


def ci_result(session_dir=None):
    """Get build result (contents of result.json).

    Args:
        session_dir: Optional specific session directory

    Returns:
        dict with build results
    """
    if not session_dir:
        session_dir = find_latest_build_session('.quick_build')

    if not session_dir:
        return {'error': 'No build session found', 'session': None}

    result_data = load_result_json(session_dir)
    if not result_data:
        return {
            'error': 'Cannot read result.json',
            'session': os.path.basename(session_dir),
        }

    return result_data


def ci_main(args, top_dir):
    """Main CI entry point - dispatch to appropriate action.

    Args:
        args: Argparse namespace
        top_dir: SDK root directory

    Returns:
        Exit code
    """
    action = args.ci_action

    if action == 'list':
        ic = args.ic if args.ic else detect_ic(top_dir)
        if not ic:
            print(json.dumps({"error": "Could not detect IC. Please specify --ic"}, indent=2))
            return 1
        result = ci_list_projects(ic, top_dir)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if 'error' in result:
            return 1
        return 0

    elif action == 'build':
        return ci_build(args, top_dir)

    elif action == 'status':
        session = getattr(args, 'session', None)
        if session and session.lower() == 'latest':
            session = None
        result = ci_status(session)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if 'error' in result:
            return 1
        return 0

    elif action == 'result':
        session = getattr(args, 'session', None)
        if session and session.lower() == 'latest':
            session = None
        result = ci_result(session)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if 'error' in result:
            return 1
        return 0

    else:
        print(f"Error: Unknown CI action: {action}", file=sys.stderr)
        print("Available actions: list, build, status, result", file=sys.stderr)
        return 1
