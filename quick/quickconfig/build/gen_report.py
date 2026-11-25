#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# HTML Report Generator - Industrial/Terminal Aesthetic Design
# Single-file HTML build report with distinctive visual identity

import os
import json
import re
from datetime import datetime

# Get the directory where this script is located
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(SCRIPT_DIR, 'assets')


def highlight_log_content(text):
    """
    Highlight error/warning/info patterns in log text.
    Returns HTML with <span> tags for colored output.
    """
    # Escape HTML first
    text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

    # Highlight patterns (order matters: longer patterns first)
    patterns = [
        # Error patterns (red)
        (r'(\[ERROR\])', 'log-highlight-error'),
        (r'(\[ERR\])', 'log-highlight-error'),
        (r'(\[FAILED\])', 'log-highlight-error'),
        (r'(\[FAIL\])', 'log-highlight-error'),
        (r'(\berror\b)', 'log-highlight-error', re.IGNORECASE),
        (r'(\bError\b)', 'log-highlight-error'),
        (r'(\berrors\b)', 'log-highlight-error', re.IGNORECASE),
        (r'(\bfailed\b)', 'log-highlight-error', re.IGNORECASE),
        (r'(\bFAILURE\b)', 'log-highlight-error'),
        (r'(\bfatal\b)', 'log-highlight-error', re.IGNORECASE),
        (r'(\bFatal\b)', 'log-highlight-error'),
        (r'(\bsegmentation fault\b)', 'log-highlight-error', re.IGNORECASE),
        (r'(\bundefined reference\b)', 'log-highlight-error', re.IGNORECASE),
        (r'(\bcannot find\b)', 'log-highlight-error', re.IGNORECASE),
        (r'(\bNo such file\b)', 'log-highlight-error', re.IGNORECASE),
        (r'(\bPermission denied\b)', 'log-highlight-error', re.IGNORECASE),

        # Warning patterns (orange)
        (r'(\[WARNING\])', 'log-highlight-warning'),
        (r'(\[WARN\])', 'log-highlight-warning'),
        (r'(\bwarning\b)', 'log-highlight-warning', re.IGNORECASE),
        (r'(\bWarning\b)', 'log-highlight-warning'),
        (r'(\bwarnings\b)', 'log-highlight-warning', re.IGNORECASE),
        (r'(\bWARN\b)', 'log-highlight-warning'),

        # Success patterns (green)
        (r'(\[SUCCESS\])', 'log-highlight-success'),
        (r'(\[OK\])', 'log-highlight-success'),
        (r'(\[PASS\])', 'log-highlight-success'),
        (r'(\bsuccess\b)', 'log-highlight-success', re.IGNORECASE),
        (r'(\bSuccess\b)', 'log-highlight-success'),
        (r'(\bcompleted\b)', 'log-highlight-success', re.IGNORECASE),
        (r'(\bFinished\b)', 'log-highlight-success'),
        (r'(\bBuilt\b)', 'log-highlight-success'),

        # Info patterns (blue)
        (r'(\[INFO\])', 'log-highlight-info'),
        (r'(\[CMD\])', 'log-highlight-info'),
        (r'(\[Step\b)', 'log-highlight-info'),
        (r'(\bNote\b)', 'log-highlight-info'),
    ]

    for pattern_item in patterns:
        if len(pattern_item) == 2:
            pattern, cls = pattern_item
            flags = 0
        else:
            pattern, cls, flags = pattern_item
        text = re.sub(pattern, f'<span class="{cls}">\\1</span>', text, flags=flags)

    return text


def load_asset_file(asset_path):
    """Load asset file content from assets directory."""
    full_path = os.path.join(ASSETS_DIR, asset_path)
    if not os.path.exists(full_path):
        print(f"Warning: Asset file not found: {full_path}")
        return ""
    try:
        with open(full_path, 'r', encoding='utf-8') as f:
            return f.read()
    except Exception as e:
        print(f"Error loading asset {asset_path}: {e}")
        return ""


def load_result_data(output_dir):
    """Load result.json from build output directory."""
    result_file = os.path.join(output_dir, 'result.json')
    if not os.path.exists(result_file):
        return None
    try:
        with open(result_file, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading result.json: {e}")
        return None


def load_log_file(output_dir, work_dir, log_name):
    """Load log file content."""
    log_path = os.path.join(output_dir, work_dir, log_name)
    if not os.path.exists(log_path):
        return None
    try:
        with open(log_path, 'r', errors='replace') as f:
            return f.read()
    except Exception as e:
        return f"[Error reading {log_name}: {e}]"


def load_task_config(output_dir, work_dir):
    """Load config.json from task directory."""
    config_path = os.path.join(output_dir, work_dir, 'config.json')
    if not os.path.exists(config_path):
        return None
    try:
        with open(config_path, 'r') as f:
            return json.load(f)
    except Exception as e:
        return None


def generate_commands_text(task_config, ic, linux_dev='openwrt'):
    """Generate command text from task config."""
    if not task_config:
        return None

    board = task_config.get('board', 'unknown')
    configs = task_config.get('configs', [])

    # Build commands
    lines = []
    lines.append("source build/envsetup.sh")
    # Lunch format: v861-bga_perf1-tina (openwrt) or v861-bga_perf1-br (buildroot)
    suffix = 'tina' if linux_dev == 'openwrt' else 'br'
    lines.append(f"lunch {ic}-{board}-{suffix}")

    # Add quick_config commands if not default
    if configs and configs != ['default']:
        for config in configs:
            lines.append(f"quick_config {config}")

    lines.append("mp")

    return '\n'.join(lines)


def format_duration(seconds):
    """Format duration in human-readable format."""
    if seconds <= 0:
        return "0s"
    hours = int(seconds / 3600)
    minutes = int((seconds % 3600) / 60)
    secs = int(seconds % 60)
    parts = []
    if hours > 0:
        parts.append(f"{hours}h")
    if minutes > 0:
        parts.append(f"{minutes}m")
    if secs > 0 and hours == 0:
        parts.append(f"{secs}s")
    return ' '.join(parts) if parts else "0s"


def escape_html(text):
    """Escape HTML special characters."""
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def generate_html_report(output_dir, result_data=None):
    """Generate single-file HTML report with Industrial/Terminal aesthetic."""
    if result_data is None:
        result_data = load_result_data(output_dir)

    if result_data is None:
        print(f"No result.json found in {output_dir}")
        return None

    # Load assets
    css_content = load_asset_file('css/base.css')
    js_content = load_asset_file('js/charts.js')

    build_info = result_data.get('build_info', {})
    summary = result_data.get('summary', {})
    tasks = result_data.get('tasks', [])

    start_time = build_info.get('start_time', 'Unknown')
    end_time = build_info.get('end_time', 'Unknown')
    total_duration = build_info.get('total_duration_seconds', 0)
    ic = build_info.get('ic', 'Unknown')
    linux_dev = build_info.get('linux_dev', 'Unknown')

    completed = summary.get('completed', 0)
    failed = summary.get('failed', 0)
    skipped = summary.get('skipped', 0)
    interrupted = summary.get('interrupted', 0)
    total = summary.get('total_tasks', completed + failed + skipped + interrupted)
    success_rate = summary.get('success_rate', f'{completed}/{total}')

    # Build HTML
    html_parts = []

    html_parts.append(f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>BUILD REPORT // Tina SDK</title>
    <style>
{css_content}
    </style>
</head>
<body>
<div class="container">

<header>
    <h1 class="title">TINA SDK BUILD REPORT</h1>
    <div class="session-grid">
        <div class="session-item">
            <span class="session-label">IC:</span>
            <span class="session-value">{ic}</span>
        </div>
        <div class="session-item">
            <span class="session-label">PLATFORM:</span>
            <span class="session-value">{linux_dev}</span>
        </div>
        <div class="session-item">
            <span class="session-label">START:</span>
            <span class="session-value">{start_time}</span>
        </div>
        <div class="session-item">
            <span class="session-label">END:</span>
            <span class="session-value">{end_time}</span>
        </div>
        <div class="session-item">
            <span class="session-label">DURATION:</span>
            <span class="session-value">{format_duration(total_duration)}</span>
        </div>
    </div>
</header>

<section id="summary">
    <div class="stat-box success">
        <div class="stat-value">{completed}</div>
        <div class="stat-label">SUCCESS</div>
    </div>
    <div class="stat-box failed">
        <div class="stat-value">{failed}</div>
        <div class="stat-label">FAILED</div>
    </div>
    <div class="stat-box skipped">
        <div class="stat-value">{skipped}</div>
        <div class="stat-label">SKIPPED</div>
    </div>
    <div class="stat-box rate">
        <div class="stat-value">{success_rate}</div>
        <div class="stat-label">SUCCESS RATE</div>
    </div>
</section>

<section id="how-to-build">
    <div class="section-header info">HOW TO BUILD</div>
    <div class="build-guide">
        <div class="build-step">
            <span class="step-num">1</span>
            <div class="step-content">
                <div class="step-title">Setup Environment</div>
                <pre class="step-cmd">source build/envsetup.sh</pre>
            </div>
        </div>
        <div class="build-step">
            <span class="step-num">2</span>
            <div class="step-content">
                <div class="step-title">Select Board Configuration</div>
                <pre class="step-cmd">lunch {ic} &lt;board_name&gt;</pre>
            </div>
        </div>
        <div class="build-step">
            <span class="step-num">3</span>
            <div class="step-content">
                <div class="step-title">Apply Quick Config (optional)</div>
                <pre class="step-cmd">quick_config &lt;config_item&gt;</pre>
            </div>
        </div>
        <div class="build-step">
            <span class="step-num">4</span>
            <div class="step-content">
                <div class="step-title">Build & Pack Firmware</div>
                <pre class="step-cmd">mp</pre>
            </div>
        </div>
    </div>
</section>
''')

    # Tasks section with filter buttons
    html_parts.append('''
<section id="tasks-section">
    <div id="tasks-header">
        <h2>BUILD TASKS</h2>
        <div class="filter-bar">
            <button class="filter-btn active" onclick="filterTasks('all')">ALL</button>
            <button class="filter-btn" onclick="filterTasks('success')">SUCCESS</button>
            <button class="filter-btn" onclick="filterTasks('failed')">FAILED</button>
            <button class="filter-btn" onclick="filterTasks('skipped')">SKIPPED</button>
        </div>
    </div>
    <div id="tasks">
''')

    # All tasks in unified list
    for task in tasks:
        board = task.get('board', 'Unknown')
        work_dir = task.get('work_dir', 'Unknown')
        status = task.get('status', 'unknown')
        duration = task.get('duration_seconds', 0)
        error_msg = task.get('error', None)
        firmware = task.get('firmware', None)

        # Load task config for commands
        task_config = load_task_config(output_dir, work_dir)
        commands_text = generate_commands_text(task_config, ic, linux_dev)

        # Commands box (show for all tasks)
        commands_box = ''
        if commands_text:
            commands_box = f'''
            <div class="task-commands-box">
                <div class="commands-header">BUILD COMMANDS</div>
                <pre class="commands-list">{escape_html(commands_text)}</pre>
            </div>'''

        # Build content based on status
        if status == 'success':
            # Firmware display box
            firmware_box = ''
            if firmware:
                firmware_box = f'''
            <div class="task-firmware-box">
                <span class="firmware-icon">◆</span>
                <span class="firmware-label">FIRMWARE</span>
                <span class="firmware-path">{escape_html(firmware)}</span>
            </div>'''

            # Load build.log for success tasks
            build_log = load_log_file(output_dir, work_dir, 'build.log')

            # View log button (only if log exists)
            view_log_btn = ''
            if build_log:
                highlighted_log = highlight_log_content(build_log)
                view_log_btn = f'''
            <div class="log-content-hidden">{highlighted_log}</div>
            <button class="view-log-btn" onclick="openLogModalFromBtn(this, 'BUILD LOG - {work_dir}')">VIEW BUILD LOG</button>'''

            html_parts.append(f'''
        <div class="task-card success">
            <div class="task-header" onclick="toggleTask(this)">
                <span class="board-name">{board}</span>
                <span class="configs">{work_dir}</span>
                <span class="task-status">SUCCESS</span>
                <span class="task-duration">{format_duration(duration)}</span>
                <span class="expand-icon">▶</span>
            </div>
            <div class="task-content">
                <div class="task-inner">
                    {commands_box}
                    {firmware_box}
                    {view_log_btn}
                </div>
            </div>
        </div>
''')

        elif status == 'failed':
            # Load error log
            error_log = load_log_file(output_dir, work_dir, 'error.log')
            error_content = error_log if error_log else (error_msg or 'Unknown error')

            # Highlight error content
            highlighted_error = highlight_log_content(error_content)

            # View error button
            view_error_btn = f'''
            <div class="log-content-hidden">{highlighted_error}</div>
            <button class="view-log-btn" onclick="openLogModalFromBtn(this, 'ERROR LOG - {work_dir}')">VIEW ERROR LOG</button>'''

            html_parts.append(f'''
        <div class="task-card failed">
            <div class="task-header" onclick="toggleTask(this)">
                <span class="board-name">{board}</span>
                <span class="configs">{work_dir}</span>
                <span class="task-status">FAILED</span>
                <span class="task-duration">{format_duration(duration)}</span>
                <span class="expand-icon">▶</span>
            </div>
            <div class="task-content">
                <div class="task-inner">
                    {commands_box}
                    {view_error_btn}
                </div>
            </div>
        </div>
''')

        elif status == 'interrupted':
            error_display = escape_html(error_msg or 'Build interrupted')
            html_parts.append(f'''
        <div class="task-card interrupted">
            <div class="task-header" onclick="toggleTask(this)">
                <span class="board-name">{board}</span>
                <span class="configs">{work_dir}</span>
                <span class="task-status">INTERRUPTED</span>
                <span class="task-duration">{format_duration(duration)}</span>
                <span class="expand-icon">▶</span>
            </div>
            <div class="task-content">
                <div class="task-inner">
                    {commands_box}
                    <div class="task-errors">
                        <div class="error-header">INTERRUPTED</div>
                        <pre class="error-text">{error_display}</pre>
                    </div>
                </div>
            </div>
        </div>
''')

        elif status == 'skipped':
            html_parts.append(f'''
        <div class="task-card skipped">
            <div class="task-header" onclick="toggleTask(this)">
                <span class="board-name">{board}</span>
                <span class="configs">{work_dir}</span>
                <span class="task-status">SKIPPED</span>
                <span class="task-duration">-</span>
                <span class="expand-icon">▶</span>
            </div>
            <div class="task-content">
                <div class="task-inner">
                    {commands_box}
                    <p style="color: var(--fg-muted);">Task was skipped due to black_lists configuration.</p>
                </div>
            </div>
        </div>
''')

    html_parts.append('''
    </div>
</section>
''')

    # Footer
    html_parts.append(f'''
<footer>
    <div class="footer-text">GENERATED: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | TINA SDK BUILD SYSTEM</div>
    <div class="footer-stats">TOTAL TASKS: {total} | OUTPUT DIR: {output_dir}</div>
</footer>

<script>
{js_content}
</script>
</div>
</body>
</html>
''')

    # Write HTML file
    report_path = os.path.join(output_dir, 'report.html')
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(''.join(html_parts))

    print(f"HTML report generated: {report_path}")
    return report_path


def main(output_dir=None):
    """Main entry point for report generation."""
    if output_dir is None:
        import glob
        base_dir = '.quick_build'
        if not os.path.exists(base_dir):
            print("No .quick_build directory found")
            return None

        session_dirs = glob.glob(os.path.join(base_dir, '*'))
        session_dirs = [d for d in session_dirs if os.path.isdir(d)]
        if not session_dirs:
            print("No build sessions found")
            return None

        session_dirs.sort(key=lambda x: os.path.getmtime(x), reverse=True)
        output_dir = session_dirs[0]
        print(f"Using latest session: {output_dir}")

    return generate_html_report(output_dir)


if __name__ == '__main__':
    import sys
    output_dir = sys.argv[1] if len(sys.argv) > 1 else None
    report_path = main(output_dir)
    if report_path:
        print(f"Report saved to: {report_path}")
    else:
        print("Failed to generate report")
        sys.exit(1)