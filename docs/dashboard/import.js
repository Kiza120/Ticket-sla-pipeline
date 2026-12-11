/* Local-only elapsed-ticket parser and SLA calculations; no browser APIs here. */
"use strict";
((root, factory) => {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.SLA_LOCAL = api;
})(typeof globalThis === "object" ? globalThis : this, () => {
  const HEADER = ["ticket_id","queue","priority","status","elapsed_minutes"];
  const DEFAULTS = Object.freeze({targets:Object.freeze({P1:60,P2:240,P3:1440,P4:2880}),warningPercent:80});
  const STARTER_CSV = "ticket_id,queue,priority,status,elapsed_minutes\nP1-BREACH,Network,P1,open,82\nP1-DUE,Network,P1,open,60\nP1-WATCH,Network,P1,open,48\nP2-MET,Access,P2,closed,240\nP2-LATE,Access,P2,closed,241\nP3-OPEN,Devices,P3,open,500\n";
  const MAX_BYTES = 1024 * 1024, MAX_ROWS = 10000, MAX_MINUTES = 525600;
  const strip = s => s.replace(/^[\p{White_Space}\u001c-\u001f]+|[\p{White_Space}\u001c-\u001f]+$/gu,"");
  const cpCompare = (a,b) => {
    const aa = [...a], bb = [...b];
    for (let i=0;i<Math.min(aa.length,bb.length);i++) {
      const diff = aa[i].codePointAt(0)-bb[i].codePointAt(0);
      if (diff) return diff;
    }
    return aa.length-bb.length;
  };
  function csvRows(text) {
    const rows = [];
    let line=1, field="", row=[], state="start";
    function record() {
      if (rows.length >= MAX_ROWS + 1) throw new Error("CSV exceeds the 10,000 data-row limit.");
      if (row.length || state !== "start") row.push(field);
      rows.push({cells:row,line});
      field="";row=[];state="start";
    }
    for (let i=0;i<text.length;i++) {
      const c=text[i];
      if(c==="\n" || c==="\r"){
        const ending=c==="\r" && text[i+1]==="\n" ? (i++,"\r\n") : c;
        if(state==="quoted") field+=ending;
        else record();
        line++;
      } else if (state==="quoted") {
        if(c==='"') state="afterQuote";
        else field+=c;
      } else if(c===",") {
        row.push(field);field="";state="start";
      } else if(c==='"' && state==="start") {
        state="quoted";
      } else if(c==='"' && state==="afterQuote") {
        field+='"';state="quoted";
      } else if(state==="afterQuote" || c==='"') {
        throw new Error("Malformed quoting on CSV line "+line+".");
      } else {
        field+=c;state="unquoted";
      }
    }
    if(state==="quoted") throw new Error("Unclosed quoted field at CSV line "+line+".");
    if (row.length || state!=="start") record();
    return rows;
  }
  function minutes(value) {
    if (!/^[+-]?\p{Nd}(?:_?\p{Nd})*$/u.test(value)) return null;
    const canonical = [...value].map(c=>{
      if (c==="_") return "";
      if (c==="+"||c==="-") return c;
      let code=c.codePointAt(0), zero=code;
      while (/\p{Nd}/u.test(String.fromCodePoint(zero-1))) zero--;
      return String((code-zero)%10);
    }).join("");
    const parsed=Number(canonical);
    return Number.isInteger(parsed) && parsed>=0 && parsed<=MAX_MINUTES ? parsed : null;
  }
  function parseElapsedCsv(text) {
    if(typeof text!=="string") throw new Error("CSV must be UTF-8 text.");
    const [header,...rows]=csvRows(text.replace(/^\ufeff/,""));
    if(!header || header.cells.length!==HEADER.length || !HEADER.every((v,i)=>v===header.cells[i]))
      throw new Error("Expected elapsed CSV header: "+HEADER.join(","));
    const quality={read:rows.length,loaded:0,invalid:0,duplicates:0}, seen=new Set(), tickets=[], rejected=[];
    for (const {cells,line} of rows) {
      const [id,queue,rawPriority,rawStatus,duration]=cells.map(strip);
      const priority=rawPriority?.toUpperCase(), status=rawStatus?.toLowerCase();
      const elapsed=duration===undefined ? null : minutes(duration);
      let reason=null;
      if(cells.length!==HEADER.length) reason="wrong_column_count";
      else if(!id||!queue) reason="missing_id_or_queue";
      else if(!Object.hasOwn(DEFAULTS.targets,priority)||!(status==="open"||status==="closed")) reason="unknown_priority_or_status";
      else if(elapsed===null) reason="invalid_elapsed_minutes";
      else if(seen.has(id)) reason="duplicate_ticket_id";
      if(reason) {
        quality[reason==="duplicate_ticket_id" ? "duplicates" : "invalid"]++;
        rejected.push({line,reason});
      } else {
        seen.add(id);tickets.push({id,queue,priority,status,elapsed});quality.loaded++;
      }
    }
    return {tickets,quality,rejected};
  }
  function getRules(targets, warningPercent) {
    const value=(x,max,label)=>{
      const s=String(x);
      if(!/^\d+$/.test(s)||Number(s)<1||Number(s)>max) throw new Error(label+" must be a whole number from 1 to "+max+".");
      return Number(s);
    };
    return {targets:Object.fromEntries(Object.keys(DEFAULTS.targets).map(p=>[p,value(targets[p],MAX_MINUTES,p+" target")])),
            warningPercent:value(warningPercent,100,"Warning percent")};
  }
  function buildView(parsed,rules=DEFAULTS) {
    const groups=new Map(), escalations=[];
    for(const {id,queue,priority,status,elapsed} of parsed.tickets) {
      const key=JSON.stringify([queue,priority]);
      if(!groups.has(key)) groups.set(key,{queue,priority,tickets:0,open_tickets:0,open_at_risk:0,open_breaches:0,closed_tickets:0,closed_breaches:0});
      const g=groups.get(key),target=rules.targets[priority],remaining=target-elapsed;
      const breached=remaining<0,atRisk=!breached && elapsed*100>=target*rules.warningPercent;
      g.tickets++;
      if(status==="open"){
        g.open_tickets++;
        if(breached) g.open_breaches++;
        if(atRisk) g.open_at_risk++;
        if(breached||atRisk) escalations.push([id,queue,priority,remaining]);
      }else{
        g.closed_tickets++;
        if(breached) g.closed_breaches++;
      }
    }
    const rows=[...groups.values()].sort((a,b)=>b.open_breaches-a.open_breaches ||
      b.open_at_risk-a.open_at_risk || cpCompare(a.queue,b.queue) || cpCompare(a.priority,b.priority));
    for(const r of rows) {
      r.closed_sla_pct=r.closed_tickets ? Math.floor((10000*(r.closed_tickets-r.closed_breaches)+r.closed_tickets/2)/r.closed_tickets)/100 : null;
    }
    escalations.sort((a,b)=>cpCompare(a[2],b[2]) || a[3]-b[3] || cpCompare(a[0],b[0]));
    return {quality:parsed.quality,rows,escalations};
  }
  return {HEADER,STARTER_CSV,MAX_BYTES,MAX_ROWS,DEFAULTS,parseElapsedCsv,getRules,buildView};
});
