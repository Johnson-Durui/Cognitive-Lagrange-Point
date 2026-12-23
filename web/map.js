// All questions on one plane: how far a single fact can carry them, against how far the beliefs part.
// Both scales run from -100 to 100 and both cross the line in the middle, as the ruler does. The
// names of the four quarters stand outside, so a point never covers one.

import { h, phrases } from "./dom.js";

export function mapOf(questions, t, lang) {
  const points = questions.map((q, i) =>
    h(
      "a",
      { class: `point${q.place[0] > 0 ? " red" : ""}`, href: `#${q.id}`, "--x": q.place[0] / 100, "--y": q.place[1] / 100 },
      h("i", {}, String(i + 1)),
      h("span", {}, q.title[lang]),
    ),
  );
  const [a, b, c, d] = t.map.regions;
  const names = (...two) => h("div", { class: "quarters" }, two.map((name) => h("p", {}, name)));
  const plane = h("div", { class: "plane" }, points, h("p", { class: "y" }, t.map.y));
  const legend = h("ol", { class: "legend" }, questions.map((q, i) => h("li", {}, h("a", { href: `#${q.id}` }, h("i", {}, String(i + 1)), q.title[lang]))));
  new ResizeObserver(() => (legend.hidden = arrange(plane, points))).observe(plane);
  return h(
    "section",
    { class: "map", id: "map" },
    h("h2", {}, t.map.title),
    h("p", { class: "note" }, phrases(t.map.how)),
    h("div", { class: "frame" }, names(a, b), plane, names(c, d), h("p", { class: "x" }, t.map.x)),
    legend,
  );
}

/**
 * Points that share a place move aside a little; titles stand where there is room for them. On a
 * phone there is none. Then this returns false, and the list of names under the map is shown.
 */
function arrange(plane, points) {
  const size = [plane.clientWidth, plane.clientHeight];
  if (!size[0] || !points.length) return true;
  const round = points[0].firstChild.offsetWidth; // across a point with its number in it
  const wide = size[0] > 22 * round;
  const place = (point, name) => Number(point.style.getPropertyValue(name));
  const at = points.map((p) => [(size[0] * (1 + place(p, "--x"))) / 2, (size[1] * (1 - place(p, "--y"))) / 2]);
  for (let turn = 0; turn < 80; turn++) {
    for (let i = 0; i < at.length; i++) {
      for (let j = 0; j < i; j++) {
        const dx = at[i][0] - at[j][0] || 0.1;
        const dy = at[i][1] - at[j][1] || 0.1 * (i % 2 || -1);
        const far = Math.hypot(dx, dy);
        if (far > round + 1) continue;
        const by = (round + 2 - far) / 2 / far;
        at[i] = [at[i][0] + dx * by, at[i][1] + dy * by];
        at[j] = [at[j][0] - dx * by, at[j][1] - dy * by];
      }
    }
    for (const p of at) for (const k of [0, 1]) p[k] = Math.min(size[k] - round / 2 - 3, Math.max(round / 2 + 3, p[k]));
  }

  const r = round / 2 + 1;
  const taken = at.map(([x, y]) => [x - r, y - r, x + r, y + r]);
  const free = (box) =>
    box[0] > 2 && box[1] > 2 && box[2] < size[0] - 2 && box[3] < size[1] - 2 &&
    !taken.some((other) => box[0] < other[2] && box[2] > other[0] && box[1] < other[3] && box[3] > other[1]);
  const clear = (box) => free(box) && (box[2] < size[0] / 2 - 3 || box[0] > size[0] / 2 + 3); // off the middle line
  points.forEach((point, i) => {
    const [x, y] = at[i];
    point.style.left = `${x}px`;
    point.style.top = `${y}px`;
    const title = point.lastChild;
    point.classList.remove("bare");
    const { offsetWidth: w, offsetHeight: tall } = title;
    const sides = [[r + 1, -tall / 2], [-r - 1 - w, -tall / 2], [-w / 2, r + 1], [-w / 2, -r - 1 - tall], [r - 3, 6], [r - 3, -6 - tall], [3 - r - w, 6], [3 - r - w, -6 - tall]];
    const boxes = sides.map(([left, top]) => [x + left, y + top, x + left + w, y + top + tall]);
    const box = wide ? (boxes.find(clear) ?? boxes.find(free)) : null;
    if (box) taken.push(box);
    else point.classList.add("bare"); // no room: the title shows beneath the point when it is pointed at
    const [left, top] = box ?? [Math.max(0, Math.min(size[0] - w, x - w / 2)), y + r + 1];
    title.style.left = `${left - x}px`;
    title.style.top = `${top - y}px`;
  });
  return wide;
}
