"""Progress reporting for yt-dlp downloads and the .part size poller."""

from __future__ import annotations

import threading
from pathlib import Path

from rich.progress import Progress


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
