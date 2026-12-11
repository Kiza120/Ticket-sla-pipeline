import csv
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from sla_rules import DEFAULT_RULES, SlaRules, load_rules

PROJECT = Path(__file__).resolve().parents[1]
RULES_EXAMPLE = PROJECT / "examples/custom_sla_rules.json"


class SlaRulesTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.root / "rules.json"

    def run_cli(self, *args, name="out"):
        out = self.root / name
        proc = subprocess.run(
            [sys.executable, str(PROJECT / "pipeline.py"), *map(str, args), "--out", str(out)],
            capture_output=True, text=True,
        )
        return proc, out

    def test_strict_config_validation(self):
        for config, message in [
            ("[]", "configuration must be a JSON object"),
            ("{", "invalid JSON at line 1, column 2"),
            ('{"targets":{},"targets":{},"warning_percent":80}', "duplicate JSON key"),
            ('{"targets":{"P1":1,"P1":2},"warning_percent":80}', "duplicate JSON key"),
            ('{"targets":{},"warning_percent":80,"x":1}', "unexpected 'x'"),
            ('{"targets":[],"warning_percent":80}', "targets must be a JSON object"),
            ('{"targets":{"P1":1,"P2":2,"P3":3},"warning_percent":80}', "missing P4"),
            ('{"targets":{"P1":1,"P2":2,"P3":3,"P4":4,"P5":5}}', "missing warning_percent"),
            ('{"targets":{"P1":1,"P2":2,"P3":3,"P4":4,"P5":5},"warning_percent":80}',
             "unexpected 'P5'"),
        ]:
            with self.subTest(message=message):
                self.config.write_text(config, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, message):
                    load_rules(self.config)
        for key, invalid in [
            ("P1", 0), ("P2", 525601), ("P3", True), ("P4", "60"), ("P4", 60.0),
            ("warning_percent", 0), ("warning_percent", 101), ("warning_percent", False),
            ("warning_percent", 80.5), ("warning_percent", None),
        ]:
            with self.subTest(key=key, invalid=invalid):
                config = DEFAULT_RULES.metadata()
                dest = config if key == "warning_percent" else config["targets"]
                dest[key] = invalid
                self.config.write_text(json.dumps(config), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, key + " must be an integer"):
                    load_rules(self.config)
        self.config.write_text(
            '{"targets":{"P1":1,"P2":2,"P3":3,"P4":525600},"warning_percent":100}',
            encoding="utf-8",
        )
        self.assertEqual(load_rules(self.config), SlaRules((1, 2, 3, 525600), 100))

    def test_bad_rules_cli_fails_before_output_directory(self):
        self.config.write_text('{"targets":{},"warning_percent":80}', encoding="utf-8")
        for config, message in [(self.config, "missing P1"), (self.root / "absent.json",
                                                            "SLA rules file")]:
            with self.subTest(path=config):
                proc, out = self.run_cli("demo", "--rows", "2", "--rules", config)
                self.assertEqual(proc.returncode, 2)
                self.assertIn(message, proc.stderr)
                self.assertFalse(out.exists())

    def test_custom_elapsed_warning_fraction_and_exact_target_in_both_reports(self):
        source = self.root / "tickets.csv"
        source.write_text(
            "ticket_id,queue,priority,status,elapsed_minutes\n"
            "A,Network,P1,open,3\nB,Network,P1,open,4\n"
            "C,Network,P1,open,5\nD,Network,P1,open,6\n"
            "E,Network,P1,closed,5\nF,Network,P1,closed,6\n",
            encoding="utf-8",
        )
        rules = SlaRules((5, 240, 1440, 2880), 67)
        self.config.write_text(json.dumps(rules.metadata()), encoding="utf-8")
        proc, out = self.run_cli("run", "--input", source, "--rules", self.config)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with closing(sqlite3.connect(out / "tickets.sqlite")) as db:
            states = [row[0] for row in db.execute("SELECT sla_state FROM ticket_sla "
                                                   "ORDER BY ticket_id")]
        self.assertEqual(states, ["within_sla", "at_risk", "at_risk", "breached",
                                  "within_sla", "breached"])
        with (out / "sla_by_queue.csv").open(newline="", encoding="utf-8") as file:
            group, = csv.DictReader(file)
        self.assertEqual((group["open_at_risk"], group["open_breaches"],
                          group["closed_sla_pct"]), ("2", "1", "50.0"))
        with (out / "escalation_queue.csv").open(newline="", encoding="utf-8") as file:
            self.assertEqual([row["ticket_id"] for row in csv.DictReader(file)], ["D", "C", "B"])
        self.assertEqual(json.loads((out / "sla_rules.json").read_text(encoding="utf-8")),
                         rules.metadata())

    def test_custom_business_clock_uses_measured_minutes(self):
        source = self.root / "business.csv"
        source.write_text(
            "ticket_id,queue,priority,status,opened_at,closed_at\n"
            "A,Network,P1,open,2026-03-27T16:30Z,\n"
            "B,Network,P1,closed,2026-03-27T16:30Z,2026-03-30T09:00Z\n",
            encoding="utf-8",
        )
        rules = SlaRules((30, 240, 1440, 2880), 100)
        self.config.write_text(json.dumps(rules.metadata()), encoding="utf-8")
        proc, out = self.run_cli(
            "run", "--input", source, "--clock", "business", "--timezone", "UTC",
            "--as-of", "2026-03-30T09:01Z", "--rules", self.config,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((out / "sla_clock.json").exists())
        self.assertTrue((out / "sla_rules.json").exists())
        with closing(sqlite3.connect(out / "tickets.sqlite")) as db:
            states = db.execute("SELECT elapsed_minutes, target_minutes, sla_state "
                                "FROM ticket_sla ORDER BY ticket_id").fetchall()
        self.assertEqual(states, [(31, 30, "breached"), (30, 30, "within_sla")])

    def test_demo_preserves_default_report_bytes_and_synthetic_input(self):
        self.config.write_text(json.dumps(DEFAULT_RULES.metadata()), encoding="utf-8")
        base_proc, base = self.run_cli("demo", "--rows", "100", name="base")
        explicit_proc, explicit = self.run_cli("demo", "--rows", "100", "--rules",
                                               self.config, name="explicit")
        custom_proc, custom = self.run_cli("demo", "--rows", "100", "--rules",
                                          RULES_EXAMPLE, name="custom")
        for proc in (base_proc, explicit_proc, custom_proc):
            self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse((base / "sla_rules.json").exists())
        self.assertFalse((explicit / "sla_rules.json").exists())
        for filename in ("tickets.csv", "quality.json", "sla_by_queue.csv",
                         "escalation_queue.csv", "rejected.csv"):
            with self.subTest(filename=filename):
                self.assertEqual((base / filename).read_bytes(), (explicit / filename).read_bytes())
        self.assertEqual((base / "tickets.csv").read_bytes(), (custom / "tickets.csv").read_bytes())
        self.assertNotEqual((base / "sla_by_queue.csv").read_bytes(),
                            (custom / "sla_by_queue.csv").read_bytes())
        self.assertEqual(json.loads((custom / "sla_rules.json").read_text(encoding="utf-8")),
                         load_rules(RULES_EXAMPLE).metadata())
