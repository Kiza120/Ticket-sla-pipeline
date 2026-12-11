"use strict";

// Run from the repository root with Node 18+ and Python 3.10+:
// node tests/parity.cjs
// PYTHON can override the interpreter; positional paths support isolated staging.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { mkdtempSync, readFileSync, rmSync, writeFileSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join, resolve } = require("node:path");

const root = resolve(__dirname, "..");
const cliDir = process.argv[2] ? resolve(process.argv[2]) : root;
const corePath = process.argv[3] ? resolve(process.argv[3]) : join(root, "docs", "dashboard", "import.js");
const python = process.env.PYTHON || "python";
const { parseElapsedCsv, getRules, buildView } = require(corePath);

const text = [
  "ticket_id,queue,priority,status,elapsed_minutes",
  "late,Network,P1,open,61",
  "due,Network,P1,open,60",
  'a,"Access, Desk",p1,OPEN,48',
  "z,Network,P1,open,48",
  "early,Network,P1,open,47",
  "custom-edge,Network,P1,open,38",
  "custom-safe,Network,P1,open,37",
  "p2,Devices,P2,open,240",
  "p2-safe,Devices,P2,open,191",
  "p3,Network,P3,open,1000",
  "p4,Devices,P4,open,2890",
  "closed-exact,Network,P1,closed,60",
  "closed-late,Network,P1,closed,61",
  "closed-early,Network,P1,closed,47",
  "closed-p2,Devices,P2,closed,240",
  "negative,Network,P1,open,-1",
  "bad-state,Access,P1,pending,0",
  "a,Access,P4,open,10",
].join("\r\n") + "\r\n";

const scenarios = [
  {
    label: "default",
    config: { targets: { P1: 60, P2: 240, P3: 1440, P4: 2880 }, warning_percent: 80 },
    ids: ["late", "due", "a", "z", "p2", "p4"],
    balance: [-1, 0, 12, 12, 0, -10],
    p1Closed: 66.67,
    p2Closed: 100,
  },
  {
    label: "custom",
    config: { targets: { P1: 50, P2: 200, P3: 1000, P4: 3000 }, warning_percent: 75 },
    ids: ["late", "due", "a", "z", "early", "custom-edge", "p2", "p2-safe", "p3", "p4"],
    balance: [-11, -10, 2, 2, 3, 12, -40, 9, 0, 110],
    p1Closed: 33.33,
    p2Closed: 0,
  },
];

const csvJson = [
  "import csv, json, sys",
  "with open(sys.argv[1], newline='', encoding='utf-8') as file:",
  "    print(json.dumps(list(csv.DictReader(file))))",
].join("\n");

const summaryNumbers = [
  "tickets", "open_tickets", "open_at_risk", "open_breaches",
  "closed_tickets", "closed_breaches", "closed_sla_pct",
];
function csvRows(path) {
  return JSON.parse(execFileSync(python, ["-c", csvJson, path], { encoding: "utf8" }));
}

const dir = mkdtempSync(join(tmpdir(), "ticket-sla-parity-"));
try {
  const input = join(dir, "tickets.csv");
  writeFileSync(input, text, "utf8");

  const parsed = parseElapsedCsv(text);
  assert.deepEqual(parsed.quality, { read: 18, loaded: 15, invalid: 2, duplicates: 1 });
  for (const { label, config, ids, balance, p1Closed, p2Closed } of scenarios) {
    const rules = getRules(config.targets, config.warning_percent);
    const view = buildView(parsed, rules);
    if (label === "default") assert.deepEqual(buildView(parsed), view, "Implicit browser rules differ");

    const output = join(dir, label);
    const args = ["pipeline.py", "run", "--input", input, "--out", output];
    if (label === "custom") {
      const policy = join(dir, "rules.json");
      writeFileSync(policy, JSON.stringify(config), "utf8");
      args.push("--rules", policy);
    }
    execFileSync(python, args, { cwd: cliDir, stdio: "pipe" });

    assert.deepEqual(view.quality, JSON.parse(readFileSync(join(output, "quality.json"), "utf8")), label + " quality");
    const rejects = csvRows(join(output, "rejected.csv"));
    assert.deepEqual(parsed.rejected, rejects.map(r => ({ line: Number(r.csv_line), reason: r.reason })), label + " rejects");
    assert.deepEqual(rejects.map(r => [r.ticket_id, r.reason]), [
      ["negative", "invalid_elapsed_minutes"],
      ["bad-state", "unknown_priority_or_status"],
      ["a", "duplicate_ticket_id"],
    ]);

    const summary = csvRows(join(output, "sla_by_queue.csv")).map(row => {
      for (const key of summaryNumbers) row[key] = row[key] === "" ? null : Number(row[key]);
      return row;
    });
    assert.deepEqual(view.rows, summary, label + " grouped report and display order");
    assert.equal(view.rows.find(r => r.queue === "Network" && r.priority === "P1").closed_sla_pct, p1Closed);
    assert.equal(view.rows.find(r => r.queue === "Devices" && r.priority === "P2").closed_sla_pct, p2Closed);
    assert.equal(view.rows.find(r => r.queue === "Access, Desk").closed_sla_pct, null);

    const escalation = csvRows(join(output, "escalation_queue.csv"));
    assert.deepEqual(view.escalations, escalation.map(r => [r.ticket_id, r.queue, r.priority, Number(r.remaining_minutes)]),
      label + " ranked escalation worklist");
    assert.deepEqual(escalation.map(r => r.ticket_id), ids);
    assert.deepEqual(escalation.map(r => Number(r.remaining_minutes)), balance);
    for (const row of escalation) {
      const ticket = parsed.tickets.find(t => t.id === row.ticket_id);
      assert.equal(Number(row.measured_minutes), ticket.elapsed);
      assert.equal(Number(row.target_minutes), config.targets[ticket.priority]);
      assert.equal(row.sla_state, Number(row.remaining_minutes) < 0 ? "breached" : "at_risk");
    }
    console.log("Browser / CLI parity passed: " + label + " SLA rules");
  }
} finally {
  rmSync(dir, { recursive: true, force: true });
}
