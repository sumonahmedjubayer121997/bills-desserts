#!/usr/bin/env node
/* Tests for the website's own logic.  Everything is checked against the real database copy in site/data/.

    node scripts/test_site.mjs

    (Node 22 or later.  Node 22.16 prints a one-line "ExperimentalWarning" about module type detection; it is harmless.)

    The tests need no browser: they load the same modules the site uses, render every dessert page, every batch page
    and every side-panel sheet, and check the result.  What they prove:
      * the data rules   - a batch link only where the database resolved one; the exact "No batch sheet" sentence on
                           every unresolved line; "Not specified in source" for missing values; nothing invented
      * the pages        - all 55 desserts and all 37 sheets render, with balanced HTML and escaped text
      * search + filters - compared with a separate, deliberately simple reference calculation
      * the design       - every text/colour pair meets WCAG AA contrast in the light and the dark theme
      * the files        - the site's database copy is byte-identical to the master; every image file exists
*/
import { readFileSync, readdirSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import assert from "node:assert/strict";

const ROOT = fileURLToPath(new URL("../", import.meta.url));
const SITE = ROOT + "site/";
const JS = new URL("../site/assets/js/", import.meta.url);
const load = (path) => import(new URL(path, JS));

const NO_SHEET = "No batch sheet in the document — ask the head chef";
const MISSING = "Not specified in source";

let passed = 0;
const failures = [];
function test(name, fn) {
  try {
    fn();
    passed += 1;
  } catch (error) {
    failures.push(`${name}\n      ${String(error.message).split("\n").slice(0, 6).join("\n      ")}`);
  }
}
const count = (text, needle) => text.split(needle).length - 1;
const esc = (s) => String(s).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]);
/** The visible text of a rendered page: tags removed, entities decoded. */
const plain = (text) => text.replace(/<br>/g, "\n").replace(/<[^>]+>/g, "").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&");
const lines = (v) => (v == null ? [] : Array.isArray(v) ? v : [v]);
const escapeRegExp = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/* ------------------------------------------------------------------ load */
const [{ buildStore, menuGroups }, { parseHash, pageKey, libraryHash, readFilters }, format, { ICONS }, html, ui,
  dessertView, libraryView, batchView, guideView, sheet, shared, state] = await Promise.all([
  load("store.js"), load("router.js"), load("format.js"), load("icons.js"), load("html.js"), load("ui.js"),
  load("views/dessert.js"), load("views/library.js"), load("views/batch.js"), load("views/guide.js"), load("views/sheet.js"),
  load("views/shared.js"), load("views/state.js"),
]);

const master = readFileSync(ROOT + "deliverables/bills_desserts_database.json");
const db = JSON.parse(master.toString("utf8"));
const manifest = JSON.parse(readFileSync(SITE + "data/images.json", "utf8"));
const store = buildStore(db, manifest);
const ctx = { store, filtersOpen: false, focusSearch: false };

const logErrors = [];
const realError = console.error;
console.error = (...args) => { logErrors.push(args.join(" ")); };   // an unknown icon is reported here

const rendered = new Map();
const page = (hash) => {
  if (!rendered.has(hash)) {
    const route = parseHash(hash);
    const view = { library: libraryView, dessert: dessertView, batches: batchView, batch: batchView, guide: guideView }[route.baseName];
    rendered.set(hash, view ? view.render(ctx, route) : null);
  }
  return rendered.get(hash);
};
const panelOf = (c) => sheet.batchPanel(ctx, c, { base: `#/batch/${c.id}`, from: null });
const pages = [...db.desserts.map((d) => page(`#/dessert/${d.id}`)), ...db.components.map((c) => page(`#/batch/${c.id}`)), page("#/"), page("#/batches"), page("#/guide")];

/* ================================================================== 1. routing */
test("routes are recognised", () => {
  const cases = [
    ["#/", "library", { baseName: "library", hasPanel: false, base: "#/" }],
    ["", "library", {}],
    ["#/?q=a%20b&menu=Kids+Menu", "library", { base: "#/?q=a+b&menu=Kids+Menu" }],
    ["#/dessert/DESSERT-003", "dessert", { id: "DESSERT-003", hasPanel: false, base: "#/dessert/DESSERT-003" }],
    ["#/dessert/DESSERT-003/batch/COMP-009", "dessert-batch", { id: "DESSERT-003", batch: "COMP-009", hasPanel: true, base: "#/dessert/DESSERT-003" }],
    ["#/batch/COMP-017/batch/COMP-019", "batch-batch", { id: "COMP-017", batch: "COMP-019", baseName: "batch", hasPanel: true }],
    ["#/batch/COMP-009", "batch", { id: "COMP-009", hasPanel: false }],
    ["#/batches", "batches", {}], ["#/guide", "guide", {}],
    ["#/dessert/DESSERT-003/", "dessert", {}],
    ["#/dessert/X/batch/", "notfound", {}], ["#/dessert", "notfound", {}], ["#/dessert/A/B/C/D", "notfound", {}],
    ["#/anything/else", "notfound", { path: "anything/else" }], ["#/batches/extra", "notfound", {}],
  ];
  for (const [hash, name, extra] of cases) {
    const r = parseHash(hash);
    assert.equal(r.name, name, hash);
    for (const [k, v] of Object.entries(extra)) assert.deepEqual(r[k], v, `${hash} .${k}`);
  }
  assert.equal(pageKey(parseHash("#/dessert/DESSERT-003/batch/COMP-009")), pageKey(parseHash("#/dessert/DESSERT-003")));
  assert.equal(pageKey(parseHash("#/?q=a")), pageKey(parseHash("#/")));
  assert.notEqual(pageKey(parseHash("#/dessert/DESSERT-003")), pageKey(parseHash("#/dessert/DESSERT-004")));
});

test("library addresses round-trip and drop empty filters", () => {
  const f = { q: "  brownie ", menu: "Kids Menu", allergen: "milk", allo: "free", diet: "Vegan", record: "spec" };
  const hash = libraryHash(f);
  assert.equal(hash, "#/?q=brownie&menu=Kids+Menu&allergen=milk&allo=free&diet=Vegan&record=spec");
  assert.deepEqual({ ...readFilters(parseHash(hash).query) }, { ...f, q: "brownie" });
  assert.equal(libraryHash({ q: "", menu: "", allergen: "", allo: "contains", diet: "", record: "" }), "#/");
  const r = readFilters(parseHash("#/?allo=nonsense&allergen=milk").query);
  assert.equal(r.allo, "contains");
  assert.equal(r.allergen, "milk");
});

/* ================================================================== 2. the link rules */
test("every link in the database becomes the right kind of line, and nothing else is linked", () => {
  const seen = { batch: 0, unconfirmed: 0, unresolved: 0, dessert: 0, none: 0 };
  for (const record of [...db.desserts, ...db.components]) {
    for (const line of record.ingredients || []) {
      const s = store.lineState(record, line);
      seen[s.kind] += 1;
      const link = (record.components || []).find((c) => c.ingredient_line === line);
      if (link && link.component_id) {
        assert.ok(s.kind === "batch" || s.kind === "unconfirmed", `${record.id}: ${line}`);
        assert.equal(s.component, link.component_id);
      } else if (link && link.related_dessert_id) {
        assert.equal(s.kind, "dessert");
        assert.equal(s.dessert, link.related_dessert_id);
      } else {
        assert.notEqual(s.kind, "batch", `${record.id}: ${line} must not be linked`);
        assert.notEqual(s.kind, "unconfirmed", `${record.id}: ${line} must not be linked`);
      }
      if (link && link.status === "no_component_sheet_found") assert.equal(s.kind, "unresolved", `${record.id}: ${line}`);
      if (s.component) assert.ok(store.batch(s.component), `${record.id}: ${line} -> missing sheet ${s.component}`);
    }
  }
  assert.deepEqual(seen, { batch: 65, unconfirmed: 5, unresolved: 19, dessert: 3, none: 242 });
});

test('a "Closest sheet" link is used only where the database itself lists the reference as unresolved', () => {
  for (const record of [...db.desserts, ...db.components]) {
    for (const line of record.ingredients || []) {
      const s = store.lineState(record, line);
      if (s.kind !== "unconfirmed") continue;
      assert.ok(db.unresolved_references.some((u) => u === s.ref && (u.used_on || []).includes(record.id)), `${record.id}: ${line}`);
      assert.ok(store.cautionFor(record.id, s.component).includes(s.ref));
    }
  }
  assert.deepEqual(store.cautionFor("DESSERT-006", "COMP-019").map((r) => r.reference), ["Whipped Mactop (See Batch)"]);
  assert.deepEqual(store.cautionFor("DESSERT-003", "COMP-009"), []);
});

/* ================================================================== 3. the pages */
test("all 55 desserts and all 37 sheets render", () => {
  assert.equal(db.desserts.filter((d) => page(`#/dessert/${d.id}`)).length, 55);
  assert.equal(db.components.filter((c) => page(`#/batch/${c.id}`)).length, 37);
  for (const d of db.desserts) assert.ok(page(`#/dessert/${d.id}`).text.includes(`<h1 class="title">${esc(d.name)}</h1>`), d.id);
  for (const c of db.components) assert.ok(page(`#/batch/${c.id}`).text.includes(`<h1 class="title">${esc(c.name)}</h1>`), c.id);
});

test("no page contains a programming slip", () => {
  for (const p of pages) {
    for (const bad of ["undefined", "[object Object]", "NaN", "null</", ">null<", "${", "Unknown icon"]) {
      assert.ok(!p.text.includes(bad), `"${bad}" in a ${p.text.includes('class="title--md"') ? "list/guide" : "record"} page`);
    }
  }
  assert.deepEqual(logErrors.filter((e) => /Unknown icon/.test(e)), []);
});

const VOID = new Set(["img", "input", "br", "hr", "meta", "link", "source", "wbr"]);
const NEVER_IN_P = ["div", "ul", "ol", "p", "section", "dl", "table", "article", "header", "aside", "nav", "h1", "h2", "h3", "h4", "figure", "li", "blockquote"];
function structure(text, label) {
  const stack = [];
  const re = /<\/?([a-zA-Z][a-zA-Z0-9-]*)((?:"[^"]*"|'[^']*'|[^'">])*)>/g;
  let m;
  while ((m = re.exec(text))) {
    const [full, rawName] = m;
    const name = rawName.toLowerCase();
    if (full.startsWith("</")) {
      if (stack[stack.length - 1] === name) stack.pop();
      else {
        const at = stack.lastIndexOf(name);
        assert.ok(at !== -1, `${label}: </${name}> closes nothing (open: ${stack.slice(-4).join(">")})`);
        assert.fail(`${label}: </${name}> closes while <${stack[stack.length - 1]}> is still open`);
      }
    } else if (!VOID.has(name) && !full.endsWith("/>")) {
      if (stack[stack.length - 1] === "p" && NEVER_IN_P.includes(name)) assert.fail(`${label}: <${name}> inside <p>`);
      if (stack[stack.length - 1] === "a" && ["a", "button"].includes(name)) assert.fail(`${label}: <${name}> inside <a>`);
      if (stack[stack.length - 1] === "button" && ["button", "a"].includes(name)) assert.fail(`${label}: <${name}> inside <button>`);
      if (stack.includes("label") && name === "label") assert.fail(`${label}: <label> inside <label>`);
      if (name === "li" && !["ul", "ol"].includes(stack[stack.length - 1])) assert.fail(`${label}: <li> not directly in a list`);
      stack.push(name);
    }
  }
  assert.deepEqual(stack, [], `${label}: left open`);
}

test("every page and every side-panel sheet is well-formed HTML", () => {
  pages.forEach((p, i) => p && structure(p.text, `page ${i}`));
  db.components.forEach((c) => structure(panelOf(c).content.text, `panel ${c.id}`));
  structure(sheet.missingSheetPanel("COMP-999").content.text, "missing panel");
  for (const hash of ["#/dessert/DESSERT-003/batch/COMP-009", "#/dessert/DESSERT-999", "#/batch/COMP-999", "#/nope/x"]) {
    const route = parseHash(hash);
    const view = { dessert: dessertView, batch: batchView }[route.baseName];
    const out = view ? view.render(ctx, route) : null;
    structure((out || (route.baseName === "dessert" ? state.missingDessert(ctx, route.id) : state.missingBatch(ctx, route.id))).text, hash);
  }
});

test("ids are unique on a page, and every jump target exists", () => {
  pages.forEach((p, i) => {
    const ids = [...p.text.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]);
    assert.equal(new Set(ids).size, ids.length, `page ${i}: duplicate id ${ids.find((id, n) => ids.indexOf(id) !== n)}`);
    for (const [, id] of p.text.matchAll(/data-jump="([^"]+)"/g)) assert.ok(ids.includes(id), `page ${i}: jump to missing #${id}`);
    for (const [, id] of p.text.matchAll(/aria-labelledby="([^"]+)"/g)) assert.ok(ids.includes(id), `page ${i}: label points at missing #${id}`);
  });
});

test("ingredient lines are printed word for word, each with its See batch link or the exact warning", () => {
  for (const d of db.desserts) {
    const text = page(`#/dessert/${d.id}`).text;
    const shown = plain(text);
    const { rows, options } = store.ingredientLines(d);
    const all = [...rows, ...options.flatMap((o) => o.rows)];
    for (const row of all) assert.ok(shown.includes(row.line), `${d.id}: line not printed as stored: ${row.line}`);
    const states = all.map((row) => store.lineState(d, row.line));
    const seeBatch = states.filter((s) => s.kind === "batch").length;
    const closest = states.filter((s) => s.kind === "unconfirmed").length;
    const noSheet = states.filter((s) => s.kind === "unresolved").length;
    const listHtml = text.slice(text.indexOf('id="ingredients"'), text.indexOf('id="assembly"'));
    const inList = listHtml.match(/<a class="seebatch" href="[^"]+" data-batch=[^>]*>(?:<svg[^>]*>[^]*?<\/svg>)?See batch<\/a>/g) || [];
    assert.equal(inList.length, seeBatch, `${d.id}: See batch links in the ingredient list`);
    assert.equal((listHtml.match(/<a class="seebatch seebatch--unconfirmed"[^>]*>/g) || []).length, closest, `${d.id}: closest-sheet links`);
    assert.equal((listHtml.match(/class="ing__note ing__note--danger"/g) || []).length, noSheet + closest, `${d.id}: one warning per line without a confirmed sheet`);
    assert.ok(count(text, ">See batch</a>") >= seeBatch, `${d.id}: rail / batch section links`);
    assert.ok(count(text, NO_SHEET) >= noSheet, `${d.id}: "${NO_SHEET}" on every unresolved line`);
    assert.equal(count(text, 'class="ing__note ing__note--danger"'), noSheet + closest, `${d.id}: one warning per line without a confirmed sheet`);
    for (const m of text.matchAll(/data-batch="([^"]+)"/g)) {
      assert.ok(store.batch(m[1]), `${d.id}: link to a sheet that does not exist: ${m[1]}`);
      assert.ok(text.includes(`href="#/dessert/${d.id}/batch/${m[1]}"`), `${d.id}: link to ${m[1]} has the wrong address`);
    }
  }
});

test("every unresolved reference is shown on each page it concerns, under the exact sentence", () => {
  for (const u of db.unresolved_references) {
    for (const id of u.used_on || []) {
      const dessert = store.dessert(id);
      const component = store.batch(id);
      if (!dessert && !component) continue;                         // "Kids milkshake sheets (appendix)" is not a record
      const where = dessert ? [page(`#/dessert/${id}`).text] : [page(`#/batch/${id}`).text, panelOf(component).content.text];
      where.forEach((text, n) => {
        const place = `${id} ${dessert ? "page" : n ? "panel" : "page"}`;
        assert.ok(text.includes(NO_SHEET), `${place}: sentence missing for "${u.reference}"`);
        assert.ok(text.includes(esc(u.reference)), `${place}: reference missing`);
        assert.ok(text.includes(esc(u.finding)), `${place}: finding missing`);
        assert.ok(text.includes(esc(u.action)), `${place}: action missing`);
      });
    }
  }
  // the one "no sheet found" link that has no entry of its own, and every line without a sheet
  for (const d of db.desserts) {
    const shown = plain(page(`#/dessert/${d.id}`).text);
    for (const row of store.ingredientLines(d).rows) {
      if (store.lineState(d, row.line).kind === "unresolved") {
        assert.ok(new RegExp(escapeRegExp(row.line) + "[^]*?" + escapeRegExp(NO_SHEET)).test(shown), `${d.id}: the warning does not follow "${row.line}"`);
      }
    }
  }
  assert.ok(plain(page("#/dessert/DESSERT-025").text).includes("1 GF Pancake (see batch)"));
});

test('missing values are shown as "Not specified in source" and never as a guess', () => {
  for (const d of db.desserts) {
    const text = page(`#/dessert/${d.id}`).text;
    for (const field of d.missing_fields || []) assert.ok(text.includes(MISSING), `${d.id}: ${field}`);
    if (d.allergen_status !== "official_allergen_checker") {
      assert.ok(text.includes(`Allergens: ${MISSING}`), `${d.id}: allergens are not official`);
      const solid = [...text.matchAll(/chip chip--solid">(?:<svg[^>]*>[^]*?<\/svg>)?([^<]*)/g)].map((m) => m[1].trim());
      assert.deepEqual(solid.filter((label) => label !== `Allergens: ${MISSING}`), [], `${d.id}: must not show allergen chips as if official`);
    } else if (store.allergenSummary(d).contains.length) {
      assert.ok(count(text, "chip chip--solid") >= 1, `${d.id}: official allergens must be shown as chips`);
    } else {
      assert.ok(text.includes("No allergens are listed on the Allergen Checker entry"), `${d.id}: an official entry with nothing listed must say so`);
      assert.equal(count(text, "chip chip--solid"), 0, `${d.id}: nothing is listed, so nothing is claimed`);
    }
  }
  for (const c of db.components) {
    assert.ok(plain(page(`#/batch/${c.id}`).text).includes(`Allergens: ${MISSING}`), `${c.id}: batch allergens`);
    assert.ok(plain(panelOf(c).content.text).includes(`Allergens: ${MISSING}`), `${c.id}: batch allergens in the panel`);
    assert.ok(panelOf(c).content.text.includes(">Yield<"), `${c.id}: yield row`);
    assert.ok(panelOf(c).content.text.includes(">Storage<"), `${c.id}: storage row`);
  }
  assert.ok(count(page("#/dessert/DESSERT-051").text, MISSING) >= 5);
  assert.ok(!page("#/dessert/DESSERT-051").text.includes("See batch"));
});

test("official, Allergen Checker and AI text are each labelled on every dessert page", () => {
  for (const d of db.desserts) {
    const text = page(`#/dessert/${d.id}`).text;
    assert.ok(text.includes("AI training note"), `${d.id}: AI label`);
    assert.ok(text.includes(esc(d.training_notes.disclaimer)), `${d.id}: AI disclaimer`);
    assert.ok(text.includes("Allergen Checker"), `${d.id}: checker label`);
    if (lines(d.official_information.method).length) assert.ok(text.includes("Official spec sheet"), `${d.id}: spec label`);
    const ai = text.indexOf(esc(d.training_notes.summary));
    const aiLabel = text.lastIndexOf("AI training note", ai);
    assert.ok(aiLabel !== -1 && ai - aiLabel < 1500, `${d.id}: AI summary must sit under its own label`);
    // the AI section starts after the final check, and no AI text sits inside an official section
    const training = text.indexOf('id="training"');
    const warnings = text.indexOf('id="warnings"');
    assert.ok(training > 0 && training < warnings, `${d.id}: AI notes come after the official sections`);
  }
});

test('allergen labels are the published wording, and "free from" is never claimed without an official entry', () => {
  const official = new Set(["Milk", "Soya", "Eggs", "Cereals containing Gluten (Wheat)", "Cereals containing Gluten (Oats, Wheat)", "Cereals containing Gluten (Oats)", "Sulphur Dioxide/Sulphites"]);
  for (const d of db.desserts) {
    const a = store.allergenSummary(d);
    if (a.status !== "official") continue;
    for (const label of a.contains) assert.ok(official.has(label), `${d.id}: unexpected allergen label "${label}"`);
    const text = page(`#/dessert/${d.id}`).text;
    for (const label of a.contains) assert.ok(text.includes(esc(label)), `${d.id}: ${label}`);
    for (const label of store.dietary(d).labels) assert.ok(text.includes(esc(label)), `${d.id}: ${label}`);
  }
  const free = store.filterDesserts(store.desserts, { q: "", allergen: "milk", allo: "free" });
  for (const d of free) {
    assert.equal(store.allergenSummary(d).status, "official", `${d.id} is listed as free from milk without an official entry`);
    assert.ok(!store.allergenSummary(d).groups.includes("milk"), `${d.id} lists milk`);
  }
  assert.ok(!free.some((d) => d.allergen_status !== "official_allergen_checker"));
});

test("sheet photographs: every image is the record's own, with its real size, and every file exists", () => {
  const used = new Set();
  for (const record of [...db.desserts, ...db.components]) {
    const images = store.sheets(record);
    const cited = (record.source.spec_images || []).filter((i) => i.local_file).map((i) => i.local_file.split("/").pop());
    assert.deepEqual(images.map((i) => i.name), cited, `${record.id}: image order`);
    const text = record.id.startsWith("DESSERT") ? page(`#/dessert/${record.id}`).text : page(`#/batch/${record.id}`).text;
    for (const image of images) {
      used.add(image.name);
      const meta = manifest[image.name];
      assert.equal(image.width, meta.width);
      assert.ok(statSync(SITE + "assets/img/spec/" + image.name).size === meta.bytes, image.name);
      for (const small of image.smaller) assert.ok(statSync(SITE + small.src).size === meta.smaller.find((v) => v.file === small.src).bytes, small.src);
    }
    if (images.length) assert.ok(text.includes(`data-lightbox="${record.id}"`), `${record.id}: no way to enlarge the photograph`);
  }
  assert.equal(used.size, 93);
  for (const name of Object.keys(manifest)) assert.ok(used.has(name), `manifest lists an unused image: ${name}`);
  const specDir = SITE + "assets/img/spec/";
  const onDisk = readdirSync(specDir).filter((f) => /\.(jpg|png|jpeg)$/.test(f));
  assert.equal(onDisk.length, 93);
  for (const folder of ["t", "m"]) assert.equal(readdirSync(specDir + folder).length, 93, folder);
});

/* ================================================================== 4. search and filters */
const norm = (s) => String(s ?? "").replace(/[’‘]/g, "'").toLowerCase();
function reference(filter) {
  // a second, plain implementation of the same rules, written straight from the data dictionary
  const out = [];
  for (const d of db.desserts) {
    const a = d.allergens;
    const official = a && a.status === "official_allergen_checker";
    const contains = official ? new Set([...(a.contains || []), ...a.menu_items.filter((m) => m.match_confidence === "high").flatMap((m) => m.contains)]) : null;
    const gluten = (set) => [...set].some((l) => /^cereals containing gluten/i.test(l));
    const sulphites = (set) => [...set].some((l) => /^sulphur/i.test(l));
    const has = (key) => (key === "gluten" ? gluten(contains) : key === "sulphites" ? sulphites(contains) : [...contains].some((l) => l.toLowerCase() === key));
    if (filter.record) {
      const groups = { spec: ["core_dessert", "additional_dessert"], older: ["section_variant"], delivery: ["delivery_variant"], pdf: ["legacy_pdf"], name: ["name_only"] };
      if (!groups[filter.record].includes(d.record_type)) continue;
    }
    if (filter.menu && !menuGroups(d.menu_section).includes(filter.menu)) continue;
    if (filter.allergen) {
      if (!official) continue;
      if (filter.allo === "free" ? has(filter.allergen) : !has(filter.allergen)) continue;
    }
    const perOption = official && a.varies_by_menu_item ? a.menu_items.filter((m) => m.match_confidence === "high").map((m) => m.suitable_for) : null;
    const suitable = official ? (perOption ? perOption[0].filter((l) => perOption.every((o) => o.includes(l))) : a.suitable_for || []) : [];
    if (filter.diet && !suitable.includes(filter.diet)) continue;
    const o = d.official_information || {};
    const hay = norm([d.name, d.menu_section, d.description, o.sheet_title, ...(d.ingredients || []), ...(o.step_by_step_captions || []),
      ...(d.variants || []).flatMap((v) => v.ingredients || []), ...(d.components || []).map((c) => c.component_name).filter(Boolean)].join(" "));
    if (!(filter.q || "").split(/\s+/).filter(Boolean).map(norm).every((t) => hay.includes(t))) continue;
    out.push(d.id);
  }
  return out.sort((x, y) => x.localeCompare(y, "en", { numeric: true }));
}

test("search and every filter agree with a separate reference calculation", () => {
  const names = db.desserts.map((d) => d.name);
  const tries = [
    {}, { q: "brownie" }, { q: "CHOCOLATE  sauce" }, { q: "pancake berries" }, { q: "zzzz" }, { q: "kids" },
    ...store.menus.map((menu) => ({ menu })),
    ...store.allergenOptions.flatMap((o) => [{ allergen: o.key }, { allergen: o.key, allo: "free" }]),
    ...store.diets.map((diet) => ({ diet })),
    ...["spec", "older", "delivery", "pdf", "name"].map((record) => ({ record })),
    { q: "pancake", allergen: "gluten", allo: "free" }, { menu: "Kids Menu", diet: "Vegetarian" }, { menu: "Desserts menu", allergen: "milk" },
    { q: "ice cream", allergen: "milk", allo: "free", diet: "Vegan" }, { record: "spec", allergen: "eggs" }, { q: "chocolate", record: "older" },
    { q: "crumble", menu: "Home-page gallery (older sheets)" },
  ];
  for (const f of tries) {
    const mine = store.filterDesserts(store.desserts, { q: "", menu: "", allergen: "", allo: "contains", diet: "", record: "", ...f }).map((d) => d.id).sort();
    const theirs = reference({ q: "", menu: "", allergen: "", allo: "contains", diet: "", record: "", ...f });
    assert.deepEqual(mine, theirs, JSON.stringify(f));
  }
  assert.equal(store.filterDesserts(store.desserts, { q: "" }).length, 55);
  assert.equal(store.filterDesserts(store.desserts, { allergen: "milk", allo: "free" }).length, reference({ allergen: "milk", allo: "free" }).length);
  assert.equal(store.filterDesserts(store.desserts, { q: "zzzz" }).length, 0);
  const first = store.filterDesserts(store.desserts, { q: "" }).map((d) => d.name);
  assert.equal(first.length, names.length);
  assert.ok(first.every((n, i) => i === 0 || first[i - 1].localeCompare(n, "en", { sensitivity: "base", numeric: true }) <= 0));
});

test("menu filter groups come from the data: 13 groups", () => {
  assert.deepEqual(store.menus, ["Desserts menu", "Kids Menu", "GF Kids Menu", "GF Core Menu", "Heritage Set Menu", "Student Set / Tour Groups", "Xmas Set Menu", "Autumn Specials", "Deliveroo", "Private Dining", "Home-page gallery (older sheets)", "Older menu (PDF)", "Garnish Guide only"]);
  assert.deepEqual(menuGroups("Heritage Set Menu; home-page legacy gallery — sheet (undated)"), ["Heritage Set Menu", "Home-page gallery (older sheets)"]);
  assert.deepEqual(menuGroups("Desserts menu (customer: 'Mini Cinnamon Doughnuts'); Student Set / Tour Groups; home-page legacy gallery"), ["Desserts menu", "Student Set / Tour Groups", "Home-page gallery (older sheets)"]);
  assert.deepEqual(menuGroups(null), []);
  assert.deepEqual(store.allergenOptions.map((o) => o.key), ["gluten", "eggs", "milk", "soya", "sulphites"]);
  assert.deepEqual(store.diets, ["Vegetarian", "Vegan", "Suitable for Coeliacs"]);
});

test("the library page lists every dessert and shows its allergens", () => {
  const all = page("#/").text;
  assert.equal(count(all, '<li class="row">'), 55);
  for (const d of db.desserts) assert.ok(all.includes(`href="#/dessert/${d.id}">${esc(d.name)}</a>`), d.id);
  assert.equal(count(all, `Allergens: ${MISSING}</span>`), 30);       // 21 without an entry + 9 without a confirmed one
  const empty = page("#/?q=zzzz").text;
  assert.ok(empty.includes("No dessert matches") && empty.includes("Clear all filters"));
  assert.ok(page("#/?allergen=milk&allo=free").text.includes("Clear all</button>"));
});

test("the batch list shows all 37 sheets, grouped, and finds them by dessert name", () => {
  const all = page("#/batches").text;
  for (const c of db.components) assert.ok(all.includes(`href="#/batch/${c.id}">${esc(c.name)}</a>`), c.id);
  assert.ok(all.includes("Batch sheets") && all.includes("How-to sheets"));
  const viaDessert = store.filterBatches(store.components, "brownie");
  assert.ok(viaDessert.some((c) => c.id === "COMP-025"));
  assert.ok(store.filterBatches(store.components, "lmp").length >= 2);
  assert.equal(store.filterBatches(store.components, "qqqq").length, 0);
  assert.ok(page("#/batches?q=qqqq").text.includes("No sheet matches"));
});

/* ================================================================== 5. text helpers and escaping */
test("database text can never break the page", () => {
  const { html: h, raw } = html;
  assert.equal(h`<p>${"<script>alert(1)</script>"}</p>`.text, "<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>");
  assert.equal(h`${'" onmouseover="x'}${null}${undefined}${false}${[1, "<b>"]}`.text, "&quot; onmouseover=&quot;x1&lt;b&gt;");
  assert.equal(h`${raw("<em>ok</em>")}`.text, "<em>ok</em>");
  const evil = { ...db.desserts[2], id: "DESSERT-X", name: "<img src=x onerror=alert(1)>", description: "a & b < c" };
  const text = dessertView.render({ ...ctx, store: { ...store, dessert: () => evil, ingredientLines: () => ({ rows: [], options: [] }), lineState: () => ({ kind: "none" }), batchesOf: () => [], energy: () => ({ value: null }), questionsFor: () => [], unresolvedFor: () => [], knownAbout: () => null } }, parseHash("#/dessert/DESSERT-X")).text;
  assert.ok(!text.includes("<img src=x"));
  assert.ok(text.includes("&lt;img src=x onerror=alert(1)&gt;"));
  structure(text, "hostile record");
});

test("quantities, facts and step icons are picked from the line itself", () => {
  const q = (line) => format.splitQuantity(line);
  assert.deepEqual(q("25g chocolate sauce (see batch)"), { qty: "25g", rest: "chocolate sauce (see batch)" });
  assert.deepEqual(q("½ Clotted Cream Portion"), { qty: null, rest: "½ Clotted Cream Portion" });
  assert.deepEqual(q("Chocolate Flowerpot"), { qty: null, rest: "Chocolate Flowerpot" });
  assert.deepEqual(q("2 Strawberries (halved)"), { qty: "2", rest: "Strawberries (halved)" });
  assert.deepEqual(q("0.5 flake chocolate"), { qty: "0.5", rest: "flake chocolate" });
  assert.deepEqual(q("1/2 lemon"), { qty: "1/2", rest: "lemon" });
  const every = [...db.desserts, ...db.components].flatMap((r) => r.ingredients || []).concat((db.desserts || []).flatMap((d) => (d.variants || []).flatMap((v) => v.ingredients || [])));
  for (const line of every) { const { qty, rest } = format.splitQuantity(line); if (qty) assert.equal((qty + " " + rest).replace(/\s+/g, " ").trim(), line.replace(/\s+/g, " ").trim(), line); }
  assert.ok(format.markFacts("Microwave 10-15 seconds at 200°C until golden").text.includes("<mark class=\"fact\">10-15 seconds</mark>"));
  assert.ok(format.markFacts("Bake until golden brown").text.includes("<mark class=\"fact fact--cue\">until golden brown</mark>"));
  assert.ok(!format.markFacts("Add 2 eggs").text.includes("<mark"));
  assert.equal(format.stepIcon("Microwave for 10 seconds"), "microwave");
  assert.equal(format.stepIcon("Insert sparkler securely"), "sparkles");
  assert.equal(format.stepIcon("Insert allergy skewer."), "flag-triangle-right");
  assert.equal(format.stepIcon("Store in the fridge for up to 3 days"), "refrigerator");
  assert.equal(format.stepIcon("Garnish with mint sprig"), "flower-2");
  assert.equal(format.stepIcon("Weigh out the flour"), "scale");
  assert.equal(format.stepIcon("Serve in a dip pot"), "hand-platter");
  assert.equal(format.stepIcon("Something with no cue"), null);
  for (const text of [...db.desserts.flatMap((d) => [...format.lines(d.official_information.method).map((s) => s.text), ...format.lines(d.official_information.step_by_step_captions)]), ...db.components.flatMap((c) => [...(c.preparation_steps || []), ...(c.step_by_step_captions || [])])]) {
    const icon = format.stepIcon(text);
    if (icon) assert.ok(ICONS[icon], `step icon ${icon} is not in the icon set`);
  }
});

test("every icon the code asks for exists in the icon set", () => {
  const files = readdirSync(SITE + "assets/js").filter((f) => f.endsWith(".js") && f !== "icons.js").map((f) => f)
    .concat(readdirSync(SITE + "assets/js/views").filter((f) => f.endsWith(".js")).map((f) => "views/" + f));
  const wanted = new Set();
  for (const f of files) {
    const src = readFileSync(SITE + "assets/js/" + f, "utf8");
    for (const [, name] of src.matchAll(/\bicon\("([a-z0-9-]+)"/g)) wanted.add(name);
    if (f === "format.js") for (const [, name] of src.matchAll(/\[\/.*\/i, "([a-z0-9-]+)"\]/g)) wanted.add(name);
  }
  for (const name of readFileSync(SITE + "index.html", "utf8").matchAll(/data-icon="([a-z0-9-]+)"/g)) wanted.add(name[1]);
  for (const name of wanted) assert.ok(ICONS[name], `icon "${name}" is missing from icons.js`);
  assert.ok(wanted.size >= 35, `only ${wanted.size} icons are asked for`);
  assert.ok(Object.keys(ICONS).length >= 73);
});

/* ================================================================== 6. colour contrast (WCAG 2.x) */
function tokens(css, block) {
  const body = block ? css.slice(css.indexOf(block)) : css.slice(css.indexOf(":root {"));
  const out = {};
  for (const [, k, v] of body.slice(0, body.indexOf("}")).matchAll(/--([a-z0-9-]+):\s*(#[0-9a-f]{6})/gi)) out[k] = v;
  return out;
}
const lum = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };

test("text and background colours meet WCAG AA in both themes", () => {
  const css = readFileSync(SITE + "assets/css/tokens.css", "utf8");
  const themes = { light: tokens(css), dark: tokens(css, ':root[data-theme="dark"]') };
  assert.ok(Object.keys(themes.light).length >= 22 && Object.keys(themes.dark).length >= 22);
  const textPairs = [                                     // body text and labels: 4.5:1
    ["text", "bg"], ["text", "surface"], ["text", "surface-2"], ["text", "surface-3"],
    ["text-2", "bg"], ["text-2", "surface"], ["text-2", "surface-2"], ["text-2", "surface-3"],
    ["text-3", "bg"], ["text-3", "surface"], ["text-3", "surface-2"],
    ["accent", "bg"], ["accent", "surface"], ["accent", "surface-2"], ["accent-hover", "accent-soft"],
    ["danger", "bg"], ["danger", "surface"], ["danger", "danger-bg"],
    ["warning", "bg"], ["warning", "surface"], ["warning", "warning-bg"],
    ["success", "bg"], ["success", "surface"], ["success", "success-bg"],
    ["bg", "text"],                                                          // MUST DO box, pressed filter buttons
    ["on-accent", "accent"], ["on-accent", "accent-hover"],                  // primary button, brand mark
  ];
  for (const [theme, t] of Object.entries(themes)) {
    const row = textPairs.map(([fg, bg]) => [`${fg} on ${bg}`, ratio(t[fg], t[bg])]);
    row.push([`white on danger-solid`, ratio("#ffffff", t["danger-solid"])]);  // solid allergen chips
    const low = row.filter(([, r]) => r < 4.5).map(([n, r]) => `${theme}: ${n} ${r.toFixed(2)}`);
    assert.deepEqual(low, []);
  }
});

/* ================================================================== 7. the files */
test("the site's database copy is byte-identical to the master and nothing else is hard-coded", () => {
  const copy = readFileSync(SITE + "data/bills_desserts_database.json");
  assert.equal(createHash("sha256").update(master).digest("hex"), createHash("sha256").update(copy).digest("hex"));
  assert.equal(db.total_desserts, 55);
  assert.equal(db.total_components, 37);
  const js = readdirSync(SITE + "assets/js").concat(readdirSync(SITE + "assets/js/views").map((f) => "views/" + f));
  const withoutComments = (src) => src.replace(/\/\*[^]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
  const hardCoded = js.filter((f) => f.endsWith(".js") && f !== "icons.js").filter((f) => /Triple Chocolate Brownie|Chocolate Sauce batch|COMP-\d{3}|DESSERT-\d{3}/.test(withoutComments(readFileSync(SITE + "assets/js/" + f, "utf8"))));
  assert.deepEqual(hardCoded, []);
  for (const f of ["index.html", "assets/css/tokens.css", "assets/css/base.css", "assets/css/components.css", "assets/css/views.css", "assets/css/pages.css", "assets/fonts/inter-latin-wght-normal.woff2", "assets/fonts/source-serif-4-latin-wght-normal.woff2", "assets/img/mark.svg", "assets/js/main.js", "data/images.json"]) assert.ok(statSync(SITE + f).size > 0, f);
  const index = readFileSync(SITE + "index.html", "utf8");
  for (const [, href] of index.matchAll(/(?:href|src)="(assets\/[^"]+)"/g)) assert.ok(statSync(SITE + href).size > 0, `index.html refers to a missing file: ${href}`);
  for (const f of js.filter((f) => f.endsWith(".js"))) {
    const dir = f.includes("/") ? "assets/js/views/" : "assets/js/";
    for (const [, rel] of readFileSync(SITE + dir + f.slice(f.lastIndexOf("/") + 1), "utf8").matchAll(/from\s+"\.(\/[^"]+)"/g)) assert.ok(statSync(SITE + dir + rel.slice(1)).size > 0, `${f} imports a missing module: ${rel}`);
  }
  // nothing is fetched from the internet: every script, style and the page shell are local
  const code = [index, ...readdirSync(SITE + "assets/css").map((f) => readFileSync(SITE + "assets/css/" + f, "utf8")),
    ...js.filter((f) => f.endsWith(".js") && f !== "icons.js").map((f) => readFileSync(SITE + "assets/js/" + f, "utf8"))].join("\n");
  const remote = [...code.matchAll(/https?:\/\/[^\s"'`)<]+/g)].map((m) => m[0]).filter((url) => !url.startsWith("http://localhost") && !url.startsWith("http://127.0.0.1"));
  assert.deepEqual(remote, []);
  assert.ok(!code.includes("cdn."), "no content-delivery network");
});

/* ================================================================== 8. side panel content */
test("the side panel carries heading, ingredients, MUST DO, steps, yield and storage for every sheet", () => {
  for (const c of db.components) {
    const text = panelOf(c).content.text;
    const shown = plain(text);
    assert.ok(text.includes('id="panel-title"'), c.id);
    if (c.ingredient_table && c.ingredient_table.columns) {
      for (const row of c.ingredient_table.rows) assert.ok(shown.includes(row.item), `${c.id}: table row ${row.item}`);
    } else {
      const items = lines(c.ingredients).length ? lines(c.ingredients) : lines(c.ingredient_groups).flatMap((g) => g.ingredients);
      for (const line of items) assert.ok(shown.includes(line), `${c.id}: ${line}`);
      if (!items.length) assert.ok(shown.includes("Ingredients: Not specified in source"), `${c.id}: no ingredients`);
    }
    for (const item of lines(c.must_do)) assert.ok(shown.includes(item), `${c.id}: MUST DO`);
    for (const step of [...lines(c.preparation_steps), ...lines(c.step_by_step_captions)]) assert.ok(shown.includes(step), `${c.id}: step`);
    assert.equal(panelOf(c).kicker, c.kind === "how_to" ? "How-to sheet" : "Batch sheet");
    for (const sub of c.components || []) assert.ok(text.includes(`data-batch="${sub.component_id}"`), `${c.id}: sub-batch link`);
  }
  const caution = sheet.batchPanel(ctx, store.batch("COMP-019"), { base: "#/dessert/DESSERT-006/batch/COMP-019", from: "DESSERT-006" }).content.text;
  assert.ok(caution.includes(NO_SHEET) && caution.includes("Whipped Mactop (See Batch)"), "closest-sheet notice");
  assert.ok(!panelOf(store.batch("COMP-019")).content.text.includes(NO_SHEET), "no notice when opened from a confirmed line");
  assert.ok(sheet.missingSheetPanel("COMP-999").content.text.includes(NO_SHEET));
});

/* ================================================================== 9. preference and state text */
test("not-found pages say so and lead back", () => {
  assert.ok(state.missingDessert(ctx, "DESSERT-999").text.includes("DESSERT-999"));
  assert.ok(state.missingBatch(ctx, "COMP-999").text.includes(NO_SHEET));
  assert.ok(state.notFound({ path: "x/y" }).text.includes("does not exist"));
  assert.ok(state.loadError(new Error("boom")).text.includes("http.server"));
  assert.ok(guideView.render(ctx).text.includes("Questions for the head chef"));
});

console.error = realError;

/* ================================================================== summary */
const total = passed + failures.length;
console.log(`\n${passed}/${total} checks passed` + (failures.length ? ` — ${failures.length} FAILED` : " — all passed"));
for (const f of failures) console.log(`\n  FAIL  ${f}`);
process.exit(failures.length ? 1 : 0);
