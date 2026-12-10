# Ticket SLA Pipeline

A local Python + SQL portfolio project for an IT service desk. It answers two questions: **where are the open breaches?** and **what share of closed tickets met their SLA?**

```text
seeded CSV generator -> validation -> SQLite + rejected rows -> SQL report
```

All demo records are synthetic. The project was developed with AI assistance. It is not a production or distributed data system.

## Run it

Requires Python 3.10+ and no third-party packages. Extract the ZIP and open a terminal in the project folder (`ticket-sla-pipeline`).

```bash
python pipeline.py demo --rows 100000 --seed 42 --out demo-output
python -m unittest discover -s tests -v
```

On Windows use `py -3` if `python` is unavailable; on macOS/Linux try `python3`. The output folder must be new or empty. The `demo` command writes `tickets.csv` there and runs the same load and analysis as the `run` command. To process an existing file:

```bash
python pipeline.py run --input tickets.csv --out custom-output
```

The exact CSV header is `ticket_id,queue,priority,status,elapsed_minutes`. An accepted ID and queue must be nonempty; status and priority are case-normalized. Duration must be an integer from 0 to 525600. The first valid record for a ticket ID wins. Rejected records are excluded from KPI calculations.

## Read the result

| File | What it contains |
| --- | --- |
| `quality.json` | Reconciliation: read = loaded + invalid + duplicates |
| `rejected.csv` | Original CSV line, ticket ID and rejection reason |
| `sla_by_queue.csv` | Queue and priority counts, current breaches, open warnings, closed-ticket SLA rate |
| `tickets.sqlite` | Validated records and the SQL view with SLA classification |

The bundled `example_output/` contains the small summary files from the default demo, so you can inspect them without Python. With seed 42, 100,000 rows yielded 99,800 loaded rows, 40 invalid rows and 160 duplicate rows. Network/P3 had the largest **count** of open breaches (1,434); that does not make it the most urgent group. Network/P1 still had 340 and the model treats P1 as higher priority. The simulated Network queue was deliberately given longer durations; this is not evidence about real teams.

### Rules that can be challenged

- P1/P2/P3/P4 targets are 60/240/1440/2880 elapsed minutes. Going **over** the target is a breach. For an open ticket, exactly at the target is still **at risk** but not breached; at-risk starts at 80%. A closed ticket exactly at the limit met its SLA.
- Closed SLA % = closed tickets within target / all valid closed tickets. No closed tickets means no rate, shown as a blank cell instead of 0%.
- CSV is processed incrementally and SQLite handles uniqueness on disk. One transaction per load; failure does not produce a completed summary. The demo has no business-hours clock, ticket history, real integration or distributed execution.
- Decisions are deliberately visible: `validate` in Python, classification in `sql/schema.sql`, aggregation in `sql/report.sql`. The generator's duration distribution is independent of the SLA target rules.

## P4 extension: 48-hour SLA

P4 is covered by the demo generator, validation, the SQLite classification view and the grouped report. The warning starts at **2,304 minutes** (80% of 2,880). An open P4 ticket is still “at risk” at exactly 2,880 minutes; at 2,881 it is breached. A closed ticket at 2,880 meets the SLA.

See [KEZDES_HU.md](KEZDES_HU.md) for a Hungarian walkthrough.

## Verification

Six automated tests cover invalid rows, duplicates, the 80% alert and exact-target boundary, the closed-only denominator, missing rates, reproducible data, export counts and the new P4 behavior. A separate local run also checked 1,000,000 input rows: 998,000 accepted, 400 invalid, 1,600 duplicates. The report's group totals matched the accepted count and SQLite's integrity check passed. A volume test on one machine does not demonstrate distributed scalability.
