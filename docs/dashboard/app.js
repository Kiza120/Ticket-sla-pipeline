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
  if (!modes || !modes.elapsed || !modes.business) {
    get("error").hidden = false;
    return;
  }
  const filters = ["queue", "priority"];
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
  function paint() {
    const isBusiness = get("mode").value === "business";
    const source = modes[get("mode").value];
    const records = source.rows.filter(r => filters.every(f => !get(f).value || get(f).value === r[f]));
    if (isBusiness) {
      const c = source.clock;
      set("context", `Timestamp-based sample · ${c.workdays[0]}–${c.workdays.at(-1)} ${c.shift_start}–${c.shift_end}, ${c.timezone} · Snapshot ${c.as_of_utc.slice(0,16).replace("T"," ")} UTC. Holidays and SLA pauses not modeled.`);
    } else {
      set("context", "Seeded synthetic sample · Each supplied duration counts in full, including nights and weekends.");
    }
    const tickets = sum(records,"tickets"), breach = sum(records,"open_breaches"), risk = sum(records,"open_at_risk");
    const closed = sum(records,"closed_tickets"), met = closed - sum(records,"closed_breaches");
    const rate = closed ? pct(100 * met / closed) : "—";
    set("tickets",count(tickets));set("breaches",count(breach));set("risk",count(risk));set("rate",rate);
    set("closed-detail",closed ? `${count(met)} of ${count(closed)} closed tickets` : "No closed tickets");
    set("summary", `${count(tickets)} tickets; ${count(breach)} open breaches; ${count(risk)} open at risk; ${closed ? rate + " of closed tickets within SLA" : "no closed tickets"}.`);
    get("quality").replaceChildren(...[
      ["Rows read","read"],["Validated","loaded"],["Invalid","invalid"],["Duplicate IDs","duplicates"]
    ].map(([label,key]) => { const d = make("div"); d.append(make("dt",label),make("dd",count(source.quality[key])));return d; }));
    const queues = [...new Set(records.map(r => r.queue))].map(queue => {
      const rows = records.filter(r=>r.queue===queue);
      return {queue,b:sum(rows,"open_breaches"),r:sum(rows,"open_at_risk")};
    }).sort((a,b)=>b.b-a.b || b.r-a.r || a.queue.localeCompare(b.queue));
    const max = Math.max(1,...queues.map(x => x.b+x.r));
    get("chart").replaceChildren(...queues.map(x => {
      const row = make("div",null,"chart-row"), label = make("div",null,"chart-label");
      label.append(make("strong",x.queue),make("span",`${count(x.b)} breached · ${count(x.r)} at risk`));
      const track = make("div",null,"track");
      track.setAttribute("aria-hidden","true");
      for (const [value,cls] of [[x.b,"red-bg"],[x.r,"amber-bg"]]) {
        const bar = make("span",null,cls);bar.style.width=(100*value/max)+"%";track.append(bar);
      }
      row.append(label,track);return row;
    }));
    if (!queues.length) get("chart").append(make("p","No tickets match these filters."));
    const table = records.slice().sort((a,b)=>b.open_breaches-a.open_breaches || b.open_at_risk-a.open_at_risk || a.queue.localeCompare(b.queue) || a.priority.localeCompare(b.priority)).map(r => {
      const row = make("tr");
      row.append(...[r.queue,r.priority,count(r.tickets),count(r.open_breaches),count(r.open_at_risk),pct(r.closed_sla_pct)].map(v=>make("td",v)));
      return row;
    });
    if (!table.length) {const row=make("tr"), cell=make("td","No matching rows");cell.colSpan=6;row.append(cell);table.push(row);}
    get("rows").replaceChildren(...table);
    get("report").hidden = false;
  }
  get("mode").addEventListener("change",()=>{refreshFilters(modes[get("mode").value].rows);paint();});
  filters.forEach(id=>get(id).addEventListener("change",paint));
  refreshFilters(modes.elapsed.rows);
  paint();
})();
