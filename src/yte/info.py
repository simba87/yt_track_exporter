"""Video / time-code extraction against yt-dlp.

These functions raise :class:`yte.errors.YtDlpError` instead of Click
exceptions; the CLI-level ``handle_errors`` decorator formats and exits.
"""

from __future__ import annotations

import re
import urllib.request
from typing import Optional

import yt_dlp

from yte.console import MAX_TIMECODES, format_duration
from yte.errors import YtDlpError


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
            raise YtDlpError("Could not extract video information")
        return info
