#!/usr/bin/env python3
# Copyright (c) 2019-2025 Allwinner Technology Co., Ltd. ALL rights reserved.
#
# Author: Yuanjing Zhang <zhangyuanjing@allwinnertech.com>
#
# Display Module - Build Progress Display with Fixed-height Scrolling

import os
import sys


def get_terminal_width():
    """Get terminal width, handling cases where stdout is piped.

    When running in subprocess with piped stdout, os.get_terminal_size()
    fails. We need to get the actual terminal size from /dev/tty.
    """
    try:
        # Try normal method first
        return os.get_terminal_size().columns
    except:
        pass

    try:
        # Try from stderr (might still be connected to terminal)
        return os.get_terminal_size(sys.stderr.fileno()).columns
    except:
        pass

    try:
        # Try opening /dev/tty directly
        with open('/dev/tty', 'r') as tty:
            return os.get_terminal_size(tty.fileno()).columns
    except:
        pass

    # Fallback default
    return 80


class BuildProgressDisplay:
    """
    Fixed-height scrolling output display.

    Occupies fixed N lines at bottom of terminal, scrolling to show latest output.
    Similar to ninja's build output style.
    """

    def __init__(self, max_lines=10):
        self.max_lines = max_lines
        self.lines = []
        self.is_initialized = False
        # Get terminal width using robust method
        self.term_width = get_terminal_width()

    def _truncate_line(self, line):
        """Truncate line to fit terminal width.

        Note: ANSI color codes are not counted in visual width,
        but we use character count as approximation.
        """
        # Reserve space for potential ANSI codes and safety margin
        max_len = self.term_width - 8
        if max_len < 40:
            max_len = 40  # Minimum readable width

        if len(line) > max_len:
            # Truncate from middle to preserve both start and end info
            # For build logs, usually the start has action, end has file path
            half = max_len // 2
            return line[:half-2] + '...' + line[-(half-1):]
        return line

    def _init_display(self):
        """Initialize display area - show separator and reserve N empty lines."""
        # Use terminal width for separator (full line)
        separator_width = max(self.term_width - 1, 50)  # At least 50 chars
        separator = f"\033[33m{'─' * separator_width}\033[0m"
        print(separator)
        for _ in range(self.max_lines):
            sys.stdout.write('\n')
        sys.stdout.flush()
        self.is_initialized = True

    def update(self, line):
        """Update display with new line."""
        line = line.rstrip('\n')
        if not line:
            return

        line = self._truncate_line(line)

        if not self.is_initialized:
            self._init_display()

        self.lines.append(line)
        if len(self.lines) > self.max_lines:
            self.lines.pop(0)

        self._refresh()

    def _refresh(self):
        """Redraw the scrolling area."""
        # Move cursor up N lines (to start of content area, after separator)
        sys.stdout.write(f'\033[{self.max_lines}A')  # Move up N lines

        # Redraw each line
        for i in range(self.max_lines):
            sys.stdout.write('\033[K')  # Clear line
            if i < len(self.lines):
                if i == len(self.lines) - 1:
                    sys.stdout.write(f'\033[36m{self.lines[i]}\033[0m\n')  # Cyan for newest
                else:
                    sys.stdout.write(f'{self.lines[i]}\n')
            else:
                sys.stdout.write('\n')  # Empty line

        sys.stdout.flush()

    def finish(self):
        """Clear the display area and separator when done."""
        if self.is_initialized:
            # Clear all lines by overwriting with empty lines
            # Move to separator line position (N+1 lines up)
            sys.stdout.write(f'\033[{self.max_lines + 1}A')  # Move up
            sys.stdout.write('\033[K')  # Clear separator line

            # Clear each content line by moving down and clearing
            for _ in range(self.max_lines):
                sys.stdout.write('\n')  # Move down one line
                sys.stdout.write('\033[K')  # Clear the line

            # Move cursor back up to where separator was (so next print starts there)
            sys.stdout.write(f'\033[{self.max_lines}A')  # Move up N lines
            sys.stdout.flush()
            self.is_initialized = False