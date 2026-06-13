"""Parse a comma-separated selection spec into 1-based indices.

``parse_selection`` has no internal dependencies and is safe to import in
isolation (used directly by the ``--download-list`` CLI option).
"""

from __future__ import annotations

import re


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
