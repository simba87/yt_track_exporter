from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable
from unittest.mock import MagicMock, patch

import pytest
from rich.progress import Progress

from yte.download.segments import (
    MAX_ATTEMPTS,
    _cleanup_part_files,
    _download_with_retries,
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
