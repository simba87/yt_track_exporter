"""Centralized exception types raised by yte submodules.

Submodules raise these typed exceptions; the :func:`yte.cli.handle_errors`
decorator turns them into formatted CLI output and a non-zero exit code.
Plain :class:`click.UsageError` and other Click exceptions are *not* caught
here — they propagate so Click's own formatting / exit codes are preserved.
"""

from __future__ import annotations


class YtDlpError(RuntimeError):
    """Raised when yt-dlp cannot extract or return video information."""


class NoTimeCodesError(RuntimeError):
    """Raised when time codes were requested but none could be produced."""


class DownloadError(RuntimeError):
    """Raised when one or more segment downloads fail.

    Carries a ``failures`` count and (optionally) a ``partial_saved`` list of
    files that were saved before the failure, so the CLI handler can emit a
    consistent partial-progress summary.
    """

    def __init__(
        self,
        message: str,
        failures: int = 0,
        partial_saved: list | None = None,
    ) -> None:
        super().__init__(message)
        self.failures = failures
        self.partial_saved = list(partial_saved) if partial_saved else []
