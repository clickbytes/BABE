import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

class Node {
  constructor(tagName) {
    this.tagName = tagName;
    this.children = [];
    this.style = {};
    this.attributes = {};
    this.handlers = {};
    this.selectedOptions = [{textContent:"Reference"}];
  }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(name,value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name]; }
  addEventListener(name,handler) { this.handlers[name] = handler; }
  setCustomValidity() {}
  reportValidity() {}
  focus() { this.focused = true; }
  click() { this.onclick?.(); }
  querySelectorAll(selector) {
    const [tag, attribute] = selector.replace("]","").split("[");
    return this.children.flatMap(node => [
      ...(node.tagName === tag && (!attribute || Object.hasOwn(node.attributes,attribute)) ? [node] : []),
      ...(node.querySelectorAll?.(selector) || [])
    ]);
  }
  querySelector(tag) { return this.querySelectorAll(tag)[0]; }
  createTHead() { return this.container("thead"); }
  createTBody() { return this.container("tbody"); }
  insertRow() { return this.container("tr"); }
  insertCell() { return this.container("td"); }
  container(tag) {
    const node = new Node(tag);
    this.append(node);
    return node;
  }
}

const ids = new Map();
function get(id) {
  if (!ids.has(id)) ids.set(id,new Node(id));
  return ids.get(id);
}
function text(node) {
  return [node.textContent,...(node.children || []).map(text)].filter(Boolean).join(" ");
}

const input = process.argv[2] || "dist/atlas.html";
const local = /^http:\/\/127\.0\.0\.1:[0-9]+\/$/.test(input) ? new URL(input) : null;
const html = local ? await (await fetch(local)).text() : fs.readFileSync(input,"utf8");
assert.doesNotMatch(html,/<(?:script|link|img|iframe)\b[^>]+(?:src|href)\s*=\s*["'](?:https?:)?\/\//i);
const embedded = html.match(/<script\b[^>]*\bid=["']atlas-data["'][^>]*>([\s\S]*?)<\/script>/i);
const client = html.match(/<script>([\s\S]*?)<\/script>/i);
assert.ok(embedded && client,"expected embedded data and inline client");
const dataset = JSON.parse(embedded[1]);
assert.equal(dataset.elements.length,118);
assert.ok(dataset.nuclides.length > 3000);
get("atlas-data").textContent = embedded[1];
get("find").value = "";
get("question").value = "";
let downloaded;
const context = {
  document:{
    getElementById:get,
    createElement:tag => new Node(tag),
    createElementNS:(_,tag) => new Node(tag),
    createTextNode:textContent => ({textContent})
  },
  Blob,
  URL:{createObjectURL:blob => { downloaded = blob; return "blob:test"; },revokeObjectURL() {}},
  setTimeout:handler => handler(),
  fetch:(path, options) => {
    assert.ok(local,"offline export attempted a network request");
    const url = new URL(path,local);
    assert.equal(url.origin,local.origin);
    return fetch(url,{...options,headers:{...options?.headers,Origin:local.origin}});
  }
};
const run = source => vm.runInNewContext(source,context);
run(client[1]);
assert.equal(run("LOCAL"),Boolean(local));

get("sulfur").click();
assert.equal(run("guideTarget"),"Z16");
function comparisonRows() {
  const [header,...records] = String(run("comparisonCsv()")).trimEnd().split("\r\n").map(row => row.split(","));
  return new Map(records.map(row => {
    const mapped = Object.fromEntries(header.map((name,index) => [name,row[index]]));
    return [mapped.object,mapped];
  }));
}
const maskedComparison = comparisonRows();
assert.equal(maskedComparison.get("Z16").reference,"");
assert.equal(maskedComparison.get("Z16").reference_minus_prediction,"");
assert.equal(maskedComparison.get("Z16").reference_sha256,dataset.sources.ionization.sha256);
assert.equal(maskedComparison.get("Z16").primary_model,"period-above-step/1");
assert.equal(maskedComparison.get("Z17").prediction,"");
assert.equal(maskedComparison.get("Z17").prediction_status,"hidden_input");
assert.equal(maskedComparison.get("Z17").alternative_prediction,"");
assert.ok(Number(maskedComparison.get("Z17").reference) > 0);
run('choose(atoms.find(row => row.z === 17))');
assert.equal(run("session().prediction"),null);
get("sulfur").click();
context.oldSession = JSON.parse(JSON.stringify(run("session()")));
delete context.oldSession.state.guideTarget;
delete context.oldSession.state.userPrediction;
delete context.oldSession.study;
get("guide-target").onchange({target:{value:"Z13"}});
assert.equal(run("key(selected)"),"Z13");
assert.equal(run("session().result.reference"),null);
get("guide-prediction").valueAsNumber = 6.125;
get("guide-commit").click();
assert.equal(run("session().state.userPrediction"),6.125);
get("reveal").click();
assert.equal(run("session().state.reveals[0]"),"Z13");
assert.ok(run("session().result.reference") > 0);
assert.match(text(get("experiment")),/Reference minus your forecast/);
assert.match(text(get("experiment")),/Paired comparison/);
const revealedComparison = comparisonRows();
assert.ok(Number(revealedComparison.get("Z13").reference) > 0);
assert.equal(revealedComparison.get("Z14").alternative_prediction,revealedComparison.get("Z13").reference);
get("guide-prediction").valueAsNumber = 20;
get("guide-commit").click();
assert.equal(run("session().state.userPrediction"),6.125);

const chart = () => get("chart").children[0];
assert.match(chart().getAttribute("aria-label"),/Atomic number Z/);
get("atom-axis").handlers.change({target:{value:"group"}});
assert.match(chart().getAttribute("aria-label"),/Periodic table group/);
const periodLegend = get("chart").children.find(node => node.getAttribute("aria-label") === "Plotted periods");
assert.match(text(periodLegend),/Period 2.*Period 3/);
assert.notEqual(periodLegend.querySelectorAll("span")[1].style.backgroundColor,periodLegend.querySelectorAll("span")[2].style.backgroundColor);
get("quantity").handlers.change({target:{value:"residual"}});
assert.ok(!get("chart").children.some(node => node.getAttribute("aria-label") === "Plotted periods"));
get("quantity").handlers.change({target:{value:"reference"}});
get("atom-axis").handlers.change({target:{value:"period"}});
assert.match(chart().getAttribute("aria-label"),/Periodic table period/);
assert.equal(run("key(selected)"),"Z13");
get("study-cohort").value = "  Period-3 transfer comparisons  ";
get("study-criterion").value = "Largest absolute error";
get("study-falsifier").value = "The difference disappears on new reference data";
get("download-session").click();
context.saved = JSON.parse(await downloaded.text());
assert.equal(context.saved.dataset,dataset.fingerprint);
assert.deepEqual(context.saved.study,{
  cohort:"Period-3 transfer comparisons", criterion:"Largest absolute error",
  falsifier:"The difference disappears on new reference data"
});
run("replay(oldSession)");
assert.equal(run("guideTarget"),"Z16");
assert.equal(get("study-cohort").value,"");
assert.equal(get("study-criterion").value,"");
assert.equal(get("study-falsifier").value,"");
run("replay(saved)");
assert.equal(run("guideTarget"),"Z13");
assert.equal(run("atomAxis"),"period");
assert.equal(run("session().state.userPrediction"),6.125);
assert.equal(get("study-cohort").value,context.saved.study.cohort);
assert.equal(get("study-criterion").value,context.saved.study.criterion);
assert.equal(get("study-falsifier").value,context.saved.study.falsifier);
context.stale = {...context.saved,dataset:"0".repeat(64)};
assert.throws(() => run("replay(stale)"),new RegExp("python -m atlas serve --dataset "+context.stale.dataset));
context.saved.state.reveals = ["Z16"];
assert.throws(() => run("replay(saved)"),/unsupported/);

get("pin").click();
get("deuteron").click();
assert.equal(run("key(selected)"),"Z1N1");
assert.equal(run("key(pinned)"),"Z13");
assert.ok(Math.abs(run("session().prediction")+4.44) < 0.02);
assert.ok(Math.abs(run("session().result.reference")-2.22) < 0.02);
assert.match(text(get("object")),/Same formula refitted at A ≥ 60/);
assert.match(text(get("object")),/Outside the C-0031 fit · A = 2–15/);
assert.match(text(get("object")),/Comparable nuclei 64/);
const pairedLight = dataset.nuclides.filter(row => row.a >= 2 && row.a <= 15 && row.status === "measured"
  && [row.b,row.prediction,row.heavy_fit_prediction].every(Number.isFinite));
assert.ok(pairedLight.length > 0);
assert.ok(text(get("object")).includes(pairedLight.length+" measured nuclei have both predictions"));
assert.match(text(get("object")),/Median absolute error, A ≥ 16 fit/);
assert.match(text(get("object")),/Median absolute error, A ≥ 60 fit/);
assert.ok(chart().querySelectorAll("circle").some(node => text(node).startsWith("H-1: 0")));
get("quantity").handlers.change({target:{value:"residual"}});
const missingMarker = chart().querySelectorAll("g").find(node => text(node).startsWith("H-1: Unavailable"));
assert.ok(missingMarker?.querySelector("path"));
assert.match(text(get("chart")),/hollow circle with a cross/);
get("quantity").handlers.change({target:{value:"reference"}});
const isotopeChain = () => get("object").querySelector("details[data-isotope-chain]");
assert.match(text(isotopeChain()),/Isotopic chain of H/);
assert.match(text(isotopeChain()),/H-2 \(selected\)/);
assert.equal(isotopeChain().querySelectorAll("polyline").length,0);
isotopeChain().open = true;
assert.match(text(chart()),/A = 16 fit boundary/);
assert.doesNotMatch(text(get("chart")),/Shell-count contrasts/);
get("shell-guides").handlers.change({target:{checked:true}});
assert.match(text(chart()),/N 126/);
assert.match(text(chart()),/Z 82/);
assert.match(text(chart()),/A = 16 fit boundary/);
assert.match(text(get("chart")),/Shell-count contrasts/);
assert.match(text(get("chart")),/N = 20 contrast is negative/);
assert.equal(run("session().state.shellGuides"),true);
run('view="3d";render()');
assert.match(text(chart()),/Binding \(MeV\/nucleon\)/);
get("nuclear-unit").handlers.change({target:{value:"total"}});
assert.equal(isotopeChain().open,true);
assert.match(text(chart()),/Binding \(MeV total\)/);
assert.equal(run("session().state.nuclearUnit"),"total");
assert.equal(run("key(selected)"),"Z1N1");
assert.equal(run("key(pinned)"),"Z13");
get("quantity").handlers.change({target:{value:"model"}});
const firstIsotope = isotopeChain().querySelector("tbody").querySelector("tr").querySelectorAll("td");
assert.equal(firstIsotope[0].textContent,"H-1");
assert.equal(firstIsotope[2].textContent,"Unavailable");
assert.equal(firstIsotope[3].textContent,"Unavailable");
const hydrogenCsv = comparisonRows().get("Z1N0");
assert.equal(hydrogenCsv.reference,"0");
assert.equal(hydrogenCsv.prediction,"");
assert.equal(hydrogenCsv.prediction_status,"unavailable");
get("quantity").handlers.change({target:{value:"reference"}});
const before = chart().querySelector("circle").getAttribute("cx");
get("angle").handlers.input({target:{value:"99"}});
assert.notEqual(chart().querySelector("circle").getAttribute("cx"),before);

function search(query) {
  get("find").value = query;
  get("find").handlers.input();
}
function searchKey(key) {
  let handled = false;
  get("find").handlers.keydown({key,preventDefault:() => { handled = true; }});
  return handled;
}
for (const alias of ["Ca-40","40Ca","Calcium 40"]) {
  search(alias);
  assert.equal(get("map").querySelectorAll("button").length,1);
  assert.ok(searchKey("Enter"));
  assert.equal(run("key(selected)"),"Z20N20");
  assert.equal(get("map").querySelector("button").focused,true);
}
assert.equal(run("key(pinned)"),"Z13");
assert.equal(run("view"),"3d");
assert.equal(run("nuclearUnit"),"total");
assert.ok(searchKey("Escape"));
assert.equal(get("find").value,"");
assert.ok(get("map").querySelectorAll("button").length > 1);
search("20");
assert.ok(searchKey("Enter"));
assert.equal(run("key(selected)"),"Z20");
assert.match(get("selection-status").textContent,/Selected Calcium/);
assert.equal(run("key(pinned)"),"Z13");
search("999");
assert.equal(searchKey("Enter"),false);

if (local) {
  const question = "Czy różnica wynika z doboru jąder?";
  get("question").value = question;
  await get("save-session").onclick();
  const id = get("run-id").value;
  assert.match(id,/^[0-9a-f]{64}$/);
  const stored = await (await fetch(new URL("/runs/"+id,local))).json();
  assert.equal(stored.state.selected,"Z20");
  assert.equal(stored.question,question);
  get("sulfur").click();
  assert.equal(run("key(selected)"),"Z16");
  await get("open-run").onclick();
  assert.equal(run("key(selected)"),"Z20");
  assert.equal(run("key(pinned)"),"Z13");
  assert.equal(get("question").value,question);
  assert.equal(get("study-cohort").value,stored.study.cohort);
  const csvDirectory = process.env.BABE_ATLAS_SMOKE_CSV;
  if (csvDirectory) {
    get("download-comparison").click();
    fs.writeFileSync(path.join(csvDirectory,"atoms.csv"),await downloaded.text());
    get("deuteron").click();
    get("download-comparison").click();
    fs.writeFileSync(path.join(csvDirectory,"nuclei.csv"),await downloaded.text());
  }
}

if (process.argv[3]) {
  const reportText = fs.readFileSync(process.argv[3],"utf8");
  const report = JSON.parse(reportText);
  assert.equal(report.synthetic,true);
  const event = {target:{files:[{
    size:Buffer.byteLength(reportText), name:"acquisition-demo.json", text:async () => reportText
  }]}};
  await get("acquisition-file").onchange(event);
  const panel = get("acquisition-report");
  assert.match(text(get("acquisition-status")),/Loaded acquisition-demo\.json/);
  assert.match(text(panel),/Synthetic demonstration · no AME2020 targets scored/);
  const stage = report.development || report.final;
  assert.ok(stage);
  const policies = Object.values(stage.completed).filter(episodes => Object.keys(episodes).length > 0);
  assert.ok(policies.length >= 2);
  assert.equal(panel.querySelectorAll("polyline").length,policies.length);
  const tables = panel.querySelectorAll("table");
  assert.equal(tables.length,policies.length);
  for (const [index,episodes] of policies.entries()) {
    const episodeMeans = Object.values(episodes).map(({chain_curves}) => {
      const start = Object.values(chain_curves).map(values => values[0]);
      return start.reduce((sum,value) => sum + value,0)/start.length;
    });
    const initialError = episodeMeans.reduce((sum,value) => sum + value,0)/episodeMeans.length;
    const budgetZero = tables[index].querySelector("tbody").querySelector("tr").querySelectorAll("td");
    assert.equal(budgetZero[0].textContent,0);
    const displayedError = Number(budgetZero[1].textContent.replaceAll(",",""));
    assert.ok(Math.abs(displayedError-initialError) < 1e-10,"budget-zero error should average chains and episodes equally");
  }
}

if (process.argv[4]) {
  const preview = fs.readFileSync(process.argv[4],"utf8");
  assert.doesNotMatch(preview,/<(?:script|link|img|iframe)\b[^>]+(?:src|href)\s*=\s*["'](?:https?:)?\/\//i);
  assert.doesNotMatch(preview,/@import|url\(\s*["']?(?:https?:)?\/\//i);
  const embedded = preview.match(/<script\b[^>]*\bid=["']preview-data["'][^>]*>([\s\S]*?)<\/script>/i);
  const script = preview.match(/<script>([\s\S]*?)<\/script>/i);
  assert.ok(embedded && script,"expected an inline preview and its records");
  const stored = JSON.parse(embedded[1]);
  assert.deepEqual(stored.examples.map(row => row.object),["S","H-2"]);
  const [sulfur,deuteron] = stored.examples;
  assert.ok(deuteron.reference > 0 && deuteron.prediction < 0 && deuteron.alternative_prediction < 0);
  assert.ok(Math.abs(sulfur.reference_minus_alternative) < Math.abs(sulfur.reference_minus_prediction));
  assert.ok(sulfur.cohort_mean_absolute_residual < sulfur.cohort_mean_absolute_alternative_residual);
  get("preview-data").textContent = embedded[1];
  const panel = get("sulfur-result");
  panel.hidden = true;
  vm.runInNewContext(script[1],{document:context.document,fetch:context.fetch});
  const reveal = get("sulfur-reveal");
  assert.equal(panel.hidden,true);
  assert.match(text(get("nuclear-values")),/2\.225 MeV.*-4\.441 MeV.*-6\.095 MeV/);
  reveal.handlers.click({target:reveal});
  assert.equal(panel.hidden,false);
  assert.equal(reveal.getAttribute("aria-expanded"),"true");
  assert.match(text(panel),/7 paired targets.*for the same-period predecessor/);
  reveal.handlers.click({target:reveal});
  assert.equal(panel.hidden,true);
  assert.equal(reveal.getAttribute("aria-expanded"),"false");
}

console.log(local ? "Atlas local HTTP smoke test passed." : "Atlas offline smoke test passed.");
