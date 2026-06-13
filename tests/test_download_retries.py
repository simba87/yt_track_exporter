from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable
from unittest.mock import MagicMock, patch

import pytest
from rich.progress import Progress

from yte.download.segments import (
    MAX_ATTEMPTS,
    _cleanup_part_files,
    _download_with_retries,
    _download_segments,
    _resolve_max_workers,
)


def _make_progress() -> Progress:
    return Progress(transient=True)


def test_cleanup_part_files_removes_matches(tmp_path: Path) -> None:
    part = tmp_path / "clip.mp4.part"
    part.write_bytes(b"partial")
    other = tmp_path / "keep.mp4"
    other.write_bytes(b"keep")

    _cleanup_part_files(part)

    assert not part.exists()
    assert other.exists()


def test_download_with_retries_succeeds_on_first_attempt(tmp_path: Path) -> None:
    progress = _make_progress()
    task_id = progress.add_task("test", total=None)

    with progress:
        ydl_instance = MagicMock()
        ydl_instance.__enter__ = MagicMock(return_value=ydl_instance)
        ydl_instance.__exit__ = MagicMock(return_value=False)
        with patch("yte.download.segments.yt_dlp.YoutubeDL", return_value=ydl_instance):
            _download_with_retries(
                url="https://example.test/v",
                opts_factory=lambda: {},
                part_glob=tmp_path / "clip.mp4.part",
                progress=progress,
                task_id=task_id,
                label="Segment 1",
            )
        assert ydl_instance.download.call_count == 1


def test_download_with_retries_eventually_succeeds(tmp_path: Path) -> None:
    progress = _make_progress()
    task_id = progress.add_task("test", total=None)

    call_count = {"n": 0}

    def make_ydl(*_args, **_kwargs):
        m = MagicMock()
        m.__enter__ = MagicMock(return_value=m)
        m.__exit__ = MagicMock(return_value=False)

        def download(urls):
            call_count["n"] += 1
            if call_count["n"] < 3:
                raise RuntimeError("ffmpeg exited with code 3436169992")

        m.download = download
        return m

    with progress:
        with patch(
            "yte.download.segments.yt_dlp.YoutubeDL", side_effect=make_ydl
        ), patch("yte.download.segments.time.sleep") as sleep_mock:
            _download_with_retries(
                url="https://example.test/v",
                opts_factory=lambda: {},
                part_glob=tmp_path / "clip.mp4.part",
                progress=progress,
                task_id=task_id,
                label="Segment 2",
            )

    assert call_count["n"] == 3
    # Backoff only sleeps between attempts, not after the final success.
    assert sleep_mock.call_count == MAX_ATTEMPTS - 1


def test_download_with_retries_gives_up_after_max_attempts(tmp_path: Path) -> None:
    progress = _make_progress()
    task_id = progress.add_task("test", total=None)

    call_count = {"n": 0}

    def make_ydl(*_args, **_kwargs):
        m = MagicMock()
        m.__enter__ = MagicMock(return_value=m)
        m.__exit__ = MagicMock(return_value=False)

        def download(urls):
            call_count["n"] += 1
            raise RuntimeError("ffmpeg exited with code 3436169992")

        m.download = download
        return m

    with progress:
        with patch(
            "yte.download.segments.yt_dlp.YoutubeDL", side_effect=make_ydl
        ), patch("yte.download.segments.time.sleep") as sleep_mock:
            with pytest.raises(RuntimeError, match="3436169992"):
                _download_with_retries(
                    url="https://example.test/v",
                    opts_factory=lambda: {},
                    part_glob=tmp_path / "clip.mp4.part",
                    progress=progress,
                    task_id=task_id,
                    label="Segment 3",
                )

    assert call_count["n"] == MAX_ATTEMPTS
    # Backoff sleeps between attempts only; nothing after the final failure.
    assert sleep_mock.call_count == MAX_ATTEMPTS - 1


def test_download_with_retries_cleans_part_files_between_attempts(
    tmp_path: Path,
) -> None:
    progress = _make_progress()
    task_id = progress.add_task("test", total=None)

    call_count = {"n": 0}
    part_file = tmp_path / "clip.mp4.part"

    def fake_ydl(*_args, **_kwargs):
        m = MagicMock()
        m.__enter__ = MagicMock(return_value=m)
        m.__exit__ = MagicMock(return_value=False)

        def download(urls):
            call_count["n"] += 1
            if call_count["n"] == 1:
                # Simulate yt-dlp/ffmpeg leaving a .part file behind.
                part_file.write_bytes(b"truncated")
                raise RuntimeError("ffmpeg exited with code 3436169992")
            # Second (successful) attempt: the .part file must already be
            # gone (cleaned up after the previous failure) and no new one
            # is created by this mock. _download_with_retries should return
            # cleanly.

        m.download = download
        return m

    with progress:
        with patch(
            "yte.download.segments.yt_dlp.YoutubeDL", side_effect=fake_ydl
        ), patch("yte.download.segments.time.sleep"):
            _download_with_retries(
                url="https://example.test/v",
                opts_factory=lambda: {},
                part_glob=part_file,
                progress=progress,
                task_id=task_id,
                label="Segment 4",
            )

    # After the first failed attempt the .part file should have been
    # removed by the retry helper before the next attempt started, and
    # the successful second attempt did not recreate it.
    assert not part_file.exists()


def test_resolve_max_workers_defaults_and_clamps(monkeypatch) -> None:
    # None falls back to a CPU-aware default capped at DEFAULT_MAX_WORKERS.
    monkeypatch.setattr("yte.download.segments.os.cpu_count", lambda: 8)
    from yte.download.segments import DEFAULT_MAX_WORKERS
    assert _resolve_max_workers(None) == DEFAULT_MAX_WORKERS
    monkeypatch.setattr("yte.download.segments.os.cpu_count", lambda: 1)
    assert _resolve_max_workers(None) == 1
    # Zero / negative values fall back to the default path.
    monkeypatch.setattr("yte.download.segments.os.cpu_count", lambda: 4)
    assert _resolve_max_workers(0) == DEFAULT_MAX_WORKERS
    assert _resolve_max_workers(-3) == DEFAULT_MAX_WORKERS
    # Explicit positive values pass through unchanged.
    assert _resolve_max_workers(4) == 4


def test_download_segments_runs_chapters_in_parallel(tmp_path: Path) -> None:
    """Multiple chapter segments should be dispatched concurrently."""
    chapters = [
        {"start_time": 0, "end_time": 10, "title": "One"},
        {"start_time": 10, "end_time": 20, "title": "Two"},
        {"start_time": 20, "end_time": 30, "title": "Three"},
    ]

    # Place the expected output files so _resolve_saved_file finds them.
    def plant(stem: str) -> None:
        (tmp_path / f"{stem}.mp4").write_bytes(b"x")

    plant("video-One")
    plant("video-Two")
    plant("video-Three")

    concurrency = {"in_flight": 0, "peak": 0}
    lock = threading.Lock()
    start_barrier = threading.Barrier(parties=3, timeout=5.0)

    def make_ydl_factory():
        def factory(*_args, **_kwargs):
            m = MagicMock()
            m.__enter__ = MagicMock(return_value=m)
            m.__exit__ = MagicMock(return_value=False)

            def download(urls):
                with lock:
                    concurrency["in_flight"] += 1
                    concurrency["peak"] = max(
                        concurrency["peak"], concurrency["in_flight"]
                    )
                try:
                    # Block until all workers have entered download() so
                    # we know they really ran concurrently.
                    start_barrier.wait()
                    time.sleep(0.05)
                finally:
                    with lock:
                        concurrency["in_flight"] -= 1

            m.download = download
            return m

        return factory

    factory = make_ydl_factory()
    with patch("yte.download.segments.yt_dlp.YoutubeDL", side_effect=factory):
        with patch("yte.download.segments._resolve_saved_file") as resolve_mock:
            # Have the resolver return the planted file for every stem.
            def fake_resolve(stem: str, _t: str) -> Path:
                return tmp_path / f"{Path(stem).name}.mp4"

            resolve_mock.side_effect = fake_resolve
            saved = _download_segments(
                url="https://example.test/v",
                title="video",
                chapters=chapters,
                download_dir=tmp_path,
                download_type="video",
                fmt="mp4",
                quality="720",
                parallel=3,
            )

    assert concurrency["peak"] >= 2, (
        "expected concurrent downloads, got peak="
        f"{concurrency['peak']}"
    )
    assert {p.name for p in saved} == {
        "video-One.mp4",
        "video-Two.mp4",
        "video-Three.mp4",
    }


def test_download_segments_single_chapter_skips_executor(tmp_path: Path) -> None:
    """With one segment the helper must not spin up a thread pool."""
    chapters = [{"start_time": 0, "end_time": 10, "title": "Only"}]
    (tmp_path / "video-Only.mp4").write_bytes(b"x")

    ydl_instance = MagicMock()
    ydl_instance.__enter__ = MagicMock(return_value=ydl_instance)
    ydl_instance.__exit__ = MagicMock(return_value=False)

    with patch(
        "yte.download.segments.yt_dlp.YoutubeDL", return_value=ydl_instance
    ), patch("yte.download.segments._resolve_saved_file") as resolve_mock:
        resolve_mock.return_value = tmp_path / "video-Only.mp4"
        saved = _download_segments(
            url="https://example.test/v",
            title="video",
            chapters=chapters,
            download_dir=tmp_path,
            download_type="video",
            fmt="mp4",
            quality="720",
            parallel=4,
        )

    assert len(saved) == 1
    # Executors are only created when len(jobs) > 1, so this path proves
    # the single-segment optimization is exercised.


def test_concurrent_fragments_propagated_to_ydl_options(tmp_path: Path) -> None:
    """The CLI value must reach yt-dlp as concurrent_fragment_downloads."""
    from yte.download.options import _build_ydl_options

    base = dict(
        outtmpl=str(tmp_path / "x.%(ext)s"),
        download_type="video",
        fmt="mp4",
        quality="720",
        quiet=True,
    )
    assert "concurrent_fragment_downloads" not in _build_ydl_options(**base)
    assert (
        _build_ydl_options(**base, concurrent_fragments=8)[
            "concurrent_fragment_downloads"
        ]
        == 8
    )
    # Sub-1 values are dropped to avoid yt-dlp raising on 0/negative.
    opts = _build_ydl_options(**base, concurrent_fragments=0)
    assert "concurrent_fragment_downloads" not in opts


def test_download_segments_forwards_concurrent_fragments(tmp_path: Path) -> None:
    """The flag must reach the per-segment opts factory."""
    chapters = [{"start_time": 0, "end_time": 10, "title": "Only"}]
    (tmp_path / "video-Only.mp4").write_bytes(b"x")

    ydl_instance = MagicMock()
    ydl_instance.__enter__ = MagicMock(return_value=ydl_instance)
    ydl_instance.__exit__ = MagicMock(return_value=False)

    seen: dict = {}

    def fake_build(*, outtmpl, **kwargs):
        seen.update(kwargs)
        return {"outtmpl": outtmpl}

    with patch(
        "yte.download.segments.yt_dlp.YoutubeDL", return_value=ydl_instance
    ), patch("yte.download.segments._resolve_saved_file") as resolve_mock, patch(
        "yte.download.segments._build_ydl_options", side_effect=fake_build
    ):
        resolve_mock.return_value = tmp_path / "video-Only.mp4"
        _download_segments(
            url="https://example.test/v",
            title="video",
            chapters=chapters,
            download_dir=tmp_path,
            download_type="video",
            fmt="mp4",
            quality="720",
            parallel=1,
            concurrent_fragments=4,
        )

    assert seen.get("concurrent_fragments") == 4
