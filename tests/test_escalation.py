import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = "ticket_id,queue,priority,status,elapsed_minutes\n"


def exported(out):
    with (out / "escalation_queue.csv").open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


class EscalationTests(unittest.TestCase):
    def elapsed(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp) / "in.csv", Path(tmp) / "out"
            source.write_text(HEADER + data, encoding="utf-8")
            subprocess.run([sys.executable, "pipeline.py", "run", "--input", str(source),
                            "--out", str(out)], cwd=ROOT, check=True, capture_output=True)
            return exported(out)

    def test_priority_then_signed_balance_then_id_and_exclusions(self):
        rows = self.elapsed(
            "p4,Devices,P4,open,2890\n"
            "z,Network,P1,open,48\n"
            "a,Access,P1,open,48\n"
            "late,Network,P1,open,61\n"
            "due,Network,P1,open,60\n"
            "early,Network,P1,open,47\n"
            "closed,Network,P1,closed,80\n"
            "invalid,Network,P1,open,-1\n"
            "a,Access,P1,open,99\n"
        )
        self.assertEqual([r["ticket_id"] for r in rows], ["late", "due", "a", "z", "p4"])
        self.assertEqual([int(r["remaining_minutes"]) for r in rows], [-1, 0, 12, 12, -10])
        self.assertEqual([r["sla_state"] for r in rows],
                         ["breached", "at_risk", "at_risk", "at_risk", "breached"])

    def test_empty_worklist_has_header_and_no_items(self):
        self.assertEqual(self.elapsed("safe,Access,P2,open,191\n"), [])

    def test_uses_business_clock_and_only_open_tickets(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "business"
            subprocess.run([sys.executable, "pipeline.py", "run", "--input",
                            "examples/business_hours.csv", "--clock", "business",
                            "--as-of", "2026-03-30T10:00:00+02:00", "--out", str(out)],
                           cwd=ROOT, check=True, capture_output=True)
            rows = exported(out)
            self.assertEqual([r["ticket_id"] for r in rows], ["BH-03", "BH-05"])
            self.assertEqual([int(r["remaining_minutes"]) for r in rows], [12, -60])
