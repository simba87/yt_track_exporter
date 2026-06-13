"""Small string and number formatting helpers used by the CLI.

Pure functions with no I/O — safe to import anywhere.
"""

from __future__ import annotations

import re


def _sanitize_filename(name: str, max_len: int = 80) -> str:
    """Make a string safe to use as a file name on Windows/macOS/Linux."""
    name = name.strip() or "untitled"
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = re.sub(r"\s+", " ", name)
    name = name.rstrip(" .")
    if not name:
        name = "untitled"
    if len(name) > max_len:
        name = name[:max_len].rstrip(" .")
    return name


def _humanize_bytes(n: int) -> str:
    """Render a byte count as a short, human-readable string (binary units)."""
    size = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024.0:
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} PiB"


def _format_timecodes(
    rows: list[tuple[str, str, str]], fmt: str
) -> str:
    indexed = [(i, ts, name, tc_url) for i, (ts, name, tc_url) in enumerate(rows, start=1)]
    if fmt == "plain":
        return "\n".join(f"{i:>3}  {ts}  {name}  {tc_url}" for i, ts, name, tc_url in indexed)
    if fmt == "csv":
        lines = ["#,time,name,url"] + [
            f"{i},{ts},{name},{tc_url}" for i, ts, name, tc_url in indexed
        ]
        return "\n".join(lines)
    lines = ["| # | Time | Section | URL |", "|---|------|---------|-----|"]
    for i, ts, name, tc_url in indexed:
        lines.append(f"| {i} | {ts} | {name} | {tc_url} |")
    return "\n".join(lines)
