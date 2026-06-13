"""Download full clips or chapter-split segments via yt-dlp.

This module raises :class:`yte.errors.DownloadError` on failure (single-clip
or aggregated multi-segment); the CLI-level ``handle_errors`` decorator
formats the message and exits. ``_on_failure`` here still prints each
per-segment failure to ``stderr_console`` for live progress feedback.

Transient download failures (the most common of which is the cryptic
``ffmpeg exited with code 3436169992`` error that yt-dlp raises when
ffmpeg is killed mid-pipe, typically because of a broken HTTP stream or
an out-of-memory situation) are retried up to :data:`MAX_ATTEMPTS` times
per segment before the failure is finalised. Between attempts any
``.part`` files left behind by yt-dlp/ffmpeg are removed so the next
attempt starts from a clean slate.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable, Optional

import yt_dlp
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

from yte.console import console, stderr_console
from yte.download.options import (
    _build_ydl_options,
    _part_path_for,
    _resolve_saved_file,
)
from yte.download.progress import _part_size_poller, _progress_hook_for
from yte.errors import DownloadError
from yte.formatting import _sanitize_filename

MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 1.0


def _cleanup_part_files(part_glob: Path) -> None:
    """Delete any .part files left behind by a failed yt-dlp/ffmpeg run.

    Without this the next attempt would append to or refuse to overwrite
    the truncated file, producing a confusing cascade of errors.
    """
    for p in part_glob.parent.glob(part_glob.name):
        try:
            p.unlink()
        except OSError:
            pass


def _download_with_retries(
    *,
    url: str,
    opts_factory: Callable[[], dict],
    part_glob: Path,
    progress: Progress,
    task_id: object,
    label: str,
) -> None:
    """Run ``ydl.download`` for a single segment with bounded retries.

    ``opts_factory`` is called once per attempt so the poller thread can
    be (re)started fresh for each try, matching the lifetime of the
    YoutubeDL context manager.
    """
    stop = threading.Event()

    for attempt in range(1, MAX_ATTEMPTS + 1):
        poller = _part_size_poller(
            progress=progress,
            task_id=task_id,
            part_glob=part_glob,
            stop=stop,
        )
        opts = opts_factory()
        opts["progress_hooks"] = [_progress_hook_for(progress, task_id)]
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            stop.set()
            poller.join(timeout=1.0)
            return
        except Exception as exc:
            stop.set()
            poller.join(timeout=1.0)
            _cleanup_part_files(part_glob)
            # Reset the indeterminate bar so the next attempt doesn't
            # visually inherit the previous attempt's byte count.
            try:
                progress.update(task_id, completed=0)
            except Exception:
                pass
            if attempt >= MAX_ATTEMPTS:
                raise
            stderr_console.print(
                f"[yellow]{label} failed (attempt {attempt}/{MAX_ATTEMPTS}): "
                f"{exc}. Retrying...[/yellow]"
            )
            time.sleep(RETRY_BACKOFF_SECONDS)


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
            part_glob = _part_path_for(outtmpl, download_dir)
            try:
                _download_with_retries(
                    url=url,
                    opts_factory=lambda: _build_ydl_options(
                        outtmpl=outtmpl,
                        download_type=download_type,
                        fmt=fmt,
                        quality=quality,
                        quiet=True,
                    ),
                    part_glob=part_glob,
                    progress=progress,
                    task_id=task,
                    label="Download",
                )
            except Exception as exc:
                _on_failure(f"Download failed: {exc}")
                raise DownloadError(
                    f"Download failed: {exc}",
                    failures=failures,
                    partial_saved=saved,
                )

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

            def make_opts(section=section):
                return _build_ydl_options(
                    outtmpl=outtmpl,
                    download_type=download_type,
                    fmt=fmt,
                    quality=quality,
                    quiet=True,
                    download_ranges=make_ranges(section),
                )

            part_glob = _part_path_for(outtmpl, download_dir)
            try:
                _download_with_retries(
                    url=url,
                    opts_factory=make_opts,
                    part_glob=part_glob,
                    progress=progress,
                    task_id=task,
                    label=f"Segment {idx}",
                )
            except Exception as exc:
                _on_failure(f"Segment {idx} failed: {exc}")
                progress.remove_task(task)
                continue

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
            raise DownloadError(
                f"{failures} segment(s) failed",
                failures=failures,
                partial_saved=saved,
            )
        return saved
