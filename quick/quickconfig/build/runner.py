#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# Runner Module - Command Execution for Tina SDK Build

import os
import sys
import subprocess
from datetime import datetime

from .display import BuildProgressDisplay


class CommandRunner:
    """
    Command runner for Tina SDK build.

    Usage:
        runner = CommandRunner(top_dir, log_file=full_log, verbose=True, debug=True)
        runner.run("./build.sh distclean")
        runner.run("./build.sh tina -j{parallel_jobs}", extra_log_file=build_log)
        runner.run("./build.sh pack", extra_log_file=pack_log)
    """

    def __init__(self, top_dir, log_file=None, verbose=False, debug=False):
        self.top_dir = top_dir
        self.log_file = log_file  # Default log file for all commands
        self.verbose = verbose
        self.debug = debug

    def update(self, **kwargs):
        """Update runner configuration."""
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
        return self

    def run_with_lunch(self, lunch_target, lunch_args=None, log_file=None):
        """
        Run lunch with interactive inputs.

        Args:
            lunch_target: Lunch target (e.g., v861-bga_perf1-tina)
            lunch_args: List of inputs for interactive prompts
            log_file: Optional log file to capture output (defaults to self.log_file)

        Returns:
            Exit code (0 for success)
        """
        # Use self.log_file as default
        log_file = log_file or self.log_file

        if lunch_args:
            input_str = '\n'.join(lunch_args) + '\n'
            cmd = f"source build/envsetup.sh && printf '{input_str}' | lunch {lunch_target}"
        else:
            cmd = f"source build/envsetup.sh && lunch {lunch_target}"

        print(f"\n[Setting up environment]")
        if self.debug:
            print(f"  [DEBUG] lunch {lunch_target}")

        logf = open(log_file, 'a') if log_file else open(os.devnull, 'w')
        progress_display = BuildProgressDisplay(max_lines=10) if not self.verbose else None

        try:
            # Write step header with timestamp
            logf.write(f"\n{'='*60}\n")
            logf.write(f"[Step 0: lunch] Started at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            logf.write(f"{'='*60}\n")
            logf.write(f"[CMD] {cmd}\n")

            process = subprocess.Popen(
                cmd,
                cwd=self.top_dir,
                shell=True,
                executable='/bin/bash',
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            for line in process.stdout:
                decoded = line.decode()
                logf.write(decoded)
                if self.verbose:
                    sys.stdout.write(decoded)
                    sys.stdout.flush()
                elif progress_display:
                    progress_display.update(decoded)

            if progress_display:
                progress_display.finish()

            exit_code = process.wait()
            logf.write(f"\n[Step 0: lunch] Completed at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}, Return code: {exit_code}\n")
            logf.flush()

            return exit_code
        finally:
            logf.close()

    def run(self, cmd, log_file=None, extra_log_file=None, error_log_path=None, step_name=None):
        """
        Run command with real-time output display.

        Args:
            cmd: Command to execute
            log_file: Primary log file path (defaults to self.log_file)
            extra_log_file: Optional additional log file (e.g., separate build.log)
            error_log_path: Optional path to extract errors on failure (directory)
            step_name: Optional step name for logging (e.g., "Step 1: autoconfig")

        Returns:
            Exit code of the command
        """
        # Use self.log_file as default
        log_file = log_file or self.log_file

        if self.debug:
            print(f"  [DEBUG] Executing: {cmd}")

        mode = 'a' if log_file and os.path.exists(log_file) else 'w'
        logf = open(log_file, mode) if log_file else open(os.devnull, 'w')
        extra_logf = open(extra_log_file, 'w') if extra_log_file else None
        progress_display = BuildProgressDisplay(max_lines=10) if not self.verbose else None

        start_time = datetime.now()

        try:
            # Write step header with timestamp
            logf.write(f"\n{'='*60}\n")
            if step_name:
                logf.write(f"[{step_name}] Started at {start_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            else:
                logf.write(f"[CMD] Started at {start_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            logf.write(f"{'='*60}\n")
            logf.write(f"[CMD] {cmd}\n")

            if extra_logf:
                extra_logf.write(f"{'='*60}\n")
                if step_name:
                    extra_logf.write(f"[{step_name}] Started at {start_time.strftime('%H:%M:%S')}\n")
                extra_logf.write(f"[CMD] {cmd}\n")
                extra_logf.write(f"{'='*60}\n")

            process = subprocess.Popen(
                cmd,
                cwd=self.top_dir,
                shell=True,
                executable='/bin/bash',
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            for line in process.stdout:
                decoded = line.decode()
                logf.write(decoded)
                if extra_logf:
                    extra_logf.write(decoded)

                if self.verbose:
                    sys.stdout.write(decoded)
                    sys.stdout.flush()
                elif progress_display:
                    progress_display.update(decoded)

            if progress_display:
                progress_display.finish()

            exit_code = process.wait()
            end_time = datetime.now()
            duration = int((end_time - start_time).total_seconds())

            # Write completion marker
            logf.write(f"\n{'='*40}\n")
            if step_name:
                logf.write(f"[{step_name}] Completed at {end_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
                logf.write(f"Duration: {duration}s, Return code: {exit_code}\n")
            else:
                logf.write(f"[CMD] Completed, Return code: {exit_code}\n")
            logf.write(f"{'='*40}\n")

            # 确保 logf 已 flush 到磁盘，再提取错误
            logf.flush()
            if extra_logf:
                extra_logf.flush()

            # 如果失败且有日志文件，提取错误到 error.log
            if exit_code != 0 and log_file and error_log_path:
                self._extract_errors_on_failure(log_file, error_log_path, cmd)

            return exit_code
        finally:
            logf.close()
            if extra_logf:
                extra_logf.close()

    def _extract_errors_on_failure(self, log_file, error_log_path, cmd):
        """命令失败时提取错误信息写入 error.log。"""
        try:
            from .error_analyzer import (
                extract_errors_from_log,
                write_error_log,
                print_error_summary,
                extract_compile_txt_paths,
            )
            errors = extract_errors_from_log(log_file)
            compile_txt_paths = extract_compile_txt_paths(log_file)

            # 即使没有 errors，只要有 compile.txt 也需要生成 error.log
            if errors or compile_txt_paths:
                error_log = write_error_log(
                    error_log_path, errors, step_name=cmd, log_path=log_file
                )
                if error_log:
                    print(f"  Error log saved to: {os.path.basename(error_log_path)}/error.log")
                    print_error_summary(errors, max_lines=10, compile_txt_paths=compile_txt_paths)
        except Exception as e:
            if self.debug:
                print(f"  [DEBUG] Error extraction failed: {e}")