from __future__ import annotations

from click.testing import CliRunner

from yte.cli import _iter_urls, _numbered_output_path, _split_urls, cli


class TestSplitUrls:
    def test_single_argument_single_url(self):
        assert _split_urls(("https://youtu.be/aaa",)) == ["https://youtu.be/aaa"]

    def test_multiple_arguments(self):
        assert _split_urls(("https://a", "https://b")) == [
            "https://a",
            "https://b",
        ]

    def test_comma_separated_in_one_argument(self):
        assert _split_urls(("https://a,https://b",)) == [
            "https://a",
            "https://b",
        ]

    def test_mix_of_arguments_and_commas(self):
        assert _split_urls(("https://a,https://b", "https://c")) == [
            "https://a",
            "https://b",
            "https://c",
        ]

    def test_whitespace_tolerated(self):
        assert _split_urls(("  https://a  ,  https://b  ",)) == [
            "https://a",
            "https://b",
        ]

    def test_empty_entries_dropped(self):
        assert _split_urls((",https://a,,https://b,",)) == [
            "https://a",
            "https://b",
        ]

    def test_empty_input(self):
        assert _split_urls(()) == []


class TestNumberedOutputPath:
    def test_single_url_unchanged(self):
        assert _numbered_output_path("times.csv", 1, 1) == "times.csv"

    def test_first_of_many(self):
        assert _numbered_output_path("times.csv", 1, 3) == "times_1.csv"

    def test_last_of_many(self):
        assert _numbered_output_path("times.csv", 3, 3) == "times_3.csv"

    def test_path_with_directory(self):
        from pathlib import Path

        assert _numbered_output_path("out/times.csv", 2, 2) == str(
            Path("out") / "times_2.csv"
        )

    def test_no_extension(self):
        assert _numbered_output_path("times", 2, 2) == "times_2"

    def test_compound_suffix(self):
        assert _numbered_output_path("data.tar.gz", 1, 2) == "data_1.tar.gz"


class TestIterUrls:
    def test_yields_indexed_tuples(self):
        out = list(_iter_urls(("https://a,https://b", "https://c")))
        assert out == [(1, 3, "https://a"), (2, 3, "https://b"), (3, 3, "https://c")]

    def test_empty(self):
        assert list(_iter_urls(())) == []


class TestCliMultiUrl:
    def test_info_requires_at_least_one_url(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["info"])
        assert result.exit_code != 0

    def test_timecodes_requires_at_least_one_url(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["timecodes"])
        assert result.exit_code != 0


class TestDownloadListMultiUrl:
    def test_out_of_range_indices_are_skipped_with_warning(
        self, monkeypatch, tmp_path
    ):
        from yte import cli as cli_mod

        def fake_fetch_info(url):
            return {
                "webpage_url": url,
                "title": f"title-{url}",
                "duration": 100,
                "chapters": None,
            }

        def fake_extract_time_codes(info, base_url):
            if "url1" in base_url:
                return [
                    ("00:00:00", "t1", base_url + "&t=0s"),
                    ("00:00:10", "t2", base_url + "&t=10s"),
                    ("00:00:20", "t3", base_url + "&t=20s"),
                    ("00:00:30", "t4", base_url + "&t=30s"),
                ]
            return [
                (f"00:00:{i:02d}", f"t{i}", base_url + f"&t={i}s")
                for i in range(6)
            ]

        def fake_chapter_segments(info, time_codes):
            return [
                {"start_time": i * 10, "end_time": (i + 1) * 10, "title": f"c{i}"}
                for i in range(len(time_codes))
            ]

        downloads = []

        def fake_download_segments(*, url, chapters, **_kwargs):
            downloads.append((url, [c["title"] for c in (chapters or [])]))
            return []

        monkeypatch.setattr(cli_mod, "fetch_info", fake_fetch_info)
        monkeypatch.setattr(cli_mod, "extract_time_codes", fake_extract_time_codes)
        monkeypatch.setattr(cli_mod, "_get_chapter_segments", fake_chapter_segments)
        monkeypatch.setattr(cli_mod, "_download_segments", fake_download_segments)

        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "timecodes",
                "https://u/url1,https://u/url2",
                "--download",
                "--download-list",
                "1,3,5",
            ],
        )
        assert result.exit_code == 0, result.output
        assert downloads[0][0] == "https://u/url1"
        assert downloads[0][1] == ["c0", "c2"]
        assert downloads[1][0] == "https://u/url2"
        assert downloads[1][1] == ["c0", "c2", "c4"]
        combined = (result.output or "") + "\n" + (result.stderr or "")
        assert "5" in combined
        assert "url1" in combined
