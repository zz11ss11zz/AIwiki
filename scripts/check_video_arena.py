"""Collect dated, reviewable snapshots from the official With Audio arena."""

import argparse
from datetime import datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.request import urlopen
from zoneinfo import ZoneInfo

URL = "https://artificialanalysis.ai/video/leaderboard/image-to-video/"
TIMEZONE = "Asia/Shanghai"
VERSION = "AA-Video-I2V v2.1"
TOP = 10
HEADERS = ["", "Range", "Model", "Elo", "Samples", "Released"]


class BoardHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self.buttons = set()
        self.tables = []
        self.target = None
        self.parts = []
        self.table = None
        self.row = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("th", "td") and self.row is not None:
            self.target = tag
        elif tag == "button" and (attrs.get("aria-checked") == "true" or attrs.get("aria-haspopup") == "dialog"):
            self.target = tag
        elif tag == "title":
            self.target = tag
        if self.target == tag:
            self.parts = []

    def handle_data(self, data):
        if self.target:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == self.target:
            value = " ".join(" ".join(self.parts).split())
            if tag in ("td", "th"):
                self.row.append(value)
            elif tag == "button":
                self.buttons.add(value)
            elif tag == "title":
                self.title = value
            self.target = None
        elif tag == "tr" and self.table is not None and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            self.tables.append(self.table)
            self.table = None


def parse_board(html, observed_on):
    parser = BoardHTML()
    parser.feed(html)
    overall = any(re.fullmatch(r"Category\s*:\s*Overall", text) for text in parser.buttons)
    if not parser.title.startswith(VERSION + " ") or not overall or not {"With Audio", "All"} <= parser.buttons:
        raise ValueError("Expected AA-Video-I2V v2.1, Overall, With Audio and All")
    tables = [table for table in parser.tables if table and table[0][:6] == HEADERS]
    if len(tables) != 1 or len(tables[0]) <= TOP:
        raise ValueError("Expected one recognizable leaderboard with at least ten rows")
    rows = []
    for expected, cells in enumerate(tables[0][1:TOP + 1], 1):
        rank, rank_range, model, score, samples = cells[:5]
        match = re.fullmatch(r"(\d+)\s*±\s*\d+\s+95% interval (\d+) to (\d+)", score)
        if rank != str(expected) or not model or not match or not re.fullmatch(r"\d+(?:-\d+)?", rank_range):
            raise ValueError(f"Unexpected leaderboard fields at rank {expected}")
        elo, low, high = map(int, match.groups())
        count = int(samples.replace(",", ""))
        if not low <= elo <= high or count <= 0:
            raise ValueError(f"Invalid confidence interval or sample count at rank {expected}")
        rows.append(dict(rank=expected, rank_range=rank_range, model=model, elo=elo,
                         ci_low=low, ci_high=high, samples=count))
    if len({row["model"] for row in rows}) != TOP:
        raise ValueError("Duplicate models in the top ten")
    return dict(observed_on=observed_on, timezone=TIMEZONE, version=VERSION, view="with_audio",
                category="overall", source_id="source:aa-video-i2v-leaderboard", rows=rows)


def update_history(history, snapshot):
    previous = history[0]
    if any(previous[key] != snapshot[key] for key in ("version", "view", "category", "source_id")):
        raise ValueError("Benchmark scope changed; keep the last verified history")
    if previous["observed_on"] > snapshot["observed_on"]:
        raise ValueError("Existing snapshot is newer than the observation")
    if previous["rows"] == snapshot["rows"]:
        return history, 0
    changes = sum(left != right for left, right in zip(previous["rows"], snapshot["rows"], strict=True))
    return [snapshot, *history], changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    history = json.loads(args.history.read_text(encoding="utf-8"))
    with urlopen(URL, timeout=30) as response:
        if response.geturl() != URL:
            raise ValueError("The official leaderboard redirected to a different URL")
        body = response.read(4 * 1024 * 1024 + 1)
    if len(body) > 4 * 1024 * 1024:
        raise ValueError("Leaderboard exceeds the response limit")
    date = datetime.now(ZoneInfo(TIMEZONE)).date().isoformat()
    snapshot = parse_board(body.decode("utf-8"), date)
    updated, changes = update_history(history, snapshot)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Observed {date} ({TIMEZONE}) · {VERSION} · Overall / With Audio")
    print(f"Top-ten rows changed: {changes}. Verified snapshots retained: {len(updated)}.")
    if changes:
        for prior, current in zip(history[0]["rows"], snapshot["rows"], strict=True):
            if prior != current:
                print(f"Rank {current['rank']}: {prior['model']} ({prior['elo']} Elo, {prior['samples']} samples)"
                      f" → {current['model']} ({current['elo']} Elo, {current['samples']} samples)")
    print(f"Source: {URL}")


if __name__ == "__main__":
    main()
