#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# Reset Module - Code Reset for Clean Build State

import os
import sys
import subprocess

from .display import BuildProgressDisplay


def run_command_with_display(cmd, top_dir, debug=False, progress_display=None, log_file=None):
    """Run command and display output with scrolling display.

    Args:
        cmd: Command to execute
        top_dir: Working directory
        debug: Print debug info
        progress_display: BuildProgressDisplay instance
        log_file: Optional file handle to write log
    """
    if debug:
        print(f"  [DEBUG] Executing: {cmd}")

    if log_file:
        log_file.write(f"\n{'='*40}\n")
        log_file.write(f"[CMD] {cmd}\n")
        log_file.write(f"{'='*40}\n")

    process = subprocess.Popen(
        cmd,
        cwd=top_dir,
        shell=True,
        executable='/bin/bash',
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    for line in process.stdout:
        decoded = line.decode()
        if log_file:
            log_file.write(decoded)
        if progress_display:
            progress_display.update(decoded)
        else:
            sys.stdout.write(decoded)
            sys.stdout.flush()

    return process.wait()


def reset_code_changes(top_dir, verbose=False, debug=False, log_file=None, clean_log_file=None):
    """
    Reset all code changes back to original state.

    This ensures each build starts from clean code, preventing
    configuration changes from affecting subsequent builds.

    Args:
        top_dir: SDK root directory
        verbose: Show verbose output
        debug: Show debug info
        log_file: Optional file handle for full_build.log
        clean_log_file: Optional file path for clean.log (distclean output)

    Steps:
    1. Git/repo reset (checkout, clean)
    2. build.sh distclean (clean out, kernel, openwrt)
    3. Clean .buildconfig

    Note: .quick_build directory (build logs) is preserved as it's
    in the root directory, not inside out/.
    """
    print("\n[Reset] Restoring code to original state...")

    if log_file:
        log_file.write(f"\n{'='*60}\n")
        log_file.write("[RESET] Code reset started\n")
        log_file.write(f"{'='*60}\n")

    # Use scrolling display when not verbose
    progress_display = BuildProgressDisplay(max_lines=10) if not verbose else None

    # Step 1: distclean via build.sh (more thorough than rm -rf)
    # This cleans out/, kernel, openwrt properly
    if log_file:
        log_file.write("\n[Step 1] distclean\n")

    # Open clean.log for distclean output
    clean_logf = None
    if clean_log_file:
        clean_logf = open(clean_log_file, 'w')
        clean_logf.write(f"{'='*60}\n")
        clean_logf.write("Distclean Log\n")
        clean_logf.write(f"{'='*60}\n\n")

    distclean_script = os.path.join(top_dir, 'build.sh')
    if os.path.exists(distclean_script):
        cmd = "./build.sh distclean"

        if debug:
            print(f"  [DEBUG] Executing: {cmd}")

        if log_file:
            log_file.write(f"[CMD] {cmd}\n")

        if clean_logf:
            clean_logf.write(f"[CMD] {cmd}\n")
            clean_logf.write(f"{'='*40}\n")

        process = subprocess.Popen(
            cmd,
            cwd=top_dir,
            shell=True,
            executable='/bin/bash',
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

        for line in process.stdout:
            decoded = line.decode()
            if log_file:
                log_file.write(decoded)
            if clean_logf:
                clean_logf.write(decoded)
            if progress_display:
                progress_display.update(decoded)
            else:
                sys.stdout.write(decoded)
                sys.stdout.flush()

        ret = process.wait()
        if ret != 0 and verbose:
            print(f"  Warning: distclean returned {ret}")
    else:
        # Fallback: manually clean out directory
        out_dir = os.path.join(top_dir, 'out')
        if os.path.exists(out_dir):
            cmd = f"rm -rf {out_dir}"
            run_command_with_display(cmd, top_dir, debug, progress_display, log_file)

    if clean_logf:
        clean_logf.write(f"\n{'='*60}\n")
        clean_logf.write("Distclean completed\n")
        clean_logf.close()

    # Step 2: Git/repo reset
    if log_file:
        log_file.write("\n[Step 2] Git/repo reset\n")

    repo_dir = os.path.join(top_dir, '.repo')
    is_repo_project = os.path.exists(repo_dir)

    if is_repo_project:
        cmds = [
            "repo forall -c 'git stash'",
            "repo forall -c 'git checkout .'",
            "repo forall -c 'git clean -fd'",
        ]
        for cmd in cmds:
            ret = run_command_with_display(cmd, top_dir, debug, progress_display, log_file)
            if ret != 0 and verbose:
                print(f"  Warning: {cmd} returned {ret}")
    else:
        git_dir = os.path.join(top_dir, '.git')
        is_git_repo = os.path.exists(git_dir)

        if is_git_repo:
            cmd = "git checkout ."
            ret = run_command_with_display(cmd, top_dir, debug, progress_display, log_file)
            if ret != 0:
                print(f"  Warning: git checkout returned {ret}")
        else:
            msg = "Not a git/repo repository, skipping git reset"
            if progress_display:
                progress_display.update(msg + '\n')
            else:
                print(f"  {msg}")
            if log_file:
                log_file.write(f"  {msg}\n")

    # Step 3: Clean .buildconfig (will be regenerated by next lunch)
    if log_file:
        log_file.write("\n[Step 3] Clean .buildconfig\n")

    buildconfig_path = os.path.join(top_dir, '.buildconfig')
    if os.path.exists(buildconfig_path):
        cmd = f"rm -rf {buildconfig_path}"
        run_command_with_display(cmd, top_dir, debug, progress_display, log_file)

    # Finish display
    if progress_display:
        progress_display.finish()

    if log_file:
        log_file.write(f"\n{'='*60}\n")
        log_file.write("[RESET] Code reset completed\n")
        log_file.write(f"{'='*60}\n")
        log_file.flush()

    print("  Code reset completed")