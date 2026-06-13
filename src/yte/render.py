"""Build Rich renderers for the ``info`` and ``timecodes`` CLI commands."""

from __future__ import annotations

from typing import Optional

from rich import box
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from yte.console import console, format_duration


def render_timecodes_table(rows: list[tuple[str, str, str]], title: str) -> Table:
    table = Table(
        title=title,
        title_style="bold cyan",
        box=box.ROUNDED,
        header_style="bold magenta",
        show_lines=False,
        pad_edge=False,
    )
    table.add_column("#", style="dim", justify="right", no_wrap=True)
    table.add_column("Time", style="bold green", no_wrap=True)
    table.add_column("Section", style="white")
    table.add_column("URL", style="blue", overflow="fold")

    for idx, (ts, name, url) in enumerate(rows, start=1):
        table.add_row(str(idx), ts, name, url)
    return table


def render_info(
    info: dict,
    time_codes: Optional[list[tuple[str, str, str]]],
    *,
    show_url: bool = True,
    show_titles: bool = True,
    source: str,
) -> None:
    title = info.get("title", "Unknown")
    video_url = info.get("webpage_url") or info.get("original_url") or ""
    duration = format_duration(info.get("duration"))

    if show_titles:
        console.print(Panel.fit(f"[bold white]{title}[/bold white]", border_style="cyan"))

    grid_table = Table(box=box.SIMPLE, show_header=False, pad_edge=False)
    grid_table.add_column(style="bold magenta", no_wrap=True)
    grid_table.add_column(style="white")
    grid_table.add_row("Duration", f"[green]{duration}[/green]")
    if show_url and video_url:
        grid_table.add_row("URL", f"[blue]{video_url}[/blue]")
    grid_table.add_row("Source", f"[dim]{source}[/dim]")

    console.print(grid_table)

    if time_codes:
        console.print(
            render_timecodes_table(
                time_codes, f"Time codes ({len(time_codes)})"
            )
        )
    else:
        console.print(
            Text("No time codes available.", style="italic dim")
        )
