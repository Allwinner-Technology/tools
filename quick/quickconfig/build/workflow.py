#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# Workflow Module - Build Task Execution Workflow

import os
import re
import glob
import shlex
import shutil
from datetime import datetime

from .config_parser import detect_ic
from .status_manager import (
    update_task_status,
    save_task_config,
    log_progress,
    create_running_task_status,
    create_completed_task_status,
)
from .runner import CommandRunner
from .reset import reset_code_changes

import utils


def get_quick_config_includes(config, board):
    """Get the default/quick_config files included for a board."""
    board_config = config.get('boards_config', {}).get(board, {})
    include_files = board_config.get('include_quick_config')
    if include_files is None:
        include_files = config.get('sdk_config', {}).get(
            'include_quick_config', []
        )
    if isinstance(include_files, str):
        include_files = [include_files]
    if not include_files:
        return []
    return [
        item.strip() for item in include_files
        if isinstance(item, str) and item.strip()
    ]


def build_quick_config_command(script, buildconfig, config_name,
                               include_files=None):
    """Build a shell-safe quick_config command with optional includes."""
    args = [script, buildconfig, '-f']
    for include_file in include_files or []:
        args.extend(['-i', include_file])
    args.extend(['-c', config_name])
    return ' '.join(shlex.quote(str(arg)) for arg in args)


def get_board_flash_type(top_dir):
    """
    Check if .buildconfig has LICHEE_FLASH=nor (refreshed after lunch).

    Args:
        top_dir: SDK root directory

    Returns:
        'nor' if LICHEE_FLASH is nor, None otherwise (will fall back to 'default')
    """
    buildconfig_path = os.path.join(top_dir, '.buildconfig')
    if not os.path.exists(buildconfig_path):
        return None

    with open(buildconfig_path, 'r') as f:
        for line in f:
            match = re.match(r'^export\s+LICHEE_FLASH\s*=\s*(.+)', line)
            if match:
                flash = match.group(1).strip()
                if flash == 'nor':
                    return 'nor'
                return None

    return None


def collect_artifacts(top_dir, work_path, config):
    """
    Collect build artifacts based on user-specified glob patterns.

    Reads config['build_options']['collect_artifacts'] (a list of glob patterns
    relative to SDK root) and copies matching files/directories into
    work_path/artifacts/, preserving relative directory structure.

    Each pattern can match files or directories. Directories are copied recursively.

    Args:
        top_dir: SDK root directory
        work_path: Task work directory to copy artifacts into
        config: Build configuration dict

    Returns:
        (collected_count: int, details: list of str)
    """
    patterns = config['build_options'].get('collect_artifacts', [])
    if not patterns:
        return 0, []

    dest_dir = os.path.join(work_path, 'artifacts')
    os.makedirs(dest_dir, exist_ok=True)

    collected = []

    for pattern in patterns:
        full_pattern = os.path.join(top_dir, pattern)
        matches = glob.glob(full_pattern, recursive=True)

        for src in matches:
            if not os.path.exists(src):
                continue

            rel_path = os.path.relpath(src, top_dir)
            dst = os.path.join(dest_dir, rel_path)

            if os.path.isdir(src):
                if os.path.exists(dst):
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)
            else:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)

            collected.append(rel_path)

    return len(collected), collected


def build_one_task(task, config, top_dir, progress_callback=None):
    """
    Execute build workflow for a single task.

    Workflow:
    1. autoconfig (load board config first)
    2. distclean
    3. quick_config(s) (skip if default config)
    4. build
    5. pack
    6. collect firmware
    7. reset code changes

    Special handling for 'default' config:
    - If configs contains only 'default', skip quick_config step
    - Build with board's default configuration without modifications

    Args:
        task: Task dictionary (board, chip, configs, work_dir)
        config: Build configuration dict
        top_dir: SDK root directory
        progress_callback: Optional callback(step_name) for progress reporting (CI mode)

    Returns:
        (success: bool, error_message: str or None)
    """
    board = task['board']
    chip = task.get('chip', config['sdk_config'].get('ic', detect_ic() or 'v861'))
    configs = task['configs']
    work_dir = task['work_dir']

    is_default_build = (len(configs) == 1 and configs[0] == 'default')

    output_dir = config['build_options'].get('output_dir', '.quick_build')
    parallel_jobs = config['build_options'].get('parallel_jobs', 32)
    verbose = config['build_options'].get('verbose', False)
    debug = config['build_options'].get('debug', False)
    auto_resize_on_pack_failure = config['build_options'].get('auto_resize_on_pack_failure', False)
    skip_reset = config['build_options'].get('skip_reset', False)
    skip_distclean = config['build_options'].get('skip_distclean', False)
    linux_dev = config['sdk_config'].get('linux_dev', 'openwrt')
    ic = config['sdk_config'].get('ic', detect_ic() or 'v861')

    # Get date folder from scheduler
    date_output_dir = config['build_options'].get('date_output_dir')
    date_folder = config['build_options'].get('date_folder')

    if date_output_dir and date_folder:
        output_dir_with_date = date_output_dir
    else:
        task_start_time = datetime.now()
        date_folder = task_start_time.strftime('%Y%m%d_%H%M%S')
        output_dir_with_date = os.path.join(output_dir, date_folder)
        os.makedirs(output_dir_with_date, exist_ok=True)

    lunch_target = f"{ic}-{board}-tina"
    # Get lunch_args from board-specific config first, then fallback to global sdk_config
    board_lunch_args = config.get('boards_config', {}).get(board, {}).get('lunch_args', None)
    lunch_args = board_lunch_args if board_lunch_args is not None else config['sdk_config'].get('lunch_args', [])

    config_folder = work_dir
    os.makedirs(output_dir_with_date, exist_ok=True)

    work_path = os.path.join(output_dir_with_date, config_folder)
    os.makedirs(work_path, exist_ok=True)

    full_log = os.path.join(work_path, 'full_build.log')
    build_log = os.path.join(work_path, 'build.log')
    pack_log = os.path.join(work_path, 'pack.log')
    clean_log = os.path.join(work_path, 'clean.log')  # reset/distclean log

    runner = CommandRunner(top_dir, log_file=full_log, verbose=verbose, debug=debug)

    task_start_time = datetime.now()
    with open(full_log, 'w') as f:
        f.write(f"{'='*60}\n")
        f.write(f"Quick Build Log\n")
        f.write(f"Board: {board}\n")
        f.write(f"Chip: {chip}\n")
        f.write(f"Configs: {configs}\n")
        f.write(f"{'='*60}\n\n")

    task_start_str = task_start_time.strftime('%Y-%m-%d %H:%M:%S')

    running_status = create_running_task_status(board, chip, configs)
    update_task_status(output_dir_with_date, config_folder, running_status)
    save_task_config(output_dir_with_date, config_folder, board, chip, configs, config_name=work_dir)

    error_message = None

    try:
        # Step 0: lunch
        log_progress(output_dir_with_date, f"[{config_folder}] Step 0: lunch")
        ret = runner.run_with_lunch(lunch_target, lunch_args)
        if ret != 0:
            error_message = f"lunch failed with return code {ret}"
            raise Exception(error_message)

        # Step 1: autoconfig
        # Base steps: autoconfig, distclean, quick_config, build, pack, collect, reset = 7
        # Adjust based on skip options:
        # - skip_distclean: -1
        # - is_default_build: -1 (skip quick_config)
        # - skip_reset: -1
        base_steps = 7
        if skip_distclean:
            base_steps -= 1
        if is_default_build:
            base_steps -= 1
        if skip_reset:
            base_steps -= 1
        total_steps = base_steps

        # Get flash type from .buildconfig (refreshed after lunch), default to 'default' if not set
        flash_type = get_board_flash_type(top_dir) or 'default'

        print(f"\n[1/{total_steps}] Executing: autoconfig for {board} (flash: {flash_type})")
        if progress_callback:
            progress_callback('autoconfig')
        log_progress(output_dir_with_date, f"[{config_folder}] Step 1: autoconfig")
        cmd = f"./build.sh autoconfig -o {linux_dev} -i {ic} -b {board} -n {flash_type}"
        ret = runner.run(cmd, step_name="Step 1: autoconfig")
        if ret != 0:
            error_message = f"autoconfig failed with return code {ret}"
            raise Exception(error_message)

        # Step 2: distclean
        if skip_distclean:
            print(f"\n[Distclean skipped] skip_distclean=true")
            log_progress(output_dir_with_date, f"[{config_folder}] Step 2: skipped (skip_distclean)")
            if progress_callback:
                progress_callback('distclean_skipped')
        else:
            print(f"\n[2/{total_steps}] Executing: distclean")
            log_progress(output_dir_with_date, f"[{config_folder}] Step 2: distclean")
            if progress_callback:
                progress_callback('distclean')
            cmd = "./build.sh distclean"
            ret = runner.run(cmd, step_name="Step 2: distclean")
            if ret != 0:
                print(f"  distclean returned {ret}, continuing...")

        # Step 3: quick_config
        # Calculate step number based on what was skipped
        # After distclean: step_counter = 2 (if skip_distclean) or 3 (if executed distclean)
        step_counter = 2 if skip_distclean else 3
        if not is_default_build:
            print(f"\n[{step_counter}/{total_steps}] Applying quick_config: {configs}")
            log_progress(output_dir_with_date, f"[{config_folder}] Step 3: quick_config")
            if progress_callback:
                progress_callback('quick_config')
            quick_config_script = os.path.join(top_dir, 'tools/quick/quick_config')
            buildconfig_path = os.path.join(top_dir, '.buildconfig')
            include_files = get_quick_config_includes(config, board)
            for cfg in configs:
                if cfg == 'default':
                    continue
                cmd = build_quick_config_command(
                    quick_config_script, buildconfig_path, cfg, include_files
                )
                ret = runner.run(cmd, step_name=f"Step 3: quick_config ({cfg})")
                if ret != 0:
                    error_message = f"quick_config {cfg} failed with return code {ret}"
                    raise Exception(error_message)
            step_counter += 1
        else:
            log_progress(output_dir_with_date, f"[{config_folder}] Step 3: skipped (default build)")

        # Step 4: build
        print(f"\n[{step_counter}/{total_steps}] Building with -j{parallel_jobs}")
        log_progress(output_dir_with_date, f"[{config_folder}] Step 4: build")
        if progress_callback:
            progress_callback('build')
        cmd = f"./build.sh tina -j{parallel_jobs}"
        ret = runner.run(cmd, extra_log_file=build_log, error_log_path=work_path, step_name="Step 4: build")
        if ret != 0:
            error_message = f"build failed with return code {ret}"
            raise Exception(error_message)
        step_counter += 1

        # Step 5: pack
        print(f"\n[{step_counter}/{total_steps}] Packing firmware")
        log_progress(output_dir_with_date, f"[{config_folder}] Step 5: pack")
        if progress_callback:
            progress_callback('pack')
        cmd = "./build.sh pack"
        ret = runner.run(cmd, extra_log_file=pack_log, error_log_path=work_path, step_name="Step 5: pack")
        if ret != 0:
            if auto_resize_on_pack_failure:
                print("\n  Pack failed. Attempting auto_resize partition...")
                log_progress(output_dir_with_date, f"[{config_folder}] Pack failed, attempting auto_resize")

                auto_resize_script = os.path.join(top_dir, 'tools/quick/auto_update_partition')
                buildconfig_path = os.path.join(top_dir, '.buildconfig')
                cmd = f"{auto_resize_script} {buildconfig_path} --non-interactive"
                resize_ret = runner.run(cmd, step_name="Step 5.1: auto_resize")

                if resize_ret == 0:
                    print("  Auto_resize succeeded. Retrying pack...")
                    log_progress(output_dir_with_date, f"[{config_folder}] Auto_resize succeeded, retrying pack")
                    cmd = "./build.sh pack"
                    ret = runner.run(cmd, extra_log_file=pack_log, error_log_path=work_path, step_name="Step 5.2: pack (retry)")
                    if ret != 0:
                        error_message = f"pack failed again after auto_resize (return code {ret})"
                        raise Exception(error_message)
                else:
                    error_message = f"auto_resize failed with return code {resize_ret}, pack failed"
                    raise Exception(error_message)
            else:
                error_message = f"pack failed with return code {ret}"
                raise Exception(error_message)
        step_counter += 1

        # Step 6: collect firmware
        print(f"\n[{step_counter}/{total_steps}] Collecting firmware")
        log_progress(output_dir_with_date, f"[{config_folder}] Step 6: collect firmware")
        if progress_callback:
            progress_callback('collect_firmware')

        # Log collect firmware operation
        with open(full_log, 'a') as f:
            f.write(f"\n{'='*60}\n")
            f.write(f"[Step 6: collect firmware] Started at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'='*60}\n")

        buildconfig_path = os.path.join(top_dir, '.buildconfig')
        buildconfig = utils.load_buildconfig(buildconfig_path)
        pack_out_dir = buildconfig.get('LICHEE_PACK_OUT_DIR', '')

        firmware_found = False
        out_dir = os.path.join(top_dir, 'out')
        firmware_file = None

        if os.path.exists(out_dir):
            firmware_candidates = [
                f for f in os.listdir(out_dir)
                if f.endswith('.img') and not f.startswith(('kernel', 'boot', 'rootfs', 'recovery'))
            ]
            if firmware_candidates:
                firmware_files = sorted(
                    firmware_candidates,
                    key=lambda f: os.path.getmtime(os.path.join(out_dir, f)),
                    reverse=True
                )
                src_firmware = os.path.join(out_dir, firmware_files[0])
                dst_firmware = os.path.join(work_path, 'firmware.img')
                shutil.copy(src_firmware, dst_firmware)
                firmware_file = firmware_files[0]
                print(f"  Copied: {firmware_files[0]} -> {config_folder}/firmware.img")
                firmware_found = True

        if not firmware_found and pack_out_dir:
            firmware_src = os.path.join(pack_out_dir, 'img')
            if os.path.exists(firmware_src):
                firmware_files = [f for f in os.listdir(firmware_src) if f.endswith('.img')]
                if firmware_files:
                    src_firmware = os.path.join(firmware_src, firmware_files[0])
                    dst_firmware = os.path.join(work_path, 'firmware.img')
                    shutil.copy(src_firmware, dst_firmware)
                    firmware_file = firmware_files[0]
                    print(f"  Copied: {firmware_files[0]} -> {config_folder}/firmware.img")
                    firmware_found = True

        # Log collect firmware result
        with open(full_log, 'a') as f:
            f.write(f"Searching directories: {out_dir}, {pack_out_dir}/img\n")
            if firmware_found:
                f.write(f"Found firmware: {firmware_file}\n")
                f.write(f"Copied to: {config_folder}/firmware.img\n")
            else:
                f.write(f"Firmware NOT found!\n")
            f.write(f"\n{'='*40}\n")
            f.write(f"[Step 6: collect firmware] Completed at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'='*40}\n")

        if not firmware_found:
            error_message = f"Firmware image not found. Checked: {out_dir}, {pack_out_dir}/img"
            raise Exception(error_message)

        step_counter += 1

        # Step 6b: collect artifacts (optional, based on config)
        collect_patterns = config['build_options'].get('collect_artifacts', [])
        art_count = 0
        if collect_patterns:
            print(f"\n[{step_counter}/{total_steps}] Collecting build artifacts")
            log_progress(output_dir_with_date, f"[{config_folder}] Step 6b: collect artifacts")
            if progress_callback:
                progress_callback('collect_artifacts')

            art_count, art_list = collect_artifacts(top_dir, work_path, config)
            if art_count > 0:
                print(f"  Collected {art_count} artifacts -> {config_folder}/artifacts/")
                with open(full_log, 'a') as f:
                    f.write(f"\n[Step 6b: collect artifacts] Collected {art_count} items:\n")
                    for item in art_list[:500]:
                        f.write(f"  {item}\n")
                    if art_count > 500:
                        f.write(f"  ... and {art_count - 500} more\n")
            else:
                print(f"  No artifacts matched the configured patterns")
            step_counter += 1

        # Step 7: reset
        if skip_reset:
            print(f"\n[Reset skipped] skip_reset=true")
            log_progress(output_dir_with_date, f"[{config_folder}] Step 7: skipped (skip_reset)")
            if progress_callback:
                progress_callback('reset_skipped')
        else:
            print(f"\n[{step_counter}/{total_steps}] Resetting code changes")
            log_progress(output_dir_with_date, f"[{config_folder}] Step 7: reset code")
            if progress_callback:
                progress_callback('reset_code')
            # Open full_log for appending reset output
            with open(full_log, 'a') as full_logf:
                reset_code_changes(top_dir, verbose, debug,
                                   log_file=full_logf, clean_log_file=clean_log)

        task_end_time = datetime.now()
        duration = int((task_end_time - task_start_time).total_seconds())

        success_status = create_completed_task_status(
            board, chip, configs, task_start_str,
            success=True, duration=duration, firmware_path='firmware.img',
            artifacts_count=art_count
        )
        update_task_status(output_dir_with_date, config_folder, success_status)
        log_progress(output_dir_with_date, f"[{config_folder}] Build completed successfully in {duration}s")

        return True, None

    except Exception as e:
        task_end_time = datetime.now()
        duration = int((task_end_time - task_start_time).total_seconds())

        failed_status = create_completed_task_status(
            board, chip, configs, task_start_str,
            success=False, error=str(e), duration=duration
        )
        update_task_status(output_dir_with_date, config_folder, failed_status)
        log_progress(output_dir_with_date, f"[{config_folder}] Build failed: {str(e)}")

        if skip_reset:
            print("\n[Reset skipped] skip_reset=true")
        else:
            print("\n[Reset] Restoring code after failure...")
            # Open full_log for appending reset output
            with open(full_log, 'a') as full_logf:
                reset_code_changes(top_dir, verbose, debug,
                                   log_file=full_logf, clean_log_file=clean_log)

        return False, str(e)


def rebuild_one_task(task, config, top_dir):
    """
    Execute a full rebuild for a single task that previously failed.

    Runs the complete build workflow (autoconfig + distclean + quick_config + build + pack + collect)
    for previously failed tasks. Successful tasks are skipped at the scheduler level.

    Args:
        task: Task dictionary (board, chip, configs, work_dir)
        config: Build configuration dict
        top_dir: SDK root directory

    Returns:
        (success: bool, error_message: str or None)
    """
    board = task['board']
    chip = task.get('chip', config['sdk_config'].get('ic', detect_ic() or 'v861'))
    configs = task['configs']
    work_dir = task['work_dir']

    is_default_build = (len(configs) == 1 and configs[0] == 'default')

    output_dir = config['build_options'].get('output_dir', '.quick_build')
    parallel_jobs = config['build_options'].get('parallel_jobs', 32)
    verbose = config['build_options'].get('verbose', False)
    debug = config['build_options'].get('debug', False)
    auto_resize_on_pack_failure = config['build_options'].get('auto_resize_on_pack_failure', False)
    linux_dev = config['sdk_config'].get('linux_dev', 'openwrt')
    ic = config['sdk_config'].get('ic', detect_ic() or 'v861')

    # Re-use the same output directory as the original build session
    date_output_dir = config['build_options'].get('date_output_dir')
    if not date_output_dir:
        task_start_time = datetime.now()
        date_folder = task_start_time.strftime('%Y%m%d_%H%M%S')
        date_output_dir = os.path.join(output_dir, date_folder)
        os.makedirs(date_output_dir, exist_ok=True)

    lunch_target = f"{ic}-{board}-tina"
    board_lunch_args = config.get('boards_config', {}).get(board, {}).get('lunch_args', None)
    lunch_args = board_lunch_args if board_lunch_args is not None else config['sdk_config'].get('lunch_args', [])

    work_path = os.path.join(date_output_dir, work_dir)
    os.makedirs(work_path, exist_ok=True)

    full_log = os.path.join(work_path, 'full_build.log')
    build_log = os.path.join(work_path, 'build.log')
    pack_log = os.path.join(work_path, 'pack.log')

    runner = CommandRunner(top_dir, log_file=full_log, verbose=verbose, debug=debug)

    task_start_time = datetime.now()
    with open(full_log, 'a') as f:
        f.write(f"\n{'='*60}\n")
        f.write(f"Quick Build Rebuild Log\n")
        f.write(f"Board: {board}\n")
        f.write(f"Chip: {chip}\n")
        f.write(f"Configs: {configs}\n")
        f.write(f"{'='*60}\n\n")

    task_start_str = task_start_time.strftime('%Y-%m-%d %H:%M:%S')

    running_status = create_running_task_status(board, chip, configs)
    update_task_status(date_output_dir, work_dir, running_status)
    save_task_config(date_output_dir, work_dir, board, chip, configs, config_name=work_dir)

    error_message = None

    try:
        # Step 0: lunch
        log_progress(date_output_dir, f"[{work_dir}] Rebuild Step 0: lunch")
        ret = runner.run_with_lunch(lunch_target, lunch_args)
        if ret != 0:
            error_message = f"lunch failed with return code {ret}"
            raise Exception(error_message)

        # Step 1: autoconfig
        flash_type = get_board_flash_type(top_dir) or 'default'
        print(f"\n[1] Executing: autoconfig for {board} (flash: {flash_type})")
        log_progress(date_output_dir, f"[{work_dir}] Rebuild Step 1: autoconfig")
        cmd = f"./build.sh autoconfig -o {linux_dev} -i {ic} -b {board} -n {flash_type}"
        ret = runner.run(cmd, step_name="Step 1: autoconfig")
        if ret != 0:
            error_message = f"autoconfig failed with return code {ret}"
            raise Exception(error_message)

        # Step 2: distclean
        print(f"\n[2] Executing: distclean")
        log_progress(date_output_dir, f"[{work_dir}] Rebuild Step 2: distclean")
        cmd = "./build.sh distclean"
        ret = runner.run(cmd, step_name="Step 2: distclean")
        if ret != 0:
            print(f"  distclean returned {ret}, continuing...")

        # Step 3: quick_config (skip if default build)
        if not is_default_build:
            print(f"\n[3] Applying quick_config: {configs}")
            log_progress(date_output_dir, f"[{work_dir}] Rebuild Step 3: quick_config")
            quick_config_script = os.path.join(top_dir, 'tools/quick/quick_config')
            buildconfig_path = os.path.join(top_dir, '.buildconfig')
            include_files = get_quick_config_includes(config, board)
            for cfg in configs:
                if cfg == 'default':
                    continue
                cmd = build_quick_config_command(
                    quick_config_script, buildconfig_path, cfg, include_files
                )
                ret = runner.run(cmd, step_name=f"Step 3: quick_config ({cfg})")
                if ret != 0:
                    error_message = f"quick_config {cfg} failed with return code {ret}"
                    raise Exception(error_message)

        # Step 4: build
        print(f"\n[4] Building with -j{parallel_jobs}")
        log_progress(date_output_dir, f"[{work_dir}] Rebuild Step 4: build")
        cmd = f"./build.sh tina -j{parallel_jobs}"
        ret = runner.run(cmd, extra_log_file=build_log, error_log_path=work_path, step_name="Step 4: build")
        if ret != 0:
            error_message = f"build failed with return code {ret}"
            raise Exception(error_message)

        # Step 5: pack
        print(f"\n[5] Packing firmware")
        log_progress(date_output_dir, f"[{work_dir}] Rebuild Step 5: pack")
        cmd = "./build.sh pack"
        ret = runner.run(cmd, extra_log_file=pack_log, error_log_path=work_path, step_name="Step 5: pack")
        if ret != 0:
            if auto_resize_on_pack_failure:
                print("\n  Pack failed. Attempting auto_resize partition...")
                log_progress(date_output_dir, f"[{work_dir}] Pack failed, attempting auto_resize")
                auto_resize_script = os.path.join(top_dir, 'tools/quick/auto_update_partition')
                buildconfig_path = os.path.join(top_dir, '.buildconfig')
                cmd = f"{auto_resize_script} {buildconfig_path} --non-interactive"
                resize_ret = runner.run(cmd, step_name="Step 5.1: auto_resize")
                if resize_ret == 0:
                    print("  Auto_resize succeeded. Retrying pack...")
                    log_progress(date_output_dir, f"[{work_dir}] Auto_resize succeeded, retrying pack")
                    cmd = "./build.sh pack"
                    ret = runner.run(cmd, extra_log_file=pack_log, error_log_path=work_path, step_name="Step 5.2: pack (retry)")
                    if ret != 0:
                        error_message = f"pack failed again after auto_resize (return code {ret})"
                        raise Exception(error_message)
                else:
                    error_message = f"auto_resize failed with return code {resize_ret}, pack failed"
                    raise Exception(error_message)
            else:
                error_message = f"pack failed with return code {ret}"
                raise Exception(error_message)

        # Step 6: collect firmware
        print(f"\n[6] Collecting firmware")
        log_progress(date_output_dir, f"[{work_dir}] Rebuild Step 6: collect firmware")

        with open(full_log, 'a') as f:
            f.write(f"\n{'='*60}\n")
            f.write(f"[Step 6: collect firmware] Started at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'='*60}\n")

        import utils
        buildconfig_path = os.path.join(top_dir, '.buildconfig')
        buildconfig = utils.load_buildconfig(buildconfig_path)
        pack_out_dir = buildconfig.get('LICHEE_PACK_OUT_DIR', '')

        firmware_found = False
        out_dir = os.path.join(top_dir, 'out')
        firmware_file = None

        if os.path.exists(out_dir):
            firmware_candidates = [
                f for f in os.listdir(out_dir)
                if f.endswith('.img') and not f.startswith(('kernel', 'boot', 'rootfs', 'recovery'))
            ]
            if firmware_candidates:
                firmware_files = sorted(
                    firmware_candidates,
                    key=lambda f: os.path.getmtime(os.path.join(out_dir, f)),
                    reverse=True
                )
                src_firmware = os.path.join(out_dir, firmware_files[0])
                dst_firmware = os.path.join(work_path, 'firmware.img')
                shutil.copy(src_firmware, dst_firmware)
                firmware_file = firmware_files[0]
                print(f"  Copied: {firmware_files[0]} -> {work_dir}/firmware.img")
                firmware_found = True

        if not firmware_found and pack_out_dir:
            firmware_src = os.path.join(pack_out_dir, 'img')
            if os.path.exists(firmware_src):
                firmware_files = [f for f in os.listdir(firmware_src) if f.endswith('.img')]
                if firmware_files:
                    src_firmware = os.path.join(firmware_src, firmware_files[0])
                    dst_firmware = os.path.join(work_path, 'firmware.img')
                    shutil.copy(src_firmware, dst_firmware)
                    firmware_file = firmware_files[0]
                    print(f"  Copied: {firmware_files[0]} -> {work_dir}/firmware.img")
                    firmware_found = True

        with open(full_log, 'a') as f:
            f.write(f"Searching directories: {out_dir}, {pack_out_dir}/img\n")
            if firmware_found:
                f.write(f"Found firmware: {firmware_file}\n")
                f.write(f"Copied to: {work_dir}/firmware.img\n")
            else:
                f.write(f"Firmware NOT found!\n")
            f.write(f"\n{'='*40}\n")
            f.write(f"[Step 6: collect firmware] Completed at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'='*40}\n")

        if not firmware_found:
            error_message = f"Firmware image not found. Checked: {out_dir}, {pack_out_dir}/img"
            raise Exception(error_message)

        # Step 6b: collect artifacts (optional, based on config)
        art_count, art_list = collect_artifacts(top_dir, work_path, config)
        if art_count > 0:
            print(f"  Collected {art_count} artifacts -> {work_dir}/artifacts/")
            with open(full_log, 'a') as f:
                f.write(f"\n[Step 6b: collect artifacts] Collected {art_count} items:\n")
                for item in art_list[:500]:
                    f.write(f"  {item}\n")
                if art_count > 500:
                    f.write(f"  ... and {art_count - 500} more\n")

        task_end_time = datetime.now()
        duration = int((task_end_time - task_start_time).total_seconds())

        success_status = create_completed_task_status(
            board, chip, configs, task_start_str,
            success=True, duration=duration, firmware_path='firmware.img',
            artifacts_count=art_count
        )
        update_task_status(date_output_dir, work_dir, success_status)
        log_progress(date_output_dir, f"[{work_dir}] Rebuild completed successfully in {duration}s")

        return True, None

    except Exception as e:
        task_end_time = datetime.now()
        duration = int((task_end_time - task_start_time).total_seconds())

        failed_status = create_completed_task_status(
            board, chip, configs, task_start_str,
            success=False, error=str(e), duration=duration
        )
        update_task_status(date_output_dir, work_dir, failed_status)
        log_progress(date_output_dir, f"[{work_dir}] Rebuild failed: {str(e)}")

        return False, str(e)
