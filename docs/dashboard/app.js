"use strict";
(() => {
  const get = id => document.getElementById(id);
  const number = new Intl.NumberFormat("en");
  const count = n => number.format(n);
  const pct = n => n == null ? "—" : n.toFixed(2) + "%";
  const set = (id, value) => { get(id).textContent = value; };
  const make = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text !== null && text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const modes = window.SLA_DATA;
  const worklist = window.SLA_QUEUE;
  const local = window.SLA_LOCAL;
  let parsed = null, imported = null, starterMode = false, rules = local?.DEFAULTS, importSequence = 0;
  if (!modes || !modes.elapsed || !modes.business || !worklist || !local) {
    get("error").hidden = false;
    return;
  }
  const filters = ["queue", "priority"];
  const view = mode => mode === "imported" ? imported : modes[mode];
  function refreshFilters(rows) {
    for (const field of filters) {
      const current = get(field).value;
      const options = [...new Set(rows.map(r => r[field]))].sort();
      const label = field === "queue" ? "All queues" : "All priorities";
      get(field).replaceChildren(new Option(label, ""), ...options.map(value => new Option(value, value)));
      if (options.includes(current)) get(field).value = current;
    }
  }
  const sum = (rows, key) => rows.reduce((a, r) => a + r[key], 0);
  function paintWorklist(mode, total) {
    const sample = mode === "imported" ? imported.escalations : worklist.samples[mode];
    const rows = sample.filter(([, queue, priority]) =>
      (!get("queue").value || get("queue").value === queue) &&
      (!get("priority").value || get("priority").value === priority)
    ).slice(0, worklist.limit);
    set("worklist-count", total ? `Showing ${rows.length} of ${count(total)} open escalations` : "No open escalations in this view");
    set("worklist-clock", mode === "business" ?
      "Business minutes at the sample snapshot. This is not a running countdown." :
      mode === "imported" ? "Elapsed minutes from the local file and your applied rules. This is not a running countdown." :
      "Elapsed minutes from the synthetic report. This is not a running countdown.");
    const table = rows.map(([id, queue, priority, remaining], index) => {
      const row = make("tr"), stateCell = make("td");
      const state = remaining < 0 ? ["Breached","late"] : remaining === 0 ? ["Due now","due"] : ["At risk","risk"];
      const balance = remaining < 0 ? `${count(-remaining)} min overdue` : remaining === 0 ? "0 min" : `${count(remaining)} min left`;
      stateCell.append(make("span", state[0], `worklist-state ${state[1]}`));
      const ticket = make("th", id, "ticket-id");
      ticket.scope = "row";
      row.append(make("td", index + 1), ticket, make("td", queue), make("td", priority),
                 stateCell, make("td", balance, "sla-balance"));
      return row;
    });
    if (!table.length) {
      const row = make("tr"), cell = make("td", "No open tickets are at risk or breached for these filters.");
      cell.colSpan = 6; row.append(cell); table.push(row);
    }
    get("worklist-rows").replaceChildren(...table);
  }
  function paint() {
    const mode = get("mode").value;
    const source = view(mode);
    if (!source) return;

    const records = source.rows.filter(r => filters.every(f => !get(f).value || get(f).value === r[f]));
    if (mode === "business") {
      const c = source.clock;
      set("context", `Timestamp-based sample · ${c.workdays[0]}–${c.workdays.at(-1)} ${c.shift_start}–${c.shift_end}, ${c.timezone} · Snapshot ${c.as_of_utc.slice(0,16).replace("T"," ")} UTC. Holidays and SLA pauses not modeled.`);
    } else if (mode === "imported") {
      const targets = Object.entries(rules.targets).map(([p,t]) => p+" "+count(t)).join(" · ");
      set("context", (starterMode?"Synthetic starter CSV":"Local CSV")+" · Elapsed time · Targets (min): "+targets+" · Warning at "+rules.warningPercent+"%.");
    } else {
      set("context", "Seeded synthetic sample · Each supplied duration counts in full, including nights and weekends.");
    }
    const tickets = sum(records,"tickets"), breach = sum(records,"open_breaches"), risk = sum(records,"open_at_risk");
    const closed = sum(records,"closed_tickets"), met = closed - sum(records,"closed_breaches");
    const rate = closed ? pct(100 * met / closed) : "—";
    set("risk-detail", `At ${mode === "imported" ? rules.warningPercent : 80}–100% of target`);
    set("tickets",count(tickets));set("breaches",count(breach));set("risk",count(risk));set("rate",rate);
    set("closed-detail",closed ? `${count(met)} of ${count(closed)} closed tickets` : "No closed tickets");
    set("summary", `${count(tickets)} tickets; ${count(breach)} open ${breach === 1 ? "breach" : "breaches"}; ${count(risk)} open at risk; ${closed ? rate + " of closed tickets within SLA" : "no closed tickets"}.`);
    paintWorklist(get("mode").value, breach + risk);
    get("quality").replaceChildren(...[
      ["Rows read","read"],["Validated","loaded"],["Invalid","invalid"],["Duplicate IDs","duplicates"]
    ].map(([label,key]) => { const d = make("div"); d.append(make("dt",label),make("dd",count(source.quality[key])));return d; }));
    const queueTotals = new Map();
    for (const r of records) {
      if (!queueTotals.has(r.queue)) queueTotals.set(r.queue,{queue:r.queue,b:0,r:0});
      const q=queueTotals.get(r.queue);q.b+=r.open_breaches;q.r+=r.open_at_risk;
    }
    const queues = [...queueTotals.values()].sort((a,b)=>b.b-a.b || b.r-a.r || a.queue.localeCompare(b.queue));
    const max = Math.max(1,...queues.map(x => x.b+x.r));
    get("chart").replaceChildren(...queues.slice(0,30).map(x => {
      const row = make("div",null,"chart-row"), label = make("div",null,"chart-label");
      label.append(make("strong",x.queue),make("span",`${count(x.b)} breached · ${count(x.r)} at risk`));
      const track = make("div",null,"track");
      track.setAttribute("aria-hidden","true");
      for (const [value,cls] of [[x.b,"red-bg"],[x.r,"amber-bg"]]) {
        const bar = make("span",null,cls);bar.style.width=(100*value/max)+"%";track.append(bar);
      }
      row.append(label,track);return row;
    }));
    if (queues.length>30) get("chart").append(make("p","Showing the first 30 queues. Filter by queue to inspect others."));
    if (!queues.length) get("chart").append(make("p","No tickets match these filters."));
    get("group-limit").hidden = records.length<=100;
    set("group-limit", "Showing the first 100 groups. Filter by queue or priority to inspect others.");
    const table = records.slice(0,100).map(r => {
      const row = make("tr");
      row.append(...[r.queue,r.priority,count(r.tickets),count(r.open_breaches),count(r.open_at_risk),pct(r.closed_sla_pct)].map(v=>make("td",v)));
      return row;
    });
    if (!table.length) {const row=make("tr"), cell=make("td","No matching rows");cell.colSpan=6;row.append(cell);table.push(row);}
    get("rows").replaceChildren(...table);
    get("report").hidden = false;
  }
  function showMode() {
    const source = view(get("mode").value);
    if (!source) return;
    get("rule-fields").disabled = get("mode").value !== "imported";
    refreshFilters(source.rows);
    paint();
  }
  function changeMode(mode) {
    get("queue").value="";
    get("priority").value="";
    get("mode").value=mode;
    showMode();
  }
  const alert = (id,message="") => {
    set(id,message);
    get(id).hidden=!message;
  };
  function resetRules() {
    rules = local.DEFAULTS;
    for (const [p,v] of Object.entries(rules.targets)) get("rule-"+p).value=v;
    get("rule-warning").value=rules.warningPercent;
    alert("rule-error");
  }
  function loadCsv(text, isStarter) {
    const next=local.parseElapsedCsv(text);
      const nextView=local.buildView(next,rules);
    starterMode=isStarter;
      parsed=next;
      imported=nextView;
      get("mode").querySelector('[value="imported"]').disabled=false;
      changeMode("imported");
      const q=parsed.quality;
      const example=parsed.rejected.slice(0,3).map(r=>"line "+r.line+": "+r.reason.replaceAll("_"," ")).join("; ");
      set("import-status",count(q.loaded)+" accepted · "+count(q.invalid)+" invalid · "+count(q.duplicates)+" duplicates. "+
        (!q.loaded?"No valid tickets found. ":"")+(example?"First rejected rows: "+example+".":""));
  }
  get("csv-file").addEventListener("change",async event=>{
    const token=++importSequence, file=event.target.files?.[0];
    alert("import-error");
    if (!file) return;
    get("clear-import").disabled=false;
    set("import-status","Reading the selected file…");
    try {
      if (file.size>local.MAX_BYTES) throw new Error("CSV exceeds the 1 MiB file limit.");
      const text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
      if (token!==importSequence) return;
      loadCsv(text, false);
    } catch (error) {
      if (token!==importSequence) return;
      get("csv-file").value="";
      set("import-status",imported?"Previous local data kept.":"");
      get("clear-import").disabled=!imported;
      alert("import-error",(error instanceof TypeError ? "The selected file could not be read as UTF-8 CSV." : error.message));
    }
  });
  get("try-starter").addEventListener("click",()=>{
    importSequence++;
    get("csv-file").value="";
    get("clear-import").disabled=false;
    alert("import-error");
    loadCsv(local.STARTER_CSV, true);
  });
  get("clear-import").addEventListener("click",()=>{
    const active=get("mode").value==="imported";
    importSequence++;parsed=null;imported=null;starterMode=false;resetRules();
    get("csv-file").value="";
    get("mode").querySelector('[value="imported"]').disabled=true;
    get("clear-import").disabled=true;
    alert("import-error");
    set("import-status","Local file and rules cleared.");
    if (active) changeMode("elapsed");
  });
  get("rule-form").addEventListener("submit",event=>{
    event.preventDefault();
    if (!parsed || get("mode").value!=="imported") return;
    try {
      const next=local.getRules(Object.fromEntries(Object.keys(local.DEFAULTS.targets).map(p=>[p,get("rule-"+p).value])),get("rule-warning").value);
      const view=local.buildView(parsed,next);
      rules=next;
      imported=view;
      alert("rule-error");
      paint();
    } catch(error) {
      alert("rule-error",error.message+" The previous rules still apply.");
    }
  });
  get("reset-rules").addEventListener("click",()=>{
    if (!parsed || get("mode").value!=="imported") return;
    resetRules();imported=local.buildView(parsed,rules);paint();
  });
  get("mode").addEventListener("change",showMode);
  filters.forEach(id=>get(id).addEventListener("change",paint));
  refreshFilters(modes.elapsed.rows);
  paint();
})();
