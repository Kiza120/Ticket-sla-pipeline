import csv
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from pipeline import FIELDS, generate, run, validate


class PipelineTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "source.csv"
        self.out = self.root / "out"
        self.out.mkdir()

    def fixture(self, rows):
        with self.source.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(FIELDS)
            writer.writerows(rows)

    def test_quality_and_first_valid_duplicate(self):
        self.fixture([
            ("A", "Network", "p1", "OPEN", 48),
            ("A", "Access", "P2", "closed", 999),
            ("B", "Access", "P1", "open", -1),
            ("B", "Access", "P1", "open", 0),
            ("C", "", "P2", "open", 1),
            ("D", "Network", "P9", "open", 1),
            ("E", "Network", "P2", "open"),
        ])
        self.assertEqual(run(self.source, self.out),
                         {"read": 7, "loaded": 2, "invalid": 4, "duplicates": 1})
        with closing(sqlite3.connect(self.out / "tickets.sqlite")) as db:
            self.assertEqual(db.execute("SELECT queue FROM tickets WHERE ticket_id='A'").fetchone(),
                             ("Network",))
        with (self.out / "rejected.csv").open(encoding="utf-8") as file:
            self.assertEqual(len(list(csv.DictReader(file))), 5)

    def test_boundaries_and_correct_denominator(self):
        self.fixture([
            (f"T{i}", "Network", "P1", status, minutes)
            for i, (status, minutes) in enumerate(
                [("open", 47), ("open", 48), ("open", 60), ("open", 61),
                 ("closed", 48), ("closed", 60), ("closed", 61)])
        ] + [("Z", "Access", "P1", "open", 0)])
        run(self.source, self.out)
        with closing(sqlite3.connect(self.out / "tickets.sqlite")) as db:
            states = [row[0] for row in db.execute(
                "SELECT sla_state FROM ticket_sla WHERE queue='Network' ORDER BY ticket_id")]
        self.assertEqual(states, ["within_sla", "at_risk", "at_risk", "breached",
                                  "within_sla", "within_sla", "breached"])
        with (self.out / "sla_by_queue.csv").open(encoding="utf-8") as file:
            net, access = csv.DictReader(file)
        self.assertEqual(net["open_at_risk"], "2")
        self.assertEqual(net["open_breaches"], "1")
        self.assertEqual(net["closed_sla_pct"], "66.67")
        self.assertEqual(access["closed_sla_pct"], "")

    def test_p4_warning_target_and_report(self):
        self.fixture([
            ("A", "Access", "p4", "open", 2303),
            ("B", "Access", "P4", "open", 2304),
            ("C", "Access", "P4", "open", 2880),
            ("D", "Access", "P4", "open", 2881),
            ("E", "Access", "P4", "closed", 2880),
            ("F", "Access", "P4", "closed", 2881),
        ])
        self.assertEqual(run(self.source, self.out)["loaded"], 6)
        with closing(sqlite3.connect(self.out / "tickets.sqlite")) as db:
            rows = db.execute(
                "SELECT target_minutes, sla_state FROM ticket_sla ORDER BY ticket_id"
            ).fetchall()
        self.assertEqual(rows, [(2880, state) for state in
                         ["within_sla", "at_risk", "at_risk", "breached",
                          "within_sla", "breached"]])
        with (self.out / "sla_by_queue.csv").open(encoding="utf-8") as file:
            group, = csv.DictReader(file)
        self.assertEqual(
            {key: group[key] for key in ("priority", "open_at_risk", "open_breaches",
                                         "closed_breaches", "closed_sla_pct")},
            {"priority": "P4", "open_at_risk": "2", "open_breaches": "1",
             "closed_breaches": "1", "closed_sla_pct": "50.0"})

    def test_seed_and_injected_data(self):
        generate(self.source, 5000, 42)
        other = self.root / "again.csv"
        generate(other, 5000, 42)
        self.assertEqual(self.source.read_bytes(), other.read_bytes())
        with self.source.open(encoding="utf-8") as file:
            self.assertIn("P4", {row["priority"] for row in csv.DictReader(file)})
        self.assertEqual(run(self.source, self.out),
                         {"read": 5000, "loaded": 4990, "invalid": 2, "duplicates": 8})

    def test_empty_header_only_and_bad_header(self):
        self.fixture([])
        self.assertEqual(run(self.source, self.out),
                         {"read": 0, "loaded": 0, "invalid": 0, "duplicates": 0})
        second = self.root / "other"
        second.mkdir()
        self.source.write_text("bad,header\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "CSV header"):
            run(self.source, second)

    def test_duration_validation(self):
        for value in ("", "NaN", "1.5", "-1", "525601"):
            with self.subTest(value=value):
                self.assertEqual(validate(("T", "Access", "P1", "open", value))[1],
                                 "invalid_elapsed_minutes")


if __name__ == "__main__":
    unittest.main()
