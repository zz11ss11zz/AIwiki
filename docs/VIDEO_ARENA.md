# Image-to-video arena monitoring

The `Check Artificial Analysis video arena` workflow runs on `main` at 09:30 Beijing time (01:30 UTC). It also supports manual dispatch on `main`. GitHub supplies the runner. The workflow reads the [official leaderboard](https://artificialanalysis.ai/video/leaderboard/image-to-video/) and validates the benchmark version, Overall category, With Audio mode, All model filter, and all ten rows before updating history.

The run summary reports the check date and number of changed rows. Download `video-arena-history` for the newest verified snapshot and its history. Unchanged runs preserve the preceding snapshots without adding another record. If the source or expected structure is unavailable, the run fails and the preceding verified artifact remains available. Artifacts are retained for 30 days. After a longer gap, the workflow falls back to the checked-in baseline.

The artifact is a review candidate for Wiki entry `benchmark:aa-video-i2v`. An editor can import its snapshots into `pages/data/reader.json` when the entry is approved for public release. The workflow has read-only repository permissions. It does not open pull requests, amend Wiki data, or deploy Pages. It handles official public scores only.

To reproduce the check:

```bash
python3 scripts/check_video_arena.py --history benchmarks/video-arena-history.json --output .local/video-arena/history.json
python3 -m unittest discover -s tests -p test_video_arena.py -v
```
