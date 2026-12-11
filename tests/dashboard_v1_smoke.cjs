const {readFileSync}=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const assert=require("node:assert/strict");
const dir=path.join(__dirname,"..","docs","dashboard");
const baseline=dir;
class Element {
  constructor(tag) {this.tag=tag;this.children=[];this.value="";this.listeners={};this.style={};}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=items;if(this.tag==="select")this.value=items[0]?.value || "";}
  addEventListener(event,fn){this.listeners[event]=fn;}
  setAttribute(){}
  querySelector(){return this.selectOption??=(new Element("option"));}
  fire(event, extra={}){return this.listeners[event]({target:this,preventDefault(){},...extra});}
}
const map=new Map();
for(const match of readFileSync(path.join(dir,"index.html"),"utf8").matchAll(/<(\w+)[^>]*id="([^"]+)"[^>]*>/g)){
  map.set(match[2],new Element(match[1]));
  map.get(match[2]).value=match[0].match(/\bvalue="([^"]*)"/)?.[1]??"";
}
const get=id=>map.get(id);
get("mode").value="elapsed";
const ctx=vm.createContext({document:{getElementById:get,createElement:tag=>new Element(tag)},TextDecoder, TypeError,
  Option:class{constructor(label,value){this.textContent=label;this.value=value;}}});
ctx.window=ctx;
for(const [folder,filename] of [[baseline,"data.js"],[baseline,"escalation-data.js"],[dir,"import.js"],[dir,"app.js"]])
  vm.runInContext(readFileSync(path.join(folder,filename),"utf8"),ctx);
const val=id=>get(id).textContent;
(async()=>{
  assert.equal(val("tickets"),"99,800");
  get("try-starter").fire("click");
  assert.equal(get("mode").value,"imported");
  assert.equal(val("tickets"),"6");
  assert.equal(val("risk"),"2");
  assert.equal(val("rate"),"50.00%");
  assert.match(val("context"),/Synthetic starter CSV/);
  get("rule-P1").value="120";get("rule-warning").value="50";get("rule-form").fire("submit");
  assert.equal(val("breaches"),"0");assert.equal(val("risk"),"2");
  get("rule-warning").value="101";get("rule-form").fire("submit");
  assert.match(val("rule-error"),/previous rules still apply/);assert.equal(val("risk"),"2");
  get("reset-rules").fire("click");assert.equal(val("breaches"),"1");assert.equal(get("rule-error").hidden,true);
  get("mode").value="business";get("mode").fire("change");
  assert.match(val("context"),/Holidays and SLA pauses/);
  assert.equal(get("rule-fields").disabled,true);
  const bytes=new TextEncoder().encode("ticket_id,queue,priority,status,elapsed_minutes\r\nQ,Networking,P1,open,62");
  get("csv-file").files=[{size:bytes.length,arrayBuffer:async()=>bytes.buffer}];
  await get("csv-file").fire("change");
  assert.match(val("context"),/^Local CSV/);assert.equal(val("tickets"),"1");
  assert.equal(val("rate"),"—");assert.equal(val("breaches"),"1");
  get("csv-file").files=[{size:1048577}];await get("csv-file").fire("change");
  assert.match(val("import-error"),/1 MiB/);assert.equal(val("tickets"),"1");
  get("clear-import").fire("click");assert.equal(get("mode").value,"elapsed");
  assert.equal(val("tickets"),"99,800");assert.equal(get("clear-import").disabled,true);
  console.log("Dashboard event-flow passed: starter, re-ranking, rules validation/reset, demo switching, local CSV, size limit, clear.");
})().catch(err=>{console.error(err);process.exitCode=1;});
