"""Write sample_logs/checkout.csv: a made-up hour of logs with a MongoDB timeout spike.

Seeded, so the file is the same every time.
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(7)
start = datetime(2026, 12, 1, 14, 0, 0)
services = ["checkout-api", "cart-api", "web-ssr"]
info = ["request completed", "cache hit", "user session refreshed", "order created"]
warn = ["slow request over 1s", "retrying downstream call"]

rows = []
for i in range(400):
    ts = start + timedelta(seconds=i * 9)
    spike = 150 <= i < 220  # roughly 14:22 to 14:33
    roll = random.random()
    if spike and roll < 0.45:
        rows.append((ts, "ERROR", "checkout-api", "MongoServerSelectionError: connection timed out"))
    elif roll < 0.03:
        rows.append((ts, "ERROR", random.choice(services), "upstream returned 502"))
    elif roll < 0.12:
        rows.append((ts, "WARN", random.choice(services), random.choice(warn)))
    else:
        rows.append((ts, "INFO", random.choice(services), random.choice(info)))

out = Path(__file__).resolve().parent.parent / "sample_logs" / "checkout.csv"
with out.open("w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["timestamp", "level", "service", "message"])
    for ts, level, service, message in rows:
        writer.writerow([ts.isoformat(), level, service, message])
print(f"wrote {len(rows)} rows to {out}")
