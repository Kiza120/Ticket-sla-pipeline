"""Generate and analyse a synthetic IT service desk queue. Standard library only."""
import argparse
import csv
import json
import random
import sqlite3
from contextlib import closing
from pathlib import Path

from business_clock import BUSINESS_FIELDS, BusinessClock
from sla_rules import DEFAULT_RULES, MAX_TARGET_MINUTES, PRIORITIES, load_rules

FIELDS = ("ticket_id", "queue", "priority", "status", "elapsed_minutes")
QUEUES = ("Access", "Devices", "Network")
PRIORITY_PROFILES = {"P1": (10, 40), "P2": (30, 160), "P3": (45, 900), "P4": (15, 1800)}
PRIORITY_WEIGHTS = tuple(weight for weight, _ in PRIORITY_PROFILES.values())
STATUSES = ("open", "closed")
SQL = Path(__file__).resolve().parent / "sql"
BATCH_SIZE = 2000


def generate(path, rows, seed):
    """Write rows incrementally; seeded values make demonstrations reproducible."""
    rng = random.Random(seed)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(FIELDS)
        last_valid_row = None
        for n in range(1, rows + 1):
            if n % 2500 == 0:
                writer.writerow((f"T{n:08}", "Access", "P2", "open", -5))
            elif n % 500 == 0:
                writer.writerow(last_valid_row)
            else:
                queue = rng.choice(QUEUES)
                priority = rng.choices(PRIORITIES, weights=PRIORITY_WEIGHTS)[0]
                status = rng.choices(STATUSES, weights=(30, 70))[0]
                # Plant a slightly slower Network workload so the report has a story.
                _, typical = PRIORITY_PROFILES[priority]
                multiplier = 1.4 if queue == "Network" else 1.0
                minutes = min(MAX_TARGET_MINUTES, int(rng.expovariate(1 / (typical * multiplier))))
                last_valid_row = (f"T{n:08}", queue, priority, status, minutes)
                writer.writerow(last_valid_row)


def validate(row, clock=None):
    """Return a clean row and no error, or an error code and no row."""
    fields = BUSINESS_FIELDS if clock else FIELDS
    if len(row) != len(fields):
        return None, "wrong_column_count"
    ticket, queue, priority, status, *values = (field.strip() for field in row)
    if not ticket or not queue:
        return None, "missing_id_or_queue"
    priority, status = priority.upper(), status.lower()
    if priority not in PRIORITIES or status not in STATUSES:
        return None, "unknown_priority_or_status"
    if clock:
        try:
            minutes = clock.measure(status, *values)
        except ValueError as error:
            return None, str(error)
        return (ticket, queue, priority, status, minutes), None
    try:
        minutes = int(values[0])
    except ValueError:
        return None, "invalid_elapsed_minutes"
    if not 0 <= minutes <= MAX_TARGET_MINUTES:
        return None, "invalid_elapsed_minutes"
    return (ticket, queue, priority, status, minutes), None


def load_tickets(db, source, rejected, clock=None):
    read = accepted = bad = duplicates = 0
    batch = []
    fields = BUSINESS_FIELDS if clock else FIELDS
    with (source.open(newline="", encoding="utf-8-sig") as file,
          rejected.open("w", newline="", encoding="utf-8") as rejected_file, db):
        reader = csv.reader(file, strict=True)
        if tuple(next(reader, [])) != fields:
            raise ValueError(f"CSV header must be: {','.join(fields)}")
        writer = csv.writer(rejected_file)
        writer.writerow(("csv_line", "ticket_id", "reason"))

        def flush():
            nonlocal accepted, duplicates
            for line, row in batch:
                inserted = db.execute(
                    "INSERT INTO tickets VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(ticket_id) DO NOTHING", row
                ).rowcount
                accepted += inserted
                if not inserted:
                    duplicates += 1
                    writer.writerow((line, row[0], "duplicate_ticket_id"))
            batch.clear()

        for row in reader:
            read += 1
            clean, error = validate(row, clock)
            if error:
                bad += 1
                writer.writerow((reader.line_num, row[0] if row else "", error))
            else:
                batch.append((reader.line_num, clean))
                if len(batch) == BATCH_SIZE:
                    flush()
        flush()
    if read != accepted + bad + duplicates:
        raise RuntimeError("Row counts do not reconcile")
    return {"read": read, "loaded": accepted, "invalid": bad, "duplicates": duplicates}


def run(source, out, clock=None, rules=DEFAULT_RULES):
    custom_rules = rules != DEFAULT_RULES
    with closing(sqlite3.connect(out / "tickets.sqlite")) as db:
        db.executescript((SQL / "schema.sql").read_text(encoding="utf-8"))
        with db:
            db.executemany("INSERT INTO sla_rules VALUES (?, ?, ?)", rules.sql_rows())
        counts = load_tickets(db, source, out / "rejected.csv", clock)
        for filename, query in (
            ("sla_by_queue.csv", "report.sql"),
            ("escalation_queue.csv", "escalation.sql"),
        ):
            with (out / filename).open("w", newline="", encoding="utf-8") as file:
                rows = db.execute((SQL / query).read_text(encoding="utf-8"))
                writer = csv.writer(file)
                writer.writerow(column[0] for column in rows.description)
                writer.writerows(rows)
    if clock:
        (out / "sla_clock.json").write_text(
            json.dumps(clock.metadata(), indent=2) + "\n", encoding="utf-8"
        )
    if custom_rules:
        (out / "sla_rules.json").write_text(
            json.dumps(rules.metadata(), indent=2) + "\n", encoding="utf-8"
        )
    (out / "quality.json").write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="generate and process synthetic tickets")
    demo.add_argument("--rows", type=int, default=100_000)
    demo.add_argument("--seed", type=int, default=42)
    analyse = commands.add_parser("run", help="process an existing CSV")
    analyse.add_argument("--input", type=Path, required=True)
    analyse.add_argument("--clock", choices=("elapsed", "business"), default="elapsed")
    analyse.add_argument("--timezone", help="business timezone (default: Europe/Budapest)")
    analyse.add_argument("--as-of", help="required business snapshot timestamp with offset")
    for command in (demo, analyse):
        command.add_argument("--rules", type=Path,
                             help="JSON file with P1–P4 targets and warning percent")
        command.add_argument("--out", type=Path, required=True,
                             help="new or empty folder for results")
    args = parser.parse_args()
    if args.command == "demo" and args.rows < 1:
        parser.error("--rows must be positive")
    if args.command == "run" and not args.input.is_file():
        parser.error("--input must point to a CSV file")
    clock = None
    if args.command == "run":
        if args.clock == "business":
            if not args.as_of:
                parser.error("--clock business requires --as-of")
            try:
                clock = BusinessClock.from_options(args.timezone or "Europe/Budapest", args.as_of)
            except ValueError as error:
                parser.error(str(error))
        elif args.as_of is not None or args.timezone is not None:
            parser.error("--as-of and --timezone require --clock business")
    try:
        rules = load_rules(args.rules) if args.rules is not None else DEFAULT_RULES
    except ValueError as error:
        parser.error(str(error))
    try:
        args.out.mkdir(parents=True, exist_ok=True)
        if any(args.out.iterdir()):
            parser.error("--out must be empty; results are never overwritten")
        if args.command == "demo":
            source = args.out / "tickets.csv"
            generate(source, args.rows, args.seed)
        else:
            source = args.input
        counts = run(source, args.out, clock, rules)
    except (OSError, sqlite3.Error, csv.Error, ValueError) as error:
        parser.exit(1, f"Pipeline failed: {error}\nChoose a fresh output folder before retrying.\n")
    print(json.dumps(counts))
    print(f"Reports: {args.out}")


if __name__ == "__main__":
    main()
