from __future__ import annotations

import os
import re
import sys
import threading
import urllib.request
from pathlib import Path
from typing import Optional

import click
import yt_dlp
from rich.console import Console
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)
from rich.table import Table
from rich.text import Text
from rich import box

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


def _get_chapter_segments(
    info: dict,
    max_codes: int = MAX_TIMECODES,
    time_codes: Optional[list[tuple[str, str, str]]] = None,
) -> Optional[list[dict]]:
    """Return raw chapter dicts (with start_time/end_time/title) capped to max_codes.

    When the video has no native chapters, fall back to building segments from
    subtitle-derived time codes so that download still splits the clip into
    ranges like [tc1:tc2], [tc2:tc3], ..., [tcN:end].
    """
    chapters = info.get("chapters")
    if chapters:
        return chapters[:max_codes]

    if not time_codes:
        return None

    duration = info.get("duration")
    starts: list[int] = []
    for ts_str, _name, _url in time_codes[:max_codes]:
        h, m, s = (int(x) for x in ts_str.split(":"))
        starts.append(h * 3600 + m * 60 + s)

    if not starts:
        return None

    synthesized: list[dict] = []
    for i, start in enumerate(starts, start=1):
        seg: dict = {"start_time": start, "title": f"Timecode {i}"}
        if i < len(starts):
            seg["end_time"] = starts[i]
        elif duration:
            seg["end_time"] = int(duration)
        synthesized.append(seg)
    return synthesized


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


def parse_selection(spec: str, total: int) -> list[int]:
    """Parse a selection spec like "1,2,5-7,10" into a sorted, de-duplicated
    list of 1-based indices.

    - Items may be a single number (``5``) or a closed range (``5-7``).
    - Whitespace is ignored.
    - Out-of-range indices (both above ``total`` and below 1) raise ``ValueError``
      so the caller can surface a clear CLI error before any download starts.

    Examples:
        >>> parse_selection("1,2,5-7,10", 10)
        [1, 2, 5, 6, 7, 10]
        >>> parse_selection("3-3", 5)
        [3]
    """
    if total <= 0:
        raise ValueError("No time codes available to select from.")
    if spec is None or not spec.strip():
        raise ValueError("Selection is empty.")

    out: list[int] = []
    seen: set[int] = set()
    token_pattern = re.compile(r"^\s*(\d+)(?:\s*-\s*(\d+))?\s*$")
    for raw_token in spec.split(","):
        token = raw_token.strip()
        if not token:
            raise ValueError(f"Empty token in selection: {spec!r}")
        m = token_pattern.match(token)
        if not m:
            raise ValueError(
                f"Invalid selection token {token!r} in {spec!r}; "
                "expected a number or a range like '5-7'."
            )
        start_s, end_s = m.group(1), m.group(2)
        start = int(start_s)
        end = int(end_s) if end_s is not None else start
        if end < start:
            start, end = end, start
        for n in range(start, end + 1):
            if n < 1 or n > total:
                raise ValueError(
                    f"Selection index {n} is out of range (1..{total})."
                )
            if n not in seen:
                seen.add(n)
                out.append(n)
    if not out:
        raise ValueError("Selection resolved to no items.")
    out.sort()
    return out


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


def _ensure_download_dir(path: Optional[str]) -> Path:
    if not path:
        path = os.getcwd()
    target = Path(path).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


def _build_ydl_options(
    *,
    outtmpl: str,
    download_type: str,
    fmt: str,
    quality: str,
    quiet: bool = True,
    download_ranges: Optional[object] = None,
) -> dict:
    opts: dict = {
        "outtmpl": outtmpl,
        "noprogress": True,
        "quiet": quiet,
        "no_warnings": quiet,
        "noplaylist": True,
    }
    if download_type == "audio":
        opts.update(
            {
                "format": "bestaudio/best",
                "postprocessors": [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": fmt,
                        "preferredquality": quality,
                    }
                ],
            }
        )
    else:
        # video: merge best video + best audio into a single container
        height = quality
        opts.update(
            {
                "format": (
                    f"bv*[height<={height}]+ba/b[height<={height}]"
                    f" / bv*[height<={height}]+bestaudio"
                    f" / best"
                ),
                "merge_output_format": fmt,
            }
        )
    if download_ranges is not None:
        opts["download_ranges"] = download_ranges
    return opts


def _progress_hook_for(progress: Progress, task_id):
    def hook(d: dict) -> None:
        # The task may have been removed (e.g. between chapters or after the
        # yt-dlp context manager returned while the ffmpeg post-processor is
        # still emitting its final progress event). Guard against that.
        # NOTE: progress.tasks is a *list* of currently active tasks, not
        # indexed by task_id — the list index is a positional slot, not the
        # numeric id. After a remove_task the next add_task reuses higher ids
        # starting from list position 0, so progress.tasks[task_id] would
        # raise IndexError. The correct lookup is the underlying _tasks dict.
        task = progress._tasks.get(task_id)
        if task is None:
            return
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            if total:
                progress.update(task_id, total=total, completed=done)
            else:
                # No total known yet (DASH/HLS, or download_ranges where the
                # byte range length isn't reported up front). Still advance
                # the counter so the bar moves; Rich keeps it indeterminate.
                progress.update(task_id, completed=done)
        elif status == "finished":
            total = task.total
            if total:
                progress.update(task_id, completed=total)
            else:
                # Final byte count without a known total — close out at 1 so
                # the bar reaches 100% (Rich treats None-total + completed=1
                # as indeterminate but finished, which is the best we can do
                # without a total).
                progress.update(task_id, completed=task.completed or 1)
    return hook


def _part_path_for(outtmpl: str, download_dir: Path) -> Path:
    """Return a glob pattern matching the .part file yt-dlp will write.

    yt-dlp first substitutes template fields like ``%(ext)s`` before
    constructing the .part path, so the literal ``outtmpl + ".part"``
    would never exist. We strip the ``%(ext)s`` placeholder and emit a
    glob pattern of the form ``<stem>.*.part`` so the poller can find
    the file regardless of which extension yt-dlp resolves.
    """
    stem = Path(outtmpl).name.replace("%(ext)s", "*")
    return Path(download_dir) / (stem + ".part")


def _part_size_poller(
    *,
    progress: Progress,
    task_id: object,
    part_glob: Path,
    stop: "threading.Event",
    interval: float = 0.25,
) -> "threading.Thread":
    """Background thread that updates Rich task `completed` from .part size.

    yt-dlp's progress_hooks don't fire during the ffmpeg-pipe path used
    for download_ranges (HLS/DASH/time-range slicing) — they only emit a
    single `finished` event at the end. To show live progress we poll the
    .part file that ffmpeg writes to in real time.
    """

    def run() -> None:
        last_size = 0
        while not stop.is_set():
            matches = list(part_glob.parent.glob(part_glob.name))
            size = 0
            for p in matches:
                try:
                    size += p.stat().st_size
                except OSError:
                    pass
            if size != last_size:
                last_size = size
                try:
                    progress.update(task_id, completed=size)
                except Exception:
                    return
            stop.wait(interval)

    t = threading.Thread(target=run, name=f"yte-progress-poll-{task_id}", daemon=True)
    t.start()
    return t


def _download_segments(
    *,
    url: str,
    title: str,
    chapters: Optional[list[dict]],
    download_dir: Path,
    download_type: str,
    fmt: str,
    quality: str,
) -> list[Path]:
    """Download the video, optionally split by chapter ranges. Returns saved files."""
    safe_title = _sanitize_filename(title)
    ext = fmt

    # Always disable yt-dlp's own console output — Rich drives the UI
    with Progress(
        SpinnerColumn(),
        TextColumn("[bold cyan]{task.description}"),
        BarColumn(bar_width=None),
        DownloadColumn(),
        TransferSpeedColumn(),
        TimeRemainingColumn(),
        console=console,
        transient=False,
    ) as progress:
        saved: list[Path] = []
        failures = 0

        def _on_failure(message: str) -> None:
            nonlocal failures
            failures += 1
            stderr_console.print(f"[bold red]{message}[/bold red]")

        if not chapters:
            # Single file = full clip
            outtmpl = str(download_dir / f"{safe_title}.{ext}")
            # Indeterminate bar: the final mp3 size depends on ffmpeg's
            # re-encode, which we don't know up front. The .part poller
            # updates `completed` so the byte counter grows in real time.
            task = progress.add_task("Downloading full clip", total=None)
            opts = _build_ydl_options(
                outtmpl=outtmpl,
                download_type=download_type,
                fmt=fmt,
                quality=quality,
                quiet=True,
            )
            opts["progress_hooks"] = [_progress_hook_for(progress, task)]
            stop = threading.Event()
            poller = _part_size_poller(
                progress=progress,
                task_id=task,
                part_glob=_part_path_for(outtmpl, download_dir),
                stop=stop,
            )
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])
            except Exception as exc:
                _on_failure(f"Download failed: {exc}")
                if saved:
                    console.print(
                        f"\n[bold green]Saved {len(saved)} file(s) to[/bold green] "
                        f"[bold]{download_dir}[/bold]"
                    )
                    for f in saved:
                        console.print(f"  • {f.name}")
                else:
                    stderr_console.print("[yellow]No files were saved.[/yellow]")
                raise click.exceptions.Exit(code=1)
            finally:
                stop.set()
                poller.join(timeout=1.0)

            final = _resolve_saved_file(outtmpl, download_type)
            if final:
                try:
                    progress.update(task, completed=final.stat().st_size)
                except Exception:
                    pass
                saved.append(final)
            return saved

        # Split by chapters
        for idx, ch in enumerate(chapters, start=1):
            start = int(ch.get("start_time") or 0)
            end = ch.get("end_time")
            end_int = int(end) if end is not None else None
            raw_name = (ch.get("title") or "").strip()
            if raw_name:
                seg_name = _sanitize_filename(raw_name)
            else:
                seg_name = f"Chapter_{idx:02d}"
            filename_stem = f"{safe_title}-{seg_name}"
            outtmpl = str(download_dir / f"{filename_stem}.%(ext)s")

            desc = f"[{idx}/{len(chapters)}] {seg_name}"
            # Indeterminate bar: the final mp3 size depends on ffmpeg's
            # re-encode, which we can't predict from the source format's
            # size accurately enough to be useful. The .part poller
            # updates `completed` so the byte counter grows in real time.
            task = progress.add_task(desc, total=None)

            # Build a yt-dlp download_ranges callback for this single chapter.
            # YouTube's &t=start,end URL form is only honored by the embedded
            # player — yt-dlp needs an explicit download_ranges callback to
            # request the right byte range from the server.
            section = {"start_time": start}
            if end_int is not None and end_int > start:
                section["end_time"] = end_int

            def make_ranges(section: dict):
                def download_ranges(_info_dict, _ydl):
                    return [section]
                return download_ranges

            opts = _build_ydl_options(
                outtmpl=outtmpl,
                download_type=download_type,
                fmt=fmt,
                quality=quality,
                quiet=True,
                download_ranges=make_ranges(section),
            )

            opts["progress_hooks"] = [_progress_hook_for(progress, task)]
            stop = threading.Event()
            poller = _part_size_poller(
                progress=progress,
                task_id=task,
                part_glob=_part_path_for(outtmpl, download_dir),
                stop=stop,
            )
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])
            except Exception as exc:
                _on_failure(f"Segment {idx} failed: {exc}")
                progress.remove_task(task)
                continue
            finally:
                stop.set()
                poller.join(timeout=1.0)

            final = _resolve_saved_file(
                str(download_dir / filename_stem), download_type
            )
            if final:
                try:
                    progress.update(task, completed=final.stat().st_size)
                except Exception:
                    pass
                saved.append(final)
            progress.remove_task(task)
        if failures:
            raise click.exceptions.Exit(code=1)
        return saved


def _humanize_bytes(n: int) -> str:
    """Render a byte count as a short, human-readable string (binary units)."""
    size = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024.0:
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} PiB"


def _resolve_saved_file(stem_or_path: str, download_type: str) -> Optional[Path]:
    """Find the actual file yt-dlp/ffmpeg produced.

    Accepts either a full path with extension or a stem; checks a small
    set of likely extensions based on download_type.
    """
    p = Path(stem_or_path)
    if p.is_file():
        return p
    # Likely extensions per type
    if download_type == "audio":
        exts = [p.suffix.lstrip("."), "mp3", "m4a", "opus", "wav", "aac", "flac"]
    else:
        exts = [p.suffix.lstrip("."), "mp4", "mkv", "webm", "mov"]
    seen: set[str] = set()
    for ext in exts:
        if not ext:
            continue
        if ext in seen:
            continue
        seen.add(ext)
        cand = p.with_suffix("." + ext)
        if cand.is_file():
            return cand
    # final fallback: glob the directory
    parent = p.parent
    prefix = p.name
    matches = sorted(parent.glob(prefix + ".*"))
    return matches[0] if matches else None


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
@click.option(
    "--download/--no-download",
    "do_download",
    default=False,
    help="Download the video split by time codes (default: no download).",
)
@click.option(
    "--download-dir",
    "download_dir",
    type=click.Path(file_okay=False),
    default=None,
    help="Directory to save downloads into (created if missing).",
)
@click.option(
    "--download-type",
    "download_type",
    type=click.Choice(["audio", "video"], case_sensitive=False),
    default="video",
    show_default=True,
    help="Download only the audio track or the full video.",
)
@click.option(
    "--audio-format",
    "audio_format",
    type=click.Choice(["mp3", "m4a", "opus", "wav", "flac"], case_sensitive=False),
    default=DEFAULT_AUDIO_FORMAT,
    show_default=True,
    help="Audio container/codec (used with --download-type audio).",
)
@click.option(
    "--audio-quality",
    "audio_quality",
    default=DEFAULT_AUDIO_QUALITY,
    show_default=True,
    help="Audio bitrate in kbps (used with --download-type audio).",
)
@click.option(
    "--video-format",
    "video_format",
    type=click.Choice(["mp4", "mkv", "webm"], case_sensitive=False),
    default=DEFAULT_VIDEO_FORMAT,
    show_default=True,
    help="Video container (used with --download-type video).",
)
@click.option(
    "--video-quality",
    "video_quality",
    default=DEFAULT_VIDEO_QUALITY,
    show_default=True,
    help="Max video height in pixels (e.g. 360, 480, 720, 1080).",
)
@click.option(
    "--download-list",
    "download_list",
    default=None,
    metavar="SPEC",
    help=(
        "Select which time-code segments to download. SPEC is a list of "
        "1-based indices as printed by `yte timecodes`, e.g. '1,2,5-7,10' "
        "(commas separate items, '-' denotes a closed range). "
        "Only takes effect together with --download."
    ),
)
def timecodes(
    url: str,
    output: Optional[str],
    fmt: str,
    do_download: bool,
    download_dir: Optional[str],
    download_type: str,
    audio_format: str,
    audio_quality: str,
    video_format: str,
    video_quality: str,
    download_list: Optional[str],
) -> None:
    """Extract only the time codes for a YouTube video."""
    try:
        info_dict = fetch_info(url)
    except Exception as exc:
        stderr_console.print(f"[bold red]Error:[/bold red] {exc}")
        raise click.exceptions.Exit(code=1)

    webpage_url = info_dict.get("webpage_url", url)
    rows = extract_time_codes(info_dict, webpage_url) or []
    chapters = _get_chapter_segments(info_dict, time_codes=rows)

    selected_indices: Optional[list[int]] = None
    if download_list is not None:
        if not rows:
            raise click.UsageError(
                "--download-list was provided but the video has no time codes."
            )
        try:
            selected_indices = parse_selection(download_list, len(rows))
        except ValueError as exc:
            raise click.UsageError(f"Invalid --download-list: {exc}")

    if not rows:
        click.echo("No time codes available.", err=True)
    else:
        text = _format_timecodes(rows, fmt) + "\n"
        if output:
            with open(output, "w", encoding="utf-8") as f:
                f.write(text)
            console.print(
                f"[green]Saved[/green] {len(rows)} time codes to [bold]{output}[/bold]"
            )
        else:
            click.echo(text, nl=False)

    if not do_download:
        return

    if download_list is not None and selected_indices is not None:
        if chapters:
            chapters = [chapters[i - 1] for i in selected_indices]
        else:
            chapters = None

    target_dir = _ensure_download_dir(download_dir)
    title = info_dict.get("title") or "untitled"
    if download_type == "audio":
        out_fmt = audio_format.lower()
        quality = audio_quality
    else:
        out_fmt = video_format.lower()
        quality = video_quality

    # If a list was requested but the video has no chapters/time codes at all
    # (so `chapters` is None and `selected_indices` is also None), there's
    # nothing selective to do — fall through to the single-clip download below.
    if download_list is not None and chapters is None and rows:
        # No chapter segments to pick from; refuse rather than silently
        # downloading the whole clip.
        raise click.UsageError(
            "--download-list was provided but the video has no time codes to select from."
        )

    try:
        saved = _download_segments(
            url=webpage_url,
            title=title,
            chapters=chapters,
            download_dir=target_dir,
            download_type=download_type,
            fmt=out_fmt,
            quality=quality,
        )
    except click.exceptions.Exit:
        raise
    except Exception as exc:
        stderr_console.print(f"[bold red]Download failed:[/bold red] {exc}")
        raise click.exceptions.Exit(code=1)

    if saved:
        console.print(
            f"\n[bold green]Saved {len(saved)} file(s) to[/bold green] "
            f"[bold]{target_dir}[/bold]"
        )
        for f in saved:
            try:
                size_bytes = f.stat().st_size
            except OSError:
                size_bytes = None
            size_str = (
                _humanize_bytes(size_bytes) if size_bytes is not None else "unknown"
            )
            console.print(f"  • {f.name}  [dim](on disk: {size_str})[/dim]")
    else:
        stderr_console.print("[yellow]No files were saved.[/yellow]")


if __name__ == "__main__":
    cli()
