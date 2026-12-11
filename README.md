# Ticket SLA Pipeline

**v1.0 · SLA Intelligence & Queue Management**

[![Pipeline tests](https://github.com/Kiza120/Ticket-sla-pipeline/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Kiza120/Ticket-sla-pipeline/actions/workflows/tests.yml)

A local Python + SQL portfolio project for an IT service desk. It answers two questions: **where are the open breaches?** and **what share of closed tickets met their SLA?**

```text
seeded CSV generator -> validation -> SQLite + rejected rows -> SQL report
```

All demo records are synthetic. The project was developed with AI assistance. It is not a production or distributed data system.

## Start here

1. **Explore** the [dashboard](https://kiza120.github.io/Ticket-sla-pipeline/dashboard/). Try **Business hours → Network → P1** to see a ticket 12 business minutes from its SLA.
2. **Bring a CSV** using the import section. Start with the [synthetic starter file](docs/dashboard/starter.csv), or select **Try starter CSV**. Set the P1 target to 100 and apply the rules: the sample's P1 breach becomes a warning with 18 minutes left.
3. **Verify** the result using the [automated test runs](https://github.com/Kiza120/Ticket-sla-pipeline/actions/workflows/tests.yml) or the commands below.

## Import a CSV in your browser

The browser import accepts elapsed-time ticket files, with no server upload or account. The selected file and edited rules are held in that page's memory; choose **Clear local file** or refresh to discard them. No employer or client data is required. The sample reports stay unchanged when you edit imported rules.

Use a UTF-8, comma-separated file (up to 1 MiB and 10,000 data rows) with this exact header:

```csv
ticket_id,queue,priority,status,elapsed_minutes
```

Priority must be P1–P4, status `open` or `closed`, and elapsed minutes a whole number from 0 to 525600. Rows with invalid values are excluded; the first valid occurrence of an ID wins. Browser import does not calculate business time from timestamps. To process timestamped CSVs with a business clock, use the Python command below.

## Explore the dashboard

The [interactive dashboard](https://kiza120.github.io/Ticket-sla-pipeline/dashboard/) visualizes both included synthetic runs. Choose a clock, then filter by queue or priority to compare open warnings and breaches with the closed-ticket SLA rate. The two examples use different datasets; their totals are not a before-and-after comparison.

### Escalation queue

The [ticket-level worklist](https://kiza120.github.io/Ticket-sla-pipeline/dashboard/#escalation) answers **what should I pick up next?** It shows the first eight open, at-risk or breached tickets in the current filters. Priority comes first (P1 before P2/P3/P4); ties within a priority go to the most overdue or nearest SLA, then to ticket ID. Exactly zero minutes left is **due now**, not breached. This is a rule-based snapshot, not a live countdown or a prediction model.

Try **Business hours → Network → P1**: ticket `BH-03` has 12 business minutes remaining. With all filters cleared, it ranks ahead of the already-overdue P4 example, by design. Each CLI run exports the full `escalation_queue.csv`; the public demo only embeds the first eight per queue and priority, enough to reproduce every filter's top eight. [Download the complete two-ticket business-hours export](docs/dashboard/escalation-sample.csv) to see the CLI output.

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

## Configure SLA rules

The default targets are P1 = 60, P2 = 240, P3 = 1,440 and P4 = 2,880 minutes, with a warning at 80% of target. To change the rules for the imported dashboard, edit the four targets and warning percentage in the browser. The demo datasets keep their original rules.

For the CLI, copy [the example rules file](examples/custom_sla_rules.json). Supply every priority target as an integer from 1 to 525600 and `warning_percent` as an integer from 1 to 100. Pass the file to either `run` or `demo`:

```bash
python pipeline.py run --input docs/dashboard/starter.csv --out custom-rules-output --rules examples/custom_sla_rules.json
```

You can combine `--rules` with `--clock business`; the values then represent business minutes. Non-default CLI rules are saved with the generated reports in `sla_rules.json`. Rules change classification, not the underlying duration. An open ticket exactly at its target is due now; a closed ticket at the target met its SLA.

## Business-hours SLA (optional)

When tickets have timestamps rather than a precomputed duration, opt in to a local support window:

```bash
python pipeline.py run --input examples/business_hours.csv --out business-output --clock business --as-of 2026-03-30T10:00:00+02:00
```

- Exact header: `ticket_id,queue,priority,status,opened_at,closed_at`. Use timestamps with an explicit UTC offset or `Z`, at whole-minute precision (optional `:00` seconds). Leave `closed_at` empty for open tickets. Open tickets are measured through the required `--as-of` snapshot; closed tickets through `closed_at`, no later than that snapshot. Reversed dates and spans over 366 days are rejected.
- The clock counts only the overlap with **Monday–Friday, 09:00–17:00** in **Europe/Budapest** (override with `--timezone`, e.g. `UTC`). Overnight and weekend minutes do not count. The window uses the local timezone's daylight-saving offsets. No holidays, office closures, pause states or split shifts are modeled; a weekday public holiday counts as a working day. Non-UTC zones need IANA timezone data available to Python (usually supplied by Linux/macOS; on Windows, install `tzdata` if needed).
- The default priority targets and warning percentage stay numerically identical, but use **business minutes** in this mode. P4's 2,880 minutes are six full eight-hour shifts, not two calendar days. Reports have the same columns; SQLite's legacy `elapsed_minutes` column contains minutes measured by the selected clock. `sla_clock.json` records the settings and snapshot in business mode. Compare reports only when the clock settings match.
- In the [sample input](examples/business_hours.csv), two Network/P1 tickets open Friday at 16:30 and close Monday at 09:30 or 09:31, after the daylight-saving switch. The measured times are 60 and 61 minutes, so one meets SLA and the other breaches it. See the [matching report](example_business_output/sla_by_queue.csv) and [clock settings](example_business_output/sla_clock.json).

![Business-hours terminal output: six synthetic tickets loaded; Network P1 has one open warning and 50% closed SLA.](docs/screenshots/business-hours.png)

## Read the result

| File | What it contains |
| --- | --- |
| `quality.json` | Reconciliation: read = loaded + invalid + duplicates |
| `rejected.csv` | Original CSV line, ticket ID and rejection reason |
| `escalation_queue.csv` | Open tickets at risk or breached, with measured, target and signed remaining minutes |
| `sla_by_queue.csv` | Queue and priority counts, current breaches, open warnings, closed-ticket SLA rate |
| `tickets.sqlite` | Validated records and the SQL view with SLA classification |

The bundled `example_output/` contains the small summary files from the default demo, so you can inspect them without Python. With seed 42, 100,000 rows yielded 99,800 loaded rows, 40 invalid rows and 160 duplicate rows. Network/P3 had the largest **count** of open breaches (1,434); that does not make it the most urgent group. Network/P1 still had 340 and the model treats P1 as higher priority. The simulated Network queue was deliberately given longer durations; this is not evidence about real teams.

![Elapsed-mode terminal output: 100,000 synthetic rows read, 99,800 loaded; Network P3 has 1,434 open breaches.](docs/screenshots/elapsed-demo.png)

### How classification works

- By default P1/P2/P3/P4 targets are 60/240/1440/2880 minutes on the selected clock. Going **over** the target is a breach. For an open ticket, exactly at the target is still **at risk** but not breached; at-risk starts at the configured warning percentage (80% by default). A closed ticket exactly at the limit met its SLA.
- Closed SLA % = closed tickets within target / all valid closed tickets. No closed tickets means no rate, shown as a blank cell instead of 0%.
- CSV is processed incrementally and SQLite handles uniqueness on disk. One transaction per load; failure does not produce a completed summary. The seeded demo uses elapsed time; the project does not model ticket history, live integrations or distributed execution.
- Decisions are deliberately visible: `validate` in Python, classification in `sql/schema.sql`, aggregation in `sql/report.sql`. The generator's duration distribution is independent of the SLA target rules.

## P4 extension: 2,880-minute SLA

P4 is covered by the demo generator, validation, the SQLite classification view and the grouped report. The warning starts at **2,304 minutes** (80% of 2,880). An open P4 ticket is still “at risk” at exactly 2,880 minutes; at 2,881 it is breached. A closed ticket at 2,880 meets the SLA.

See [KEZDES_HU.md](KEZDES_HU.md) for a Hungarian walkthrough.

## Verification

See the [GitHub Actions test runs](https://github.com/Kiza120/Ticket-sla-pipeline/actions/workflows/tests.yml) for the automated run logs. The workflow tests pushes to `main` and pull requests targeting it, regenerates both sample reports, checks the full elapsed escalation export against its [SHA-256 checksum](example_output/escalation_queue.sha256), compares the business-hours export with the downloadable CSV, and checks that the dashboard data matches the samples.

Automated tests cover the original elapsed flow, P4 boundaries and the business clock: exact target, weekends, daylight-saving changes, invalid timestamps, snapshot validation, CLI examples, worklist ranking and exclusions, and configurable-rule boundaries. Browser tests cover import, validation and output parity with the CLI. A separate local elapsed-mode run checked 1,000,000 input rows: 998,000 accepted, 400 invalid, 1,600 duplicates. The report's group totals matched the accepted count and SQLite's integrity check passed. A volume test on one machine does not demonstrate distributed scalability.

## Possible extensions

- A holiday calendar that explicitly handles weekday holidays and exceptional working days.
- SLA pauses based on timestamped status changes, for example time spent waiting for a customer response.
