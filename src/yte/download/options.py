"""Build yt-dlp option dicts and resolve downloaded file paths."""

from __future__ import annotations

from pathlib import Path
from typing import Optional


def _build_ydl_options(
    *,
    outtmpl: str,
    download_type: str,
    fmt: str,
    quality: str,
    quiet: bool = True,
    download_ranges: Optional[object] = None,
    concurrent_fragments: Optional[int] = None,
) -> dict:
    opts: dict = {
        "outtmpl": outtmpl,
        "noprogress": True,
        "quiet": quiet,
        "no_warnings": quiet,
        "noplaylist": True,
    }
    if concurrent_fragments is not None and concurrent_fragments >= 1:
        opts["concurrent_fragment_downloads"] = concurrent_fragments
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
