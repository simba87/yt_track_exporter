"""Click CLI surface: ``info`` and ``timecodes`` commands.

A single :func:`handle_errors` decorator is applied to every command to
turn the typed exceptions raised by submodules into formatted CLI output
and a non-zero exit code. ``click.UsageError`` / ``ClickException`` are
deliberately not caught — they propagate so Click's own formatting and
exit codes are preserved.
"""

from __future__ import annotations

import functools
import os
from pathlib import Path
from typing import Callable, Optional

import click

from yte.console import (
    DEFAULT_AUDIO_FORMAT,
    DEFAULT_AUDIO_QUALITY,
    DEFAULT_VIDEO_FORMAT,
    DEFAULT_VIDEO_QUALITY,
    MAX_TIMECODES,
    console,
    stderr_console,
)
from yte.download.segments import _download_segments
from yte.errors import DownloadError, NoTimeCodesError, YtDlpError
from yte.formatting import _format_timecodes, _humanize_bytes
from yte.info import _get_chapter_segments, extract_time_codes, fetch_info
from yte.render import render_info
from yte.selection import parse_selection


def handle_errors(func: Callable) -> Callable:
    """Decorator: map typed exceptions to formatted CLI output + exit code 1.

    :class:`click.UsageError` / :class:`click.ClickException` are NOT caught
    here; they propagate untouched so Click's own formatting applies.
    """

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except DownloadError as exc:
            if exc.partial_saved:
                console.print(
                    f"\n[bold green]Saved {len(exc.partial_saved)} file(s) to[/bold green] "
                    f"[bold]{exc.partial_saved[0].parent}[/bold]"
                )
                for f in exc.partial_saved:
                    console.print(f"  • {f.name}")
            else:
                stderr_console.print("[yellow]No files were saved.[/yellow]")
            if exc.failures > 1:
                stderr_console.print(
                    f"[bold red]{exc.failures} segments failed.[/bold red]"
                )
            raise click.exceptions.Exit(code=1)
        except (YtDlpError, NoTimeCodesError) as exc:
            stderr_console.print(f"[bold red]Error:[/bold red] {exc}")
            raise click.exceptions.Exit(code=1)
        except Exception as exc:
            stderr_console.print(f"[bold red]Error:[/bold red] {exc}")
            raise click.exceptions.Exit(code=1)

    return wrapper


@click.group(invoke_without_command=False, context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(package_name="yte", prog_name="yte")
def cli() -> None:
    """Extract YouTube video information (title, duration, time codes)."""


@cli.command()
@click.argument("urls", nargs=-1, required=True)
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
@handle_errors
def info(urls: tuple[str, ...], max_codes: int, show_url: bool) -> None:
    """Show title, duration, and time codes for a YouTube video.

    Accepts one or more URLs. Multiple URLs may be passed as separate
    arguments or as a single comma-separated value:

        yte info URL1 URL2
        yte info "URL1,URL2"
    """
    url_list = _split_urls(urls)
    for i, total, url in _iter_urls(urls):
        info_dict = fetch_info(url)

        time_codes = extract_time_codes(info_dict, info_dict.get("webpage_url", url))
        if time_codes and max_codes < len(time_codes):
            time_codes = time_codes[:max_codes]

        render_info(
            info_dict,
            time_codes,
            show_url=show_url,
            source="chapters" if info_dict.get("chapters") else "subtitles",
        )


def _ensure_download_dir(path: Optional[str]) -> Path:
    if not path:
        path = os.getcwd()
    target = Path(path).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


def _split_urls(urls: tuple[str, ...]) -> list[str]:
    """Flatten CLI URL arguments, splitting any comma-separated values.

    Each argument may itself contain several URLs joined by commas
    (e.g. ``"https://a, https://b"``). Whitespace around the commas is
    tolerated. Empty entries are dropped.
    """
    out: list[str] = []
    for raw in urls:
        for piece in raw.split(","):
            item = piece.strip()
            if item:
                out.append(item)
    return out


def _iter_urls(urls: tuple[str, ...]):
    """Yield ``(index, total, url)`` for each URL, printing a per-URL rule.

    Centralizes the multi-URL iteration header so ``info`` and ``timecodes``
    cannot drift apart in label format or behavior. With a single URL the
    header is suppressed to keep the default output identical to the
    pre-multi-URL behavior.
    """
    url_list = _split_urls(urls)
    total = len(url_list)
    for i, url in enumerate(url_list, start=1):
        if total > 1:
            console.rule(f"[bold cyan]({i}/{total}) {url}[/bold cyan]")
        yield i, total, url


def _numbered_output_path(path: str, index: int, total: int) -> str:
    """Return a per-URL output path when multiple URLs are being processed.

    With a single URL the original ``path`` is returned unchanged. With
    multiple URLs an ``_N`` suffix is inserted before the file's extension
    (e.g. ``times.csv`` -> ``times_1.csv``, ``times_2.csv``).
    """
    if total <= 1:
        return path
    p = Path(path)
    suffix = "".join(p.suffixes)
    stem = p.name[: -len(suffix)] if suffix else p.name
    return str(p.with_name(f"{stem}_{index}{suffix}"))


@cli.command()
@click.argument("urls", nargs=-1, required=True)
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
@click.option(
    "--parallel",
    "-j",
    "parallel",
    default=None,
    type=click.IntRange(min=1),
    help=(
        "Maximum number of segments to download concurrently when the "
        "video is split into chapters. Defaults to a safe value based on "
        "CPU count. 1 forces sequential downloads."
    ),
)
@click.option(
    "--concurrent-fragments",
    "concurrent_fragments",
    default=None,
    type=click.IntRange(min=1),
    help=(
        "Number of HLS/DASH transport-stream fragments to download in "
        "parallel within a single segment (forwarded to yt-dlp's "
        "concurrent_fragment_downloads). Multiplies the per-segment "
        "chunk parallelism on top of --parallel. Only effective for "
        "manifest-based sources."
    ),
)
@handle_errors
def timecodes(
    urls: tuple[str, ...],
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
    parallel: Optional[int],
    concurrent_fragments: Optional[int],
) -> None:
    """Extract only the time codes for a YouTube video.

    Accepts one or more URLs. Multiple URLs may be passed as separate
    arguments or as a single comma-separated value:

        yte timecodes URL1 URL2
        yte timecodes "URL1,URL2"
    """
    url_list = _split_urls(urls)
    for i, total, url in _iter_urls(urls):
        _process_single_timecodes(
            url=url,
            url_index=i,
            url_total=total,
            output=output,
            fmt=fmt,
            do_download=do_download,
            download_dir=download_dir,
            download_type=download_type,
            audio_format=audio_format,
            audio_quality=audio_quality,
            video_format=video_format,
            video_quality=video_quality,
            download_list=download_list,
            parallel=parallel,
            concurrent_fragments=concurrent_fragments,
        )


def _process_single_timecodes(
    *,
    url: str,
    url_index: int,
    url_total: int,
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
    parallel: Optional[int],
    concurrent_fragments: Optional[int],
) -> None:
    info_dict = fetch_info(url)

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
            if url_total > 1:
                # In multi-URL mode, the SPEC is interpreted as a global
                # list of segment indices. Indices that fall outside this
                # video's range are skipped with a warning so one short
                # video does not abort the rest of the batch.
                requested = parse_selection(download_list, 10_000)
                valid = [i for i in requested if 1 <= i <= len(rows)]
                missing = [i for i in requested if i < 1 or i > len(rows)]
                if missing:
                    label = (
                        "Segment"
                        if len(missing) == 1
                        else "Segments"
                    )
                    stderr_console.print(
                        f"[yellow]{label} {','.join(str(i) for i in missing)} "
                        f"skipped for {url}: video has only {len(rows)} "
                        f"time code(s).[/yellow]"
                    )
                selected_indices = valid
                if not selected_indices:
                    raise click.UsageError(
                        f"--download-list {download_list!r} matches no segments "
                        f"in {url} (video has {len(rows)} time code(s))."
                    )
            else:
                selected_indices = parse_selection(download_list, len(rows))
        except ValueError as exc:
            raise click.UsageError(f"Invalid --download-list: {exc}")

    if not rows:
        click.echo("No time codes available.", err=True)
    else:
        text = _format_timecodes(rows, fmt) + "\n"
        if output:
            target = _numbered_output_path(output, url_index, url_total)
            with open(target, "w", encoding="utf-8") as f:
                f.write(text)
            console.print(
                f"[green]Saved[/green] {len(rows)} time codes to [bold]{target}[/bold]"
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

    saved = _download_segments(
        url=webpage_url,
        title=title,
        chapters=chapters,
        download_dir=target_dir,
        download_type=download_type,
        fmt=out_fmt,
        quality=quality,
        parallel=parallel,
        concurrent_fragments=concurrent_fragments,
    )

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

