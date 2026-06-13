"""Shared console singletons, format constants, and ``format_duration``.

Both ``console`` (stdout) and ``stderr_console`` are created with
``force_terminal=True, force_interactive=True`` so Rich output renders
correctly even when stdout/stderr are piped.
"""

from __future__ import annotations

from typing import Optional

from rich.console import Console

console = Console(force_terminal=True, force_interactive=True)
stderr_console = Console(stderr=True, force_terminal=True, force_interactive=True)

MAX_TIMECODES = 20

DEFAULT_AUDIO_FORMAT = "mp3"
DEFAULT_AUDIO_QUALITY = "192"
DEFAULT_VIDEO_FORMAT = "mp4"
DEFAULT_VIDEO_QUALITY = "720"


def format_duration(seconds: Optional[float]) -> str:
    if seconds is None:
        return "Unknown"
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"
