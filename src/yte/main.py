import click
import yt_dlp
import unicodedata


def format_duration(seconds):
    if seconds is None:
        return "Unknown"
    hours, remainder = divmod(int(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def visual_width(s):
    width = 0
    for c in s:
        if unicodedata.east_asian_width(c) in ('W', 'F'):
            width += 2
        else:
            width += 1
    return width


def get_time_codes_list(info, base_url):
    chapters = info.get("chapters")
    if chapters:
        result = []
        for ch in chapters[:20]:
            ts = format_duration(int(ch["start_time"]))
            name = ch.get("title", "Timecode")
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
            subtitles = info_dict.get("subtitles") or info_dict.get("automatic_captions") or {}
            if not subtitles:
                return None

            caption = next(iter(subtitles.values()))
            if not caption:
                return None

            import re
            timestamp_pattern = re.compile(r"(\d{2}):(\d{2}):(\d{2})\.000")
            time_codes = []

            for fmt in caption:
                if fmt.get("ext") == "vtt":
                    import urllib.request
                    url = fmt["url"]
                    with urllib.request.urlopen(url) as response:
                        vtt_content = response.read().decode("utf-8")
                        for match in timestamp_pattern.finditer(vtt_content):
                            h, m, s = match.groups()
                            total_seconds = int(h) * 3600 + int(m) * 60 + int(s)
                            if total_seconds > 0:
                                time_codes.append(total_seconds)

            if not time_codes:
                return None

            unique_times = sorted(set(time_codes))
            result = []
            for t in unique_times[:20]:
                ts = format_duration(t)
                result.append((ts, "Timecode", f"{base_url}&t={t}s"))
            return result
    except Exception:
        return None


@click.command()
@click.argument("url")
def cli(url):
    """Extract YouTube video information."""
    ydl_opts = {
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if info is None:
                click.echo("Error: Could not extract video information")
                return

            title = info.get("title", "Unknown")
            video_url = info.get("webpage_url", url)
            duration = format_duration(info.get("duration"))

            click.echo(f"Title: {title}")
            click.echo(f"URL: {video_url}")
            click.echo(f"Duration: {duration}")
            click.echo("Time codes:")

            time_codes = get_time_codes_list(info, video_url)
            if time_codes:
                lines = []
                for ts, name, tc_url in time_codes:
                    prefix = f"    {ts} - {name} "
                    link = f"[{tc_url}]"
                    lines.append((prefix, link))

                max_prefix_len = max(len(p) for p, _ in lines)
                for prefix, link in lines:
                    padding = max_prefix_len - len(prefix) + 1
                    click.echo(f"{prefix}{' ' * padding}{link}")
            else:
                click.echo("    No time codes available")
    except Exception as e:
        click.echo(f"Error: {e}")


if __name__ == "__main__":
    cli()