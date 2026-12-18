#!/usr/bin/env python3
"""bucket-limit: simulate a token-bucket rate limiter over request timestamps.

Standard library only. The bucket starts full. Tokens refill at
--rate tokens per second, up to --capacity. Each request costs one
token and is allowed when at least one token is available; otherwise it
is rejected. Requests are processed in timestamp order, keeping the
original order for ties. A JSON summary is printed to stderr. The
process exits 1 when any request is rejected.
"""
import argparse
import csv
import json
import sys
from datetime import datetime


TIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M",
)


def parse_time(text):
    text = text.strip()
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError("unrecognized timestamp: %s" % text)


def format_number(value):
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return ("%.3f" % value).rstrip("0").rstrip(".")


def load_requests(path):
    with open(path, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("request CSV is missing a header row")
        fields = [name.strip() for name in reader.fieldnames]
        if "timestamp" not in fields:
            raise ValueError("request CSV must include a timestamp column")
        rows = []
        for index, raw in enumerate(reader, start=2):
            row = {
                (key.strip() if key else key): (
                    value.strip() if isinstance(value, str) else value
                )
                for key, value in raw.items()
            }
            stamp = row.get("timestamp") or ""
            if not stamp:
                continue
            request_id = row.get("request_id") or ("row-%s" % index)
            rows.append({
                "order": len(rows),
                "line": index,
                "timestamp": stamp,
                "when": parse_time(stamp),
                "request_id": request_id,
            })
    if not rows:
        raise ValueError("request CSV has no rows")
    return rows


def simulate(requests, capacity, rate):
    ordered = sorted(requests, key=lambda row: (row["when"], row["order"]))
    tokens = float(capacity)
    previous = None
    results = []
    for row in ordered:
        if previous is not None:
            elapsed = (row["when"] - previous).total_seconds()
            if elapsed < 0:
                elapsed = 0
            tokens = min(float(capacity), tokens + elapsed * rate)
        previous = row["when"]
        if tokens >= 1.0:
            tokens -= 1.0
            decision = "allow"
        else:
            decision = "reject"
        results.append({
            "timestamp": row["timestamp"],
            "request_id": row["request_id"],
            "tokens_left": tokens,
            "decision": decision,
            "order": row["order"],
        })
    results.sort(key=lambda row: row["order"])
    return results


def render_table(rows, columns):
    if not rows:
        return ""
    labels = [col[0] for col in columns]
    getters = [col[1] for col in columns]
    str_rows = []
    widths = [len(label) for label in labels]
    for row in rows:
        values = [str(getter(row)) for getter in getters]
        str_rows.append(values)
        for index, value in enumerate(values):
            if len(value) > widths[index]:
                widths[index] = len(value)
    header = "  ".join(label.ljust(widths[i]) for i, label in enumerate(labels))
    lines = [header]
    for values in str_rows:
        lines.append("  ".join(value.ljust(widths[i]) for i, value in enumerate(values)))
    return "\n".join(lines)


def table_columns():
    return [
        ("timestamp", lambda r: r["timestamp"]),
        ("request_id", lambda r: r["request_id"]),
        ("tokens_left", lambda r: format_number(r["tokens_left"])),
        ("decision", lambda r: r["decision"]),
    ]


def build_parser():
    parser = argparse.ArgumentParser(
        description="Simulate a token-bucket rate limiter over request timestamps."
    )
    parser.add_argument("requests", help="CSV with timestamp and optional request_id")
    parser.add_argument(
        "--capacity",
        type=float,
        default=3,
        help="bucket size in tokens (default: 3)",
    )
    parser.add_argument(
        "--rate",
        type=float,
        default=1,
        help="tokens refilled per second (default: 1)",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.capacity < 1:
            raise ValueError("--capacity must be >= 1")
        if args.rate < 0:
            raise ValueError("--rate must be >= 0")
        requests = load_requests(args.requests)
        results = simulate(requests, args.capacity, args.rate)
    except (OSError, ValueError) as exc:
        sys.stderr.write("error: %s\n" % exc)
        return 2

    allowed = sum(1 for row in results if row["decision"] == "allow")
    rejected = len(results) - allowed
    summary = {
        "requests": args.requests,
        "count": len(results),
        "capacity": args.capacity,
        "rate": args.rate,
        "allowed": allowed,
        "rejected": rejected,
        "ok": rejected == 0,
    }
    sys.stderr.write(json.dumps(summary, indent=2) + "\n")
    sys.stdout.write(render_table(results, table_columns()) + "\n")
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
