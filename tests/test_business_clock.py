import csv
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from business_clock import BUSINESS_FIELDS, BusinessClock, business_minutes, parse_timestamp
from pipeline import run

PROJECT = Path(__file__).resolve().parents[1]


class BusinessClockTests(unittest.TestCase):
    def assert_minutes(self, expected, start, end, zone="UTC"):
        clock = BusinessClock.from_options(zone, end)
        self.assertEqual(business_minutes(parse_timestamp(start), clock.as_of, clock.zone),
                         expected)

    def test_clips_before_open_and_after_close(self):
        self.assert_minutes(480, "2026-03-26T08:00Z", "2026-03-26T20:00Z")
        self.assert_minutes(0, "2026-03-26T17:00Z", "2026-03-26T18:00Z")
        self.assert_minutes(0, "2026-03-26T08:00Z", "2026-03-26T09:00Z")
        self.assert_minutes(1, "2026-03-26T16:59Z", "2026-03-26T17:01Z")

    def test_skips_weekend_and_overnights(self):
        self.assert_minutes(0, "2026-03-28T09:00Z", "2026-03-29T17:00Z")
        self.assert_minutes(45, "2026-03-27T16:30Z", "2026-03-30T09:15Z")
        self.assert_minutes(540, "2026-03-26T16:30Z", "2026-03-30T09:30Z")

    def test_daylight_saving_transition_and_offset_normalization(self):
        try:
            ZoneInfo("Europe/Budapest")
        except ZoneInfoNotFoundError:
            self.skipTest("IANA time-zone data for Europe/Budapest is unavailable")
        self.assert_minutes(60, "2026-03-27T16:30+01:00", "2026-03-30T09:30+02:00",
                            "Europe/Budapest")
        self.assert_minutes(60, "2026-03-27T15:30Z", "2026-03-30T07:30Z",
                            "Europe/Budapest")
        self.assert_minutes(60, "2026-10-23T16:30+02:00", "2026-10-26T09:30+01:00",
                            "Europe/Budapest")

    def test_timestamp_precision_and_explicit_valid_offset(self):
        for value in ("2026-03-27T12:00", "2026-03-27T12:00:01Z", "2026-02-29T12:00Z",
                      "2026-03-27T12:00+00:60", "2026-03-27T12:00-00:00",
                      "0001-01-01T00:00+01:00", "9999-12-31T23:59-01:00"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_timestamp(value)
        self.assertEqual(parse_timestamp("2026-03-30T11:00:00+02:00"),
                         parse_timestamp("2026-03-30T09:00Z"))

    def test_invalid_snapshots_and_date_order(self):
        clock = BusinessClock.from_options("UTC", "2026-03-30T10:00Z")
        for status, start, end, error in [
            ("open", "2026-03-30T10:01Z", "", "end_before_opened"),
            ("open", "2026-03-30T09:00Z", "2026-03-30T09:30Z", "unexpected_closed_at"),
            ("closed", "2026-03-30T10:00Z", "", "invalid_closed_at"),
            ("closed", "2026-03-30T09:00Z", "2026-03-30T10:01Z", "closed_after_as_of"),
            ("closed", "2026-03-30T09:30Z", "2026-03-30T09:00Z", "end_before_opened"),
            ("open", "2025-03-29T09:00Z", "", "ticket_span_over_366_days"),
            ("open", "2026-03-30T09:00", "", "invalid_opened_at"),
        ]:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                clock.measure(status, start, end)
        self.assertEqual(clock.measure("open", "2026-03-30T10:00Z", ""), 0)

    def test_business_thresholds_use_measured_minutes_in_sql(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "data.csv"
            source.write_text(",".join(BUSINESS_FIELDS) + "\n" + "\n".join([
                "A,Network,P1,open,2026-03-30T09:12Z,",
                "B,Network,P1,closed,2026-03-27T16:30Z,2026-03-30T09:30Z",
                "C,Network,P1,closed,2026-03-27T16:30Z,2026-03-30T09:31Z",
                "D,Devices,P4,open,2026-03-20T09:00Z,",
                "E,Devices,P4,closed,2026-03-20T09:00Z,2026-03-27T17:00Z",
                "A,Devices,P4,open,2026-03-30T09:00Z,",
                "F,Network,P1,open,2026-03-30T09:00,",
            ]) + "\n", encoding="utf-8")
            self.assertEqual(run(source, root, BusinessClock.from_options(
                "UTC", "2026-03-30T10:00Z")),
                {"read": 7, "loaded": 5, "invalid": 1, "duplicates": 1})
            with closing(sqlite3.connect(root / "tickets.sqlite")) as db:
                rows = db.execute("SELECT elapsed_minutes, sla_state FROM ticket_sla "
                                  "ORDER BY ticket_id").fetchall()
            self.assertEqual(rows, [(48, "at_risk"), (60, "within_sla"),
                                    (61, "breached"), (2940, "breached"),
                                    (2880, "within_sla")])
            with (root / "sla_by_queue.csv").open(newline="", encoding="utf-8") as file:
                groups = {r["queue"]: r for r in csv.DictReader(file)}
            self.assertEqual(groups["Network"]["closed_sla_pct"], "50.0")
            self.assertEqual(groups["Devices"]["open_breaches"], "1")
            meta = json.loads((root / "sla_clock.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["clock"], "business")
            self.assertEqual(meta["as_of_utc"], "2026-03-30T10:00:00+00:00")

    def test_cli_requires_explicit_snapshot_and_rejects_bad_zone(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            command = [sys.executable, str(PROJECT / "pipeline.py"), "run",
                       "--input", str(PROJECT / "examples/business_hours.csv"),
                       "--out", str(out), "--clock", "business"]
            for args, message in [([], "requires --as-of"),
                                  (["--as-of", "2026-03-30T10:00Z", "--timezone", "Invalid/Zone"],
                                   "Unknown or unavailable timezone")]:
                with self.subTest(message=message):
                    result = subprocess.run(command + args, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn(message, result.stderr)
                    self.assertFalse(out.exists())

    def test_readme_business_example_through_cli(self):
        try:
            ZoneInfo("Europe/Budapest")
        except ZoneInfoNotFoundError:
            self.skipTest("IANA time-zone data for Europe/Budapest is unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "business"
            subprocess.run([sys.executable, str(PROJECT / "pipeline.py"), "run", "--input",
                            str(PROJECT / "examples/business_hours.csv"), "--out", str(out),
                            "--clock", "business", "--as-of", "2026-03-30T10:00:00+02:00"],
                           check=True, capture_output=True)
            for name in ("quality.json", "sla_by_queue.csv", "sla_clock.json", "rejected.csv"):
                with self.subTest(output=name):
                    self.assertEqual((out / name).read_bytes(),
                                     (PROJECT / "example_business_output" / name).read_bytes())


if __name__ == "__main__":
    unittest.main()
