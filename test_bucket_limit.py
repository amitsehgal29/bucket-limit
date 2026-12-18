#!/usr/bin/env python3
import io
import json
import os
import tempfile
import unittest
from datetime import datetime

import bucket_limit as bl


SAMPLES = os.path.join(os.path.dirname(__file__), "samples")
REQUESTS = os.path.join(SAMPLES, "requests.csv")


def run_main(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    old_out, old_err = bl.sys.stdout, bl.sys.stderr
    bl.sys.stdout, bl.sys.stderr = stdout, stderr
    try:
        code = bl.main(argv)
    finally:
        bl.sys.stdout, bl.sys.stderr = old_out, old_err
    err = stderr.getvalue()
    out = stdout.getvalue()
    summary = json.loads(err) if err.strip().startswith("{") else None
    return code, summary, out, err


def req(stamp, request_id, order):
    return {
        "order": order,
        "line": order + 2,
        "timestamp": stamp,
        "when": datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S"),
        "request_id": request_id,
    }


class BucketTests(unittest.TestCase):
    def test_burst_rejects_when_empty(self):
        rows = [
            req("2026-12-18 09:00:00", "a", 0),
            req("2026-12-18 09:00:00", "b", 1),
            req("2026-12-18 09:00:00", "c", 2),
            req("2026-12-18 09:00:00", "d", 3),
        ]
        results = bl.simulate(rows, capacity=3, rate=1)
        self.assertEqual([r["decision"] for r in results], ["allow", "allow", "allow", "reject"])
        self.assertEqual(results[3]["tokens_left"], 0)

    def test_refill_allows_later_request(self):
        rows = [
            req("2026-12-18 09:00:00", "a", 0),
            req("2026-12-18 09:00:00", "b", 1),
            req("2026-12-18 09:00:00", "c", 2),
            req("2026-12-18 09:00:02", "d", 3),
        ]
        results = bl.simulate(rows, capacity=3, rate=1)
        self.assertEqual(results[3]["decision"], "allow")
        self.assertEqual(results[3]["tokens_left"], 1)

    def test_capacity_caps_refill(self):
        rows = [
            req("2026-12-18 09:00:00", "a", 0),
            req("2026-12-18 09:01:00", "b", 1),
        ]
        results = bl.simulate(rows, capacity=3, rate=1)
        # After a long gap the bucket is full again, then one token is spent.
        self.assertEqual(results[1]["tokens_left"], 2)

    def test_out_of_order_input_is_processed_by_time(self):
        rows = [
            req("2026-12-18 09:00:05", "late", 0),
            req("2026-12-18 09:00:00", "early-1", 1),
            req("2026-12-18 09:00:00", "early-2", 2),
            req("2026-12-18 09:00:00", "early-3", 3),
            req("2026-12-18 09:00:00", "early-4", 4),
        ]
        results = bl.simulate(rows, capacity=3, rate=1)
        by_id = {r["request_id"]: r for r in results}
        self.assertEqual(by_id["early-4"]["decision"], "reject")
        self.assertEqual(by_id["late"]["decision"], "allow")
        self.assertEqual([r["request_id"] for r in results], ["late", "early-1", "early-2", "early-3", "early-4"])


class CliTests(unittest.TestCase):
    def test_sample_rejects_burst(self):
        code, summary, out, _err = run_main([REQUESTS, "--capacity", "3", "--rate", "1"])
        self.assertEqual(code, 1)
        self.assertFalse(summary["ok"])
        self.assertEqual(summary["count"], 10)
        self.assertEqual(summary["allowed"], 8)
        self.assertEqual(summary["rejected"], 2)
        self.assertIn("req-04", out)
        self.assertIn("reject", out)

    def test_large_capacity_exits_zero(self):
        code, summary, out, _err = run_main([REQUESTS, "--capacity", "20", "--rate", "1"])
        self.assertEqual(code, 0)
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["rejected"], 0)
        self.assertNotIn("reject", out)

    def test_bad_timestamp_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bad.csv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("timestamp,request_id\nnot-a-time,req-1\n")
            code, summary, _out, err = run_main([path])
            self.assertEqual(code, 2)
            self.assertIsNone(summary)
            self.assertIn("error:", err)

    def test_missing_file_exits_two(self):
        code, summary, _out, err = run_main(["/tmp/bucket-limit-missing-no-such.csv"])
        self.assertEqual(code, 2)
        self.assertIsNone(summary)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
