#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# Error Analyzer Module - Extract and analyze build errors

import re
import os
from datetime import datetime


# 错误模式定义 - 匹配常见编译/构建错误格式
ERROR_PATTERNS = {
    'compile_error': [
        r'^[^:]+:\d+:\d+: error:',
        r'^[^:]+:\d+: error:',
        r': error: ',
    ],
    'link_error': [
        r'undefined reference to',
        r'cannot find -l',
        r'multiple definition of',
        r'ld returned \d+ exit status',
    ],
    'make_error': [
        r'make\[\d+\]: \*\*\*',
        r"recipe for target .+ failed",
        r'\*\*\* \[.+\] Error \d+',
        r'Error \d+$',
        r'make: .* Error \d+',
    ],
    'pack_error': [
        r'Error: partition',
        r'Failed to create',
        r'pack.*failed',
        r'partition.*exceeded',
    ],
    'openwrt_error': [
        r'Package .+ is missing dependencies',
        r'No rule to make target',
        r'dependency loop',
        r'ERROR: package/.+ failed to build',
        r'failed to build\.',
        r'build failed',
        r'build_openwrt_rootfs failed',
        r'build_openwrt_kernel failed',
    ],
    'build_error': [
        r'ERROR: .+ failed',
        r'FAILED:',
        r'fatal error:',
        r'Fatal:',
    ],
    'warning': [
        r'^[^:]+:\d+:\d+: warning:',
        r'^[^:]+:\d+: warning:',
        r': warning: ',
    ],
}

# compile.txt 引用模式
COMPILE_TXT_PATTERN = r'More error (defails|details) please refer to:\s*(.+compile\.txt)'


def clean_log_line(line):
    """移除日志前缀和 ANSI 转义码，提取纯净内容。

    Tina SDK 日志常有：
    - 时间戳前缀："05-11 15:32:09.138 2606093 D mkkernel  : ..."
    - ANSI 转义码：␛[33m ... ␛[m␛[0m
    """
    # 移除 ANSI 转义码（如 ESC[33m, ESC[m, ESC[0m）
    ansi_pattern = r'\x1b\[[0-9;]*m|\x1b\[m|\x1b\[0m'
    line = re.sub(ansi_pattern, '', line)

    # 移除日志时间戳前缀
    patterns = [
        r'^\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+ \d+ D \w+\s+:\s*',
        r'^\d{2}-\d{2} \d{2}:\d{2}:\d+\s+',
        r'^\[\d+/\d+\]\s*',
    ]
    for pattern in patterns:
        match = re.match(pattern, line)
        if match:
            return line[match.end():]
    return line


def extract_file_path(line):
    """从错误行中提取文件路径。

    匹配格式：/path/to/file.c:line:col: 或 /path/to/file.c:line:
    """
    # 匹配绝对路径
    match = re.match(r'^(/[^\s:]+):\d+', line)
    if match:
        return match.group(1)
    # 匹配相对路径
    match = re.match(r'^([a-zA-Z0-9_./-]+):\d+', line)
    if match and (os.path.sep in match.group(1) or '/' in match.group(1)):
        return match.group(1)
    return None


def extract_compile_txt_paths(log_path):
    """从日志中提取 compile.txt 文件路径。

    当 OpenWrt 包编译失败时，日志会提示：
    "More error details please refer to: /path/to/compile.txt"

    Args:
        log_path: 日志文件路径

    Returns:
        List of compile.txt file paths
    """
    compile_txt_paths = []

    if not os.path.exists(log_path):
        return compile_txt_paths

    with open(log_path, 'r', errors='replace') as f:
        for line in f:
            cleaned = clean_log_line(line)
            match = re.search(COMPILE_TXT_PATTERN, cleaned, re.IGNORECASE)
            if match:
                txt_path = match.group(2).strip()
                # 移除可能的多余斜杠
                txt_path = re.sub(r'/+', '/', txt_path)
                if os.path.exists(txt_path):
                    compile_txt_paths.append(txt_path)
                elif txt_path.startswith('/home'):
                    # 可能路径不完整，尝试补全
                    # 日志中的路径通常已经是完整路径
                    pass

    return compile_txt_paths


def read_compile_txt_content(txt_path, max_lines=100):
    """读取 compile.txt 文件内容。

    Args:
        txt_path: compile.txt 文件路径
        max_lines: 最大读取行数（防止文件过大）

    Returns:
        文件内容字符串
    """
    if not os.path.exists(txt_path):
        return f"[File not found: {txt_path}]"

    try:
        with open(txt_path, 'r', errors='replace') as f:
            lines = f.readlines()

        if len(lines) > max_lines:
            # 只取最后部分（通常错误在末尾）
            content = ''.join(lines[-max_lines:])
            return f"[Showing last {max_lines} lines of {len(lines)} total]\n{content}"
        else:
            return ''.join(lines)
    except Exception as e:
        return f"[Error reading file: {e}]"


def extract_errors_from_log(log_path, include_warnings=True):
    """从日志文件中提取错误信息。

    Args:
        log_path: 日志文件路径
        include_warnings: 是否包含警告（默认 True）

    Returns:
        List of error dicts with keys: type, line, line_number, context, file
    """
    if not os.path.exists(log_path):
        return []

    errors = []
    with open(log_path, 'r', errors='replace') as f:
        lines = f.readlines()

    # 预处理：清理日志前缀和 ANSI 码
    cleaned_lines = [clean_log_line(line) for line in lines]

    for i, line in enumerate(cleaned_lines):
        line_stripped = line.strip()
        if not line_stripped:
            continue

        for error_type, patterns in ERROR_PATTERNS.items():
            # 跳过警告（如果不需要）
            if error_type == 'warning' and not include_warnings:
                continue

            for pattern in patterns:
                if re.search(pattern, line_stripped, re.IGNORECASE):
                    # 提取上下文（前后各 3 行）
                    context_start = max(0, i - 3)
                    context_end = min(len(lines), i + 4)
                    context_lines = cleaned_lines[context_start:context_end]

                    # 记录原始行号
                    original_line = lines[i].strip()

                    errors.append({
                        'type': error_type,
                        'line': line_stripped,
                        'original_line': original_line,
                        'line_number': i + 1,
                        'context': ''.join(context_lines),
                        'file': extract_file_path(line_stripped),
                    })
                    break  # 只匹配一个类型

    return errors


def write_error_log(work_path, errors, step_name=None, log_path=None):
    """写入 error.log 文件。

    Args:
        work_path: 工作目录路径（error.log 将写入此目录）
        errors: 错误列表
        step_name: 失败步骤名称（可选）
        log_path: 原始日志文件路径（用于提取 compile.txt）

    Returns:
        error.log 文件路径
    """
    error_log_path = os.path.join(work_path, 'error.log')

    # 即使没有 errors，如果有 compile.txt 也需要写入
    compile_txt_paths = []
    if log_path:
        compile_txt_paths = extract_compile_txt_paths(log_path)

    # 如果既没有 errors 也没有 compile.txt，返回 None
    if not errors and not compile_txt_paths:
        return None

    with open(error_log_path, 'w') as f:
        f.write(f"{'='*60}\n")
        f.write(f"Build Error Log\n")
        if step_name:
            f.write(f"Failed Step: {step_name}\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        if errors:
            f.write(f"Total Issues Found: {len(errors)}\n")
        if compile_txt_paths:
            f.write(f"Compile.txt Files: {len(compile_txt_paths)}\n")
        f.write(f"{'='*60}\n\n")

        # 写入 compile.txt 内容（优先显示，因为这是最关键的错误信息）
        if compile_txt_paths:
            f.write(f"\n{'='*60}\n")
            f.write(f"COMPILE.TXT CONTENT (Detailed Error Logs)\n")
            f.write(f"{'='*60}\n")

            for txt_path in compile_txt_paths:
                f.write(f"\n[File: {txt_path}]\n")
                f.write(f"{'-'*50}\n")
                content = read_compile_txt_content(txt_path, max_lines=150)
                f.write(content)
                f.write('\n')

        # 按类型分组统计 errors
        if errors:
            by_type = {}
            for e in errors:
                t = e['type']
                if t not in by_type:
                    by_type[t] = []
                by_type[t].append(e)

            # 按严重程度排序：error types > warning
            type_order = ['build_error', 'compile_error', 'link_error', 'make_error', 'openwrt_error', 'pack_error', 'warning']
            sorted_types = sorted(by_type.keys(), key=lambda x: type_order.index(x) if x in type_order else 99)

            for error_type in sorted_types:
                type_errors = by_type[error_type]
                f.write(f"\n[{error_type.upper()}] - {len(type_errors)} occurrences\n")
                f.write(f"{'-'*50}\n")

                # 按文件分组
                by_file = {}
                for e in type_errors:
                    file_key = e['file'] or 'unknown'
                    if file_key not in by_file:
                        by_file[file_key] = []
                    by_file[file_key].append(e)

                for file_path, file_errors in sorted(by_file.items()):
                    if file_path != 'unknown':
                        f.write(f"\n  File: {file_path}\n")

                    for e in file_errors:
                        f.write(f"\n  Line {e['line_number']}:\n")
                        # 写入上下文，带缩进
                        for ctx_line in e['context'].splitlines():
                            f.write(f"    {ctx_line}\n")
                        f.write("\n")

    return error_log_path


def get_error_summary(errors):
    """生成错误摘要。

    Args:
        errors: 错误列表

    Returns:
        Summary dict with total, by_type, files, error_count, warning_count
    """
    summary = {
        'total': len(errors),
        'by_type': {},
        'files': [],
        'error_count': 0,
        'warning_count': 0,
    }

    files_set = set()
    for e in errors:
        t = e['type']
        summary['by_type'][t] = summary['by_type'].get(t, 0) + 1

        if e['file']:
            files_set.add(e['file'])

        # 统计 error 和 warning 数量
        if t == 'warning':
            summary['warning_count'] += 1
        else:
            summary['error_count'] += 1

    summary['files'] = sorted(list(files_set))
    return summary


def print_error_summary(errors, max_lines=20, compile_txt_paths=None):
    """打印错误摘要到终端。

    Args:
        errors: 错误列表
        max_lines: 最大打印行数（防止输出过多）
        compile_txt_paths: compile.txt 文件路径列表
    """
    # 先显示 compile.txt 信息
    if compile_txt_paths:
        print(f"\n  {'='*50}")
        print(f"  COMPILE.TXT FILES FOUND:")
        print(f"  {'='*50}")
        for txt_path in compile_txt_paths:
            # 简化显示
            short_path = txt_path.split('/')[-3:]  # 显示最后3级目录
            print(f"    .../{'/'.join(short_path)}")

    if not errors and not compile_txt_paths:
        print("  No errors found in log")
        return

    if errors:
        summary = get_error_summary(errors)

        print(f"\n  {'='*50}")
        print(f"  Error Summary")
        print(f"  {'='*50}")
        print(f"  Total: {summary['total']} issues")
        print(f"  Errors: {summary['error_count']}, Warnings: {summary['warning_count']}")

        if summary['by_type']:
            print(f"\n  By Type:")
            for t, count in sorted(summary['by_type'].items()):
                print(f"    {t}: {count}")

        if summary['files']:
            print(f"\n  Files with issues ({len(summary['files'])}):")
            for file_path in summary['files'][:max_lines]:
                # 简化路径显示
                if len(file_path) > 60:
                    file_path = '...' + file_path[-57:]
                print(f"    {file_path}")

            if len(summary['files']) > max_lines:
                print(f"    ... and {len(summary['files']) - max_lines} more files")

    print(f"  {'='*50}")