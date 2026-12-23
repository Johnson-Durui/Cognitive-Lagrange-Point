// Three small helpers. Text always goes in as text, so nothing a model or a visitor wrote can become markup.

/** h("p", { class: "x", onclick: f, "--t": 0.6 }, "text", child, [more]) */
export function h(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("--")) node.style.setProperty(name, value);
    else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

const words = new Intl.Segmenter("zh", { granularity: "word" });
const starts = (part) => part.isWordLike && !"的了着过吗呢吧".includes(part.segment); // a word that may begin a line

/** A short line, in parts for h(): in Chinese it breaks after a comma first, and never inside a word. */
export function phrases(text) {
  return (text.match(/.+?(?:[，、；：。？！]+”?|$)/gs) ?? []).map((phrase) => {
    const parts = [...words.segment(phrase)];
    return h("span", { class: "phrase" }, parts.map((part, i) => [parts[i - 1]?.isWordLike && starts(part) && h("wbr"), part.segment]));
  });
}

/** Names and dates with hyphens in them, each kept on one line with the stop that follows. */
export const whole = (text) => text.split(/(\w+(?:-\w+)+[^\w\s]?)/).map((part, i) => (i % 2 ? h("span", { class: "whole" }, part) : part));

export async function json(path) {
  const reply = await fetch(path);
  if (!reply.ok) throw Object.assign(new Error(`${path}: ${reply.status}`), { status: reply.status });
  return reply.json();
}
