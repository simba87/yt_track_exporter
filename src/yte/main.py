from __future__ import annotations

import re
import urllib.request
from typing import Optional

import click
import yt_dlp
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

console = Console()
stderr_console = Console(stderr=True)

MAX_TIMECODES = 20


def format_duration(seconds: Optional[float]) -> str:
    if seconds is None:
        return "Unknown"
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def extract_time_codes(info: dict, base_url: str) -> Optional[list[tuple[str, str, str]]]:
    chapters = info.get("chapters")
    if chapters:
        result: list[tuple[str, str, str]] = []
        for ch in chapters[:MAX_TIMECODES]:
            ts = format_duration(int(ch["start_time"]))
            name = ch.get("title") or "Timecode"
            url = f"{base_url}&t={int(ch['start_time'])}s"
            result.append((ts, name, url))
        return result

    subtitles = info.get("subtitles") or info.get("automatic_captions") or {}
    if not subtitles:
        return None

    ydl_opts = {
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitlesformat": "vtt",
        "quiet": True,
        "no_warnings": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info_dict = ydl.extract_info(info["webpage_url"], download=False)
            subtitles = (
                info_dict.get("subtitles") or info_dict.get("automatic_captions") or {}
            )
            if not subtitles:
                return None

            caption = next(iter(subtitles.values()))
            if not caption:
                return None

            timestamp_pattern = re.compile(r"(\d{2}):(\d{2}):(\d{2})\.000")
            time_codes: list[int] = []

            for fmt in caption:
                if fmt.get("ext") != "vtt":
                    continue
                with urllib.request.urlopen(fmt["url"]) as response:
                    vtt_content = response.read().decode("utf-8")
                    for match in timestamp_pattern.finditer(vtt_content):
                        h, m, s = match.groups()
                        total_seconds = int(h) * 3600 + int(m) * 60 + int(s)
                        if total_seconds > 0:
                            time_codes.append(total_seconds)

            if not time_codes:
                return None

            unique_times = sorted(set(time_codes))[:MAX_TIMECODES]
            return [
                (format_duration(t), "Timecode", f"{base_url}&t={t}s")
                for t in unique_times
            ]
    except Exception:
        return None


def fetch_info(url: str) -> dict:
    ydl_opts = {
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        if info is None:
            raise click.UsageError("Could not extract video information")
        return info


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


@click.group(invoke_without_command=False, context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(package_name="yte", prog_name="yte")
def cli() -> None:
    """Extract YouTube video information (title, duration, time codes)."""


@cli.command()
@click.argument("url")
@click.option(
    "--max",
    "max_codes",
    default=MAX_TIMECODES,
    show_default=True,
    type=click.IntRange(min=1, max=100),
    help="Maximum number of time codes to display.",
)
@click.option(
    "--url/--no-url",
    "show_url",
    default=True,
    help="Show or hide the video URL in the output.",
)
def info(url: str, max_codes: int, show_url: bool) -> None:
    """Show title, duration, and time codes for a YouTube video."""
    try:
        info_dict = fetch_info(url)
    except Exception as exc:
        stderr_console.print(f"[bold red]Error:[/bold red] {exc}")
        raise click.exceptions.Exit(code=1)

    time_codes = extract_time_codes(info_dict, info_dict.get("webpage_url", url))
    if time_codes and max_codes < len(time_codes):
        time_codes = time_codes[:max_codes]

    render_info(
        info_dict,
        time_codes,
        show_url=show_url,
        source="chapters" if info_dict.get("chapters") else "subtitles",
    )


@cli.command()
@click.argument("url")
@click.option(
    "-o",
    "--output",
    type=click.Path(dir_okay=False, writable=True),
    help="Write time codes to a file instead of stdout.",
)
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["plain", "csv", "md"], case_sensitive=False),
    default="plain",
    show_default=True,
    help="Output format.",
)
def timecodes(url: str, output: Optional[str], fmt: str) -> None:
    """Extract only the time codes for a YouTube video."""
    try:
        info_dict = fetch_info(url)
    except Exception as exc:
        stderr_console.print(f"[bold red]Error:[/bold red] {exc}")
        raise click.exceptions.Exit(code=1)

    rows = extract_time_codes(info_dict, info_dict.get("webpage_url", url)) or []

    if not rows:
        click.echo("No time codes available.", err=True)
        return

    if fmt == "plain":
        lines = [f"{ts}  {name}  {tc_url}" for ts, name, tc_url in rows]
    elif fmt == "csv":
        lines = ["time,name,url"] + [
            f"{ts},{name},{tc_url}" for ts, name, tc_url in rows
        ]
    else:
        lines = ["| # | Time | Section | URL |", "|---|------|---------|-----|"]
        for i, (ts, name, tc_url) in enumerate(rows, start=1):
            lines.append(f"| {i} | {ts} | {name} | {tc_url} |")

    text = "\n".join(lines) + "\n"
    if output:
        with open(output, "w", encoding="utf-8") as f:
            f.write(text)
        console.print(f"[green]Saved[/green] {len(rows)} time codes to [bold]{output}[/bold]")
    else:
        click.echo(text, nl=False)


if __name__ == "__main__":
    cli()
