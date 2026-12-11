# Ticket SLA Pipeline

A local Python + SQL portfolio project for an IT service desk. It answers two questions: **where are the open breaches?** and **what share of closed tickets met their SLA?**

```text
seeded CSV generator -> validation -> SQLite + rejected rows -> SQL report
```

All demo records are synthetic. The project was developed with AI assistance. It is not a production or distributed data system.

## Explore the dashboard

The [interactive dashboard](https://kiza120.github.io/Ticket-sla-pipeline/dashboard/) visualizes both included synthetic runs. Choose a clock, then filter by queue or priority to compare open warnings and breaches with the closed-ticket SLA rate. The two examples use different datasets; their totals are not a before-and-after comparison.

To view it offline, download the repository and open `docs/dashboard/index.html` in a browser. Use `python docs/dashboard/build_data.py` to refresh the bundled data from the example reports.

## Run it

Requires Python 3.10+. The default elapsed mode uses only the standard library. Clone or extract the project, then open a terminal in its root folder.

```bash
python pipeline.py demo --rows 100000 --seed 42 --out demo-output
python -m unittest discover -s tests -v
```

On Windows use `py -3` if `python` is unavailable; on macOS/Linux try `python3`. The output folder must be new or empty. The `demo` command writes `tickets.csv` there and runs the same load and analysis as the `run` command. To process an existing file:

```bash
python pipeline.py run --input tickets.csv --out custom-output
```

In the default elapsed mode the exact CSV header is `ticket_id,queue,priority,status,elapsed_minutes`. An accepted ID and queue must be nonempty; status and priority are case-normalized. Duration must be an integer from 0 to 525600. The first valid record for a ticket ID wins. Rejected records are excluded from KPI calculations.

## Business-hours SLA (optional)

When tickets have timestamps rather than a precomputed duration, opt in to a local support window:

```bash
python pipeline.py run --input examples/business_hours.csv --out business-output --clock business --as-of 2026-03-30T10:00:00+02:00
```

- Exact header: `ticket_id,queue,priority,status,opened_at,closed_at`. Use timestamps with an explicit UTC offset or `Z`, at whole-minute precision (optional `:00` seconds). Leave `closed_at` empty for open tickets. Open tickets are measured through the required `--as-of` snapshot; closed tickets through `closed_at`, no later than that snapshot. Reversed dates and spans over 366 days are rejected.
- The clock counts only the overlap with **Monday–Friday, 09:00–17:00** in **Europe/Budapest** (override with `--timezone`, e.g. `UTC`). Overnight and weekend minutes do not count. The window uses the local timezone's daylight-saving offsets. No holidays, office closures, pause states or split shifts are modeled; a weekday public holiday counts as a working day. Non-UTC zones need IANA timezone data available to Python (usually supplied by Linux/macOS; on Windows, install `tzdata` if needed).
- The priority targets and warnings stay numerically identical, but use **business minutes** in this mode. P4's 2,880 minutes are six full eight-hour shifts, not two calendar days. Reports have the same columns; SQLite's legacy `elapsed_minutes` column contains minutes measured by the selected clock. `sla_clock.json` records the settings and snapshot in business mode. Compare reports only when the clock settings match.
- In the [sample input](examples/business_hours.csv), two Network/P1 tickets open Friday at 16:30 and close Monday at 09:30 or 09:31, after the daylight-saving switch. The measured times are 60 and 61 minutes, so one meets SLA and the other breaches it. See the [matching report](example_business_output/sla_by_queue.csv) and [clock settings](example_business_output/sla_clock.json).

![Business-hours terminal output: six synthetic tickets loaded; Network P1 has one open warning and 50% closed SLA.](docs/screenshots/business-hours.png)

## Read the result

| File | What it contains |
| --- | --- |
| `quality.json` | Reconciliation: read = loaded + invalid + duplicates |
| `rejected.csv` | Original CSV line, ticket ID and rejection reason |
| `sla_by_queue.csv` | Queue and priority counts, current breaches, open warnings, closed-ticket SLA rate |
| `tickets.sqlite` | Validated records and the SQL view with SLA classification |

The bundled `example_output/` contains the small summary files from the default demo, so you can inspect them without Python. With seed 42, 100,000 rows yielded 99,800 loaded rows, 40 invalid rows and 160 duplicate rows. Network/P3 had the largest **count** of open breaches (1,434); that does not make it the most urgent group. Network/P1 still had 340 and the model treats P1 as higher priority. The simulated Network queue was deliberately given longer durations; this is not evidence about real teams.

![Elapsed-mode terminal output: 100,000 synthetic rows read, 99,800 loaded; Network P3 has 1,434 open breaches.](docs/screenshots/elapsed-demo.png)

### Rules that can be challenged

- P1/P2/P3/P4 targets are 60/240/1440/2880 minutes on the selected clock. Going **over** the target is a breach. For an open ticket, exactly at the target is still **at risk** but not breached; at-risk starts at 80%. A closed ticket exactly at the limit met its SLA.
- Closed SLA % = closed tickets within target / all valid closed tickets. No closed tickets means no rate, shown as a blank cell instead of 0%.
- CSV is processed incrementally and SQLite handles uniqueness on disk. One transaction per load; failure does not produce a completed summary. The seeded demo uses elapsed time; the project does not model ticket history, live integrations or distributed execution.
- Decisions are deliberately visible: `validate` in Python, classification in `sql/schema.sql`, aggregation in `sql/report.sql`. The generator's duration distribution is independent of the SLA target rules.

## P4 extension: 2,880-minute SLA

P4 is covered by the demo generator, validation, the SQLite classification view and the grouped report. The warning starts at **2,304 minutes** (80% of 2,880). An open P4 ticket is still “at risk” at exactly 2,880 minutes; at 2,881 it is breached. A closed ticket at 2,880 meets the SLA.

See [KEZDES_HU.md](KEZDES_HU.md) for a Hungarian walkthrough.

## Verification

See the [GitHub Actions test runs](https://github.com/Kiza120/Ticket-sla-pipeline/actions/workflows/tests.yml) for the automated run logs. The workflow tests pushes to `main` and pull requests targeting it, regenerates both sample reports, and checks that the dashboard data matches them.


Fourteen automated tests cover the original elapsed flow, P4 boundaries and the business clock: exact target, weekends, daylight-saving changes, invalid timestamps, snapshot validation and the example CLI run. A separate local elapsed-mode run checked 1,000,000 input rows: 998,000 accepted, 400 invalid, 1,600 duplicates. The report's group totals matched the accepted count and SQLite's integrity check passed. A volume test on one machine does not demonstrate distributed scalability.

## Possible extensions

- A holiday calendar that explicitly handles weekday holidays and exceptional working days.
- SLA pauses based on timestamped status changes, for example time spent waiting for a customer response.
