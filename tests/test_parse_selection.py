from __future__ import annotations

import pytest

from yte.selection import parse_selection


class TestParseSelection:
    def test_example_from_spec(self):
        assert parse_selection("1,2,5-7,10", 10) == [1, 2, 5, 6, 7, 10]

    def test_single_number(self):
        assert parse_selection("3", 5) == [3]

    def test_singleton_range(self):
        assert parse_selection("3-3", 5) == [3]

    def test_whitespace_tolerated(self):
        assert parse_selection("  1 - 3 , 5", 10) == [1, 2, 3, 5]

    def test_reversed_range_normalized(self):
        assert parse_selection("7-5", 10) == [5, 6, 7]

    def test_dedupes(self):
        assert parse_selection("1,1,2-3", 5) == [1, 2, 3]

    def test_result_sorted(self):
        assert parse_selection("10,1,5", 10) == [1, 5, 10]

    def test_out_of_range_above(self):
        with pytest.raises(ValueError, match="out of range"):
            parse_selection("11", 10)

    def test_out_of_range_below(self):
        with pytest.raises(ValueError, match="out of range"):
            parse_selection("0", 10)

    def test_empty_spec(self):
        with pytest.raises(ValueError, match="empty"):
            parse_selection("   ", 10)

    def test_total_zero(self):
        with pytest.raises(ValueError, match="No time codes"):
            parse_selection("1", 0)

    def test_invalid_token(self):
        with pytest.raises(ValueError, match="Invalid selection token"):
            parse_selection("1,abc", 5)

    def test_partial_range_out_of_range(self):
        with pytest.raises(ValueError, match="out of range"):
            parse_selection("3-6", 5)
