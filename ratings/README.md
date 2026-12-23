# AI Village Data Scout judge ratings

These tables contain the parsed scores from successful judge replies in the frozen report export. Each row identifies the masked log, judge, phase, attempt, and whether the job was redrawn. A blank item is missing in the parsed reply. The tables preserve the successful records in the export, including retest and redraw records. A row is a reply, so rows need not identify unique judge–log pairs.

- `cattell-ratings.csv` contains 8,786 replies across 36 items scored 1–7.
- `ipip-ratings.csv` contains 8,792 replies across 50 items scored 1–5.

For each instrument, the generator checked 14 judges and 600 masked log IDs. It checked the item range and compared each written score to its source record. The tables contain no judge prose, chat excerpts, or key from masked IDs to agents. That key is not in this repo. The judges' replies, redacted, are in `transcripts/`; `transcripts/rebuild_export.py` rebuilds these tables from them.
