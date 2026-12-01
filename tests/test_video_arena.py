import unittest

from scripts.check_video_arena import HEADERS, parse_board, update_history


def fixture(*, audio="With Audio", version="AA-Video-I2V v2.1", count=10):
    headers = "".join(f"<th>{cell}</th>" for cell in HEADERS)
    rows = []
    for rank in range(1, count + 1):
        cells = (rank, "1-10", f"Model {rank}", "1000 <small>± 14</small> 95% interval 986 to 1014", "5,943")
        rows.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    return (
        f"<title>{version} Leaderboard</title>"
        '<button aria-haspopup="dialog"><span>Category:</span><span>Overall</span></button>'
        f'<button aria-checked="true">{audio}</button><button aria-checked="true">All</button>'
        f"<table><tr>{headers}</tr>{''.join(rows)}</table>"
    )


class VideoArenaTest(unittest.TestCase):
    def test_parses_exact_intervals_and_samples(self):
        snapshot = parse_board(fixture(), "2026-12-01")
        self.assertEqual(snapshot["rows"][0], {
            "rank": 1, "rank_range": "1-10", "model": "Model 1",
            "elo": 1000, "ci_low": 986, "ci_high": 1014, "samples": 5943,
        })
        self.assertEqual(len(snapshot["rows"]), 10)

    def test_rejects_other_modes_versions_and_incomplete_data(self):
        for page in (fixture(audio="No Audio"), fixture(version="AA-Video-I2V v3"), fixture(count=9)):
            with self.subTest(page=page[:150]), self.assertRaises(ValueError):
                parse_board(page, "2026-12-01")

    def test_appends_only_changed_snapshots(self):
        first = parse_board(fixture(), "2026-11-30")
        same = parse_board(fixture(), "2026-12-01")
        self.assertEqual(update_history([first], same), ([first], 0))
        same["rows"][0]["samples"] += 1
        self.assertEqual(update_history([first], same), ([same, first], 1))
