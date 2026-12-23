"""Summarize a CSV log file: counts by level, top errors, time range.

Expected columns: timestamp, level, service, message
Also runs from the command line:

    python -m ops_assistant.logs sample_logs/checkout.csv --out summary.json
"""

import argparse
import csv
import json
import logging
from collections import Counter
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)
REQUIRED = {"timestamp", "level", "service", "message"}


class LogAccessError(ValueError):
    """Raised when a path is outside the allowed folder or the file is unusable."""


def resolve_inside(base: Path, requested: str) -> Path:
    """Stop the tool reading anything outside `base` (e.g. ../../etc/passwd)."""
    base = base.resolve()
    path = (base / requested).resolve()
    if not path.is_relative_to(base):
        raise LogAccessError(f"{requested!r} is outside the logs folder")
    if not path.is_file():
        raise LogAccessError(f"{requested!r} does not exist")
    return path


def summarize_logs(path: Path, top_n: int = 5) -> dict:
    by_level: Counter[str] = Counter()
    errors_by_service: Counter[str] = Counter()
    error_messages: Counter[str] = Counter()
    first: datetime | None = None
    last: datetime | None = None
    skipped = 0

    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = REQUIRED - set(reader.fieldnames or [])
        if missing:
            raise LogAccessError(f"missing columns: {', '.join(sorted(missing))}")

        for row in reader:  # streams the file, so large logs don't fill memory
            try:
                ts = datetime.fromisoformat(row["timestamp"])
            except ValueError:
                skipped += 1
                continue
            level = row["level"].upper().strip()
            by_level[level] += 1
            first = ts if first is None or ts < first else first
            last = ts if last is None or ts > last else last
            if level in {"ERROR", "CRITICAL"}:
                errors_by_service[row["service"]] += 1
                error_messages[row["message"].strip()] += 1

    total = sum(by_level.values())
    return {
        "file": path.name,
        "total_lines": total,
        "skipped_lines": skipped,
        "from": first.isoformat() if first else None,
        "to": last.isoformat() if last else None,
        "by_level": dict(by_level.most_common()),
        "error_rate": round((by_level["ERROR"] + by_level["CRITICAL"]) / total, 4) if total else 0.0,
        "errors_by_service": dict(errors_by_service.most_common()),
        "top_errors": [{"message": m, "count": c} for m, c in error_messages.most_common(top_n)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize a CSV log file as JSON.")
    parser.add_argument("path", type=Path)
    parser.add_argument("--out", type=Path, help="write JSON here instead of printing it")
    parser.add_argument("--top", type=int, default=5)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    summary = summarize_logs(args.path, args.top)
    text = json.dumps(summary, indent=2)
    if args.out:
        args.out.write_text(text)
        log.info("wrote %s", args.out)
    else:
        print(text)


if __name__ == "__main__":
    main()
