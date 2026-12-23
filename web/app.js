// Which page is shown: the address after # names a question and the push that acts on it.
//
//   #nursing-home/fact-3-b   a recorded question          #self       push it yourself
//   #mine/<id>               one judged by the visitor    #run/<id>   one measured on this computer
//   #all, #map, #ask         parts of the first screen    #file       one opened from a file

import { askPart, measureView } from "./ask.js";
import { h, json } from "./dom.js";
import { Gate } from "./gate.js";
import { byWhen, plateView } from "./plate.js";
import { isWhole } from "./record.js";
import { selfView } from "./self.js";
import { startView } from "./start.js";
import { STRINGS } from "./strings.js";

const CODE = "https://github.com/Johnson-Durui/Cognitive-Lagrange-Point";
const main = document.querySelector("main");
const top = document.querySelector("body > nav");

// What stays in this browser. A private window may refuse; then it just is not kept.
const kept = {
  get(key) { try { return JSON.parse(localStorage.getItem(`lagrange.${key}`)); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(`lagrange.${key}`, JSON.stringify(value)); } catch { /* not kept */ } },
};
const mine = {
  all: () => (kept.get("mine") ?? []).filter(isWhole),
  find: (id) => mine.all().find((record) => record.id === id),
  put: (record) => kept.set("mine", [record, ...mine.all().filter((r) => r.id !== record.id)]),
  remove: (id) => kept.set("mine", mine.all().filter((r) => r.id !== id)),
};

let lang = new URLSearchParams(location.search).get("lang") ?? kept.get("lang") ?? (navigator.language.startsWith("zh") ? "zh" : "en");
if (!STRINGS[lang]) lang = "en";
const t = () => STRINGS[lang];
let view = null;
let shown = ""; // the page that is on the screen, or about to be
let loading = null;
const dark = matchMedia("(prefers-color-scheme: dark)");
let night = kept.get("night") ?? dark.matches; // what was chosen here, else what the system says
let opened = null; // a record from a file
let body = null; // the question being measured

/** Load something once. What could not be loaded is not kept, so that the next try asks for it again. */
const once = (load) => { let result; return () => (result ??= load().catch((problem) => { result = undefined; throw problem; })); };
const index = once(() => json("runs/index.json"));
const verdicts = once(() => json("verdicts.json"));
const gate = once(async () => new Gate(await json("gate.json")));
/** The server on this computer marks the page it hands out. Without the mark there is nobody to ask. */
const status = once(async () => ("served" in document.documentElement.dataset ? json("api/status").catch(() => null) : null));

const records = new Map();
function recordOf({ id, twin }) {
  const path = lang === "en" && twin ? `runs/en/${id}.json` : `runs/${id}.json`;
  if (!records.has(path)) records.set(path, once(() => json(path)));
  return records.get(path)();
}

const PARTS = ["", "all", "map", "ask"];
let asked = 0;

async function show() {
  const [name, ...rest] = location.hash.slice(1).split("/");
  if ((name === "measure" && !body) || (name === "file" && !opened)) return location.replace("#ask"); // gone with a reload
  const part = PARTS.includes(name);
  const page = part ? "" : ["mine", "run"].includes(name) ? `${name}/${rest.shift()}` : name;
  if (shown !== `${lang} ${page}` || name === "measure" || name === "file") {
    shown = `${lang} ${page}`;
    loading = load(part ? start : () => open(page));
  }
  const here = loading;
  await here;
  if (here !== loading) return; // another page was asked for in the meantime
  if (part && name && !history.state?.y) document.getElementById(name)?.scrollIntoView();
  if (!part && rest[0]) view.press?.(rest[0]);
}

/** Put a page on the screen, unless another one was asked for while this one was being made. */
async function load(make) {
  const turn = ++asked;
  const next = await make().catch(failed);
  if (turn !== asked) return next?.destroy?.();
  view?.destroy?.();
  view = next;
  document.documentElement.lang = t().html;
  document.title = view.name ? `${view.name} · ${t().name}` : `${t().name} · ${t().line}`;
  document.body.className = make === start ? "first" : "";
  document.querySelector(".strip")?.remove();
  if (view.strip) document.body.append(view.strip);
  main.replaceChildren(view.element, foot(view.judge ?? "model"));
  bar();
  scrollTo({ top: history.state?.y ?? 0, behavior: "instant" }); // Back leads to the place one came from
}

/** Let the model on this computer measure a question. What is already measured of it is kept. */
function measure(question) {
  body = question;
  if (location.hash === "#measure") show();
  else location.hash = "measure";
}

async function start() {
  const [whole, texts, server] = await Promise.all([index(), verdicts(), status()]);
  const runs = server ? await json("api/runs").catch(() => []) : [];
  const own = [
    ...mine.all().map((r) => ({ ...r, title: r.question, address: `mine/${r.id}` })),
    ...runs.map((r) => ({ ...r, title: r.question, address: `run/${r.id}`, resume: () => measure({ question: r.question, context: r.context }) })),
  ];
  return startView({
    t: t(), lang, verdicts: texts, index: whole, own,
    example: await recordOf(whole.questions.find((q) => q.id === whole.opening)),
    ask: askPart({ t: t(), status: server, start: measure }),
    openFile,
  });
}

async function open(page) {
  const texts = await verdicts();
  const make = (record, address, extra) => ({ ...plateView(record, { t: t(), lang, verdicts: texts, address, extra }), name: record.question });

  if (page === "self") {
    const keep = {
      draft: kept.get("draft"),
      save: (draft) => kept.set("draft", draft),
      finish: (record) => { mine.put(record); kept.set("draft", null); location.replace(`#mine/${record.id}`); },
    };
    return { ...selfView({ t: t(), lang, gate: await gate(), keep }), name: t().self.title };
  }
  if (page === "measure") {
    const asked = body;
    const ends = { done: (r) => { body = null; location.replace(`#run/${r.id}`); }, leave: () => (location.hash = "ask"), again: () => measure(body) };
    return { ...measureView({ t: t(), lang, gate: await gate(), body: asked, ...ends }), name: asked.question };
  }
  if (page === "file") return make(opened, "file");

  const [name, id] = page.split("/");
  if (name === "mine") {
    const record = mine.find(id);
    if (!record) return nothing();
    const changed = (day) => { record.made.ask_by = day || undefined; mine.put(record); };
    const remove = () => { if (confirm(t().plate.sure)) { mine.remove(id); location.hash = "all"; } };
    return make(record, page, { by: byWhen(record, t(), changed), remove });
  }
  if (name === "run") {
    const record = await json(`api/runs/${id}`);
    const { question, context, kind } = record;
    const other = kind === "facts" ? "conditions" : "facts"; // when the setup step took it for the wrong one
    const remove = async () => {
      if (!confirm(t().plate.sure)) return;
      await fetch(`api/runs/${id}`, { method: "DELETE" });
      location.hash = "all";
    };
    return make(record, page, {
      remove,
      again: [
        [t().ask.again, () => measure({ question, context, kind, again: true })],
        [t().ask.as[other], () => measure({ question, context, kind: other })],
      ],
    });
  }
  const { questions } = await index();
  const at = questions.findIndex((q) => q.id === page);
  if (at < 0) return nothing();
  const { [at]: entry, [(at + 1) % questions.length]: after } = questions;
  return {
    ...make(await recordOf(entry), page, {
      number: at + 1,
      second: entry.second,
      next: { id: after.id, title: after.title[lang] },
      note: lang === "en" && !entry.twin ? t().plate.chinese : "",
    }),
    name: entry.title[lang],
  };
}

const empty = (title, ...ways) => ({ element: h("section", { class: "none" }, h("h1", {}, title), h("p", {}, ways)) });
const homeward = () => h("a", { href: "#" }, t().home);
const nothing = () => empty(t().none, homeward());

/** Something did not load. That is not the same as something that does not exist, and it may work the next time. */
function failed(problem) {
  if (problem.status === 404) return nothing();
  console.error(problem);
  const retry = () => { shown = ""; show(); };
  return empty(t().unread, h("button", { type: "button", class: "button", onclick: retry }, t().retry), homeward());
}

/** Open a plate that was saved as a file. It is checked like any other and stays on this computer. */
async function openFile(file) {
  const record = await file.text().then(JSON.parse).catch(() => null);
  if (!isWhole(record)) return alert(t().file.bad);
  opened = record;
  if (location.hash === "#file") show();
  else location.hash = "file";
}

function bar() {
  const { nav } = t();
  const other = lang === "zh" ? "en" : "zh";
  const speak = () => {
    kept.set("lang", (lang = other));
    history.replaceState(null, "", location.pathname + location.hash);
    show();
  };
  const light = () => {
    kept.set("night", (night = !night));
    dress();
    bar();
  };
  top.replaceChildren(
    h("a", { class: "home", href: "#" }, h("span", { class: "wide" }, nav.home[0]), nav.home[1]),
    h("a", { class: "wide", href: "#all" }, nav.all),
    h("a", { class: "wide", href: "#map" }, nav.map),
    h("a", { href: "#self" }, nav.self),
    h("button", { type: "button", lang: STRINGS[other].html, onclick: speak }, nav.other),
    h("button", { type: "button", onclick: light }, night ? nav.day : nav.night),
  );
}

const foot = (judge) => {
  const method = `${CODE}/blob/main/docs/${lang === "en" ? "METHOD.en.md" : "METHOD.md"}`;
  return h("footer", { class: "foot" }, h("p", {}, t().foot[judge]), h("p", {}, h("a", { href: CODE }, t().code), h("a", { href: method }, t().method)));
};

/** On paper it is always day, and the field is engraved for its width. */
function dress(paper = false) {
  document.documentElement.classList.toggle("paper", paper);
  document.documentElement.classList.toggle("night", night && !paper);
  dispatchEvent(new Event("ink"));
}
dress();
addEventListener("beforeprint", () => dress(true));
addEventListener("afterprint", () => dress());
dark.addEventListener("change", () => {
  if (kept.get("night") !== null) return;
  night = dark.matches;
  dress();
  bar();
});

addEventListener("hashchange", show);
addEventListener("click", (event) => event.target.closest?.('a[href^="#"]') && history.replaceState({ y: scrollY }, ""));
addEventListener("keydown", (event) => {
  // Escape takes back the push, then leaves the page
  if (event.key !== "Escape") return;
  if (view?.pushed?.()) view.press("rest");
  else if (location.hash.length > 1) location.hash = "";
});
show();
