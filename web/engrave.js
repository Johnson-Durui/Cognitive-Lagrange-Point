// Draws the field like a copperplate: every line is a cut that swells on the side away from the light.

import { clamp, contours, linesOfForce, push, shares } from "./field.js";

const LIGHT = [-0.56, 0.83]; // from the upper left, as on old maps
const TAU = 2 * Math.PI;

/**
 * Draw one state on a canvas context whose units are CSS pixels.
 *
 * view:  { width, height, unit, axis, top }  unit = pixels between the middle and a body,
 *        axis = the height of the ball, top = where the middle line hangs from
 * state: { t, x, rolled, rest, string, crossed }
 * ink:   { paper, line, red }
 */
export function engrave(ctx, view, state, ink) {
  const { width, height, unit } = view;
  const axis = view.axis ?? height / 2;
  const X = (x) => width / 2 + x * unit;
  const Y = (y) => axis - y * unit;
  ctx.fillStyle = ink.paper;
  ctx.fillRect(0, 0, width, height);

  force(ctx, X, Y, state.t, view, ink);
  relief(ctx, X, Y, state.t, view, ink);

  const [p, q] = shares(state.t);
  const size = view.body ?? 17;
  sphere(ctx, X(-1), axis, size * Math.cbrt(2 * p), ink);
  sphere(ctx, X(1), axis, size * Math.cbrt(2 * q), ink);

  string(ctx, X(0), view.top ?? 0, height, (state.string ?? 0) * (view.swing ?? 16), state.crossed ? ink.red : ink.line);
  if (state.rest !== undefined && state.rest !== null) trail(ctx, X, axis, state, view, ink);
  ball(ctx, X(state.x), axis, view.ball ?? 11, (state.rolled ?? 0) * unit, state.crossed ? ink.red : ink.line, ink.paper);
}

const CUTS = 16; // different widths of a cut

/** The contour lines. Pieces of the same width are drawn in one go, whichever line they belong to. */
function relief(ctx, X, Y, t, view, ink) {
  const { width, height, unit } = view;
  const step = view.step ?? 0.04;
  const thin = view.thin ?? 0.55;
  const thick = view.thick ?? 1.45;
  const cuts = Array.from({ length: CUTS + 1 }, () => new Path2D());
  const reach = Math.max(width, height) / unit;
  for (const { k, xs, ys } of contours(t, { step, outer: reach > 2.6 ? 36 : 24, smallest: 7 / unit })) {
    const n = xs.length;
    const gap = step * 1.32 * Math.max(1, Math.abs(k)) ** 0.32 * unit; // to the next line, where the field has strength 1
    let last, before;
    for (let i = 0; i < 2 * n - 1; i++) {
      const j = i < n ? i : 2 * (n - 1) - i; // along the upper half, and back along the lower one
      const [x, y] = [xs[j], i < n ? ys[j] : -ys[j]];
      const [nx, ny, strength] = push(x, y, t);
      const shade = clamp((1 - nx * LIGHT[0] - ny * LIGHT[1]) / 2, 0, 1); // 0 faces the light, 1 looks away
      const wide = Math.min(thin + thick * shade ** 1.5 + (k ? 0 : 0.35), (gap / strength) * (0.2 + 0.5 * shade));
      const cut = Math.round((CUTS * clamp(wide, 0, thin + thick)) / (thin + thick));
      const here = [X(x), Y(y)];
      if (i) {
        if (cut !== last || i === 1) cuts[cut].moveTo(...before);
        cuts[cut].lineTo(...here);
      }
      last = cut;
      before = here;
    }
  }
  ctx.strokeStyle = ink.line;
  ctx.lineJoin = "round";
  cuts.forEach((path, cut) => {
    ctx.lineWidth = Math.max(0.3, (cut / CUTS) * (thin + thick));
    ctx.stroke(path);
  });
}

function force(ctx, X, Y, t, view, ink) {
  if (view.force === 0) return;
  ctx.strokeStyle = ink.line;
  ctx.globalAlpha = 0.3;
  ctx.lineWidth = 0.5;
  for (const line of linesOfForce(t, view.force ?? 18, (view.body ?? 17) / view.unit, 1 + view.width / view.unit)) {
    for (const up of [1, -1]) {
      ctx.beginPath();
      line.forEach(([x, y], i) => (i ? ctx.lineTo(X(x), Y(up * y)) : ctx.moveTo(X(x), Y(up * y))));
      ctx.stroke();
    }
  }
  ctx.globalAlpha = 1;
}

/** A body, shaded with parallels that swell towards the dark side. */
function sphere(ctx, cx, cy, r, ink) {
  disc(ctx, cx, cy, r + 3, ink.paper);
  const rows = Math.max(3, Math.round(r / 1.9));
  const gap = (2 * r) / (rows + 0.5);
  const light = [-0.42, 0.62, 0.66];
  ctx.save();
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, TAU);
  ctx.clip();
  ctx.translate(cx, cy);
  ctx.rotate(-0.6); // the parallels lie across the light
  const cos = Math.cos(-0.6);
  const sin = Math.sin(-0.6);
  ctx.fillStyle = ink.line;
  for (let i = 0; i < rows; i++) {
    const v = -1 + ((i + 0.75) * gap) / r;
    const wide = Math.sqrt(Math.max(0, 1 - v * v));
    const upper = [];
    const lower = [];
    for (let j = 0; j <= 22; j++) {
      const a = Math.PI * (j / 22);
      const u = -Math.cos(a) * wide;
      const z = Math.sin(a) * wide;
      const sag = 0.16 * z; // seen a little from above, the parallels bow
      const nx = u * cos - v * sin;
      const ny = -(u * sin + v * cos);
      const lit = Math.max(0, nx * light[0] + ny * light[1] + z * light[2]);
      const cut = gap * 0.5 * Math.min(0.86, 1.02 * (1 - lit) ** 1.25);
      const y = (v + sag) * r;
      upper.push([u * r, y - cut]);
      lower.push([u * r, y + cut]);
    }
    ctx.beginPath();
    [...upper, ...lower.reverse()].forEach(([x, y], k) => (k ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.fill();
  }
  ctx.restore();
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, TAU);
  ctx.strokeStyle = ink.line;
  ctx.lineWidth = 1;
  ctx.stroke();
}

/** The middle line is a taut string, plucked when the ball runs through it. */
function string(ctx, x, top, bottom, swing, colour) {
  ctx.strokeStyle = colour;
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  if (top) ctx.arc(x, top - 3, 3, 0, TAU); // the eye it hangs from
  ctx.moveTo(x, top);
  for (let i = 1; i <= 60; i++) {
    const u = i / 60;
    const bow = Math.sin(Math.PI * u) - Math.sin(3 * Math.PI * u) / 9 + Math.sin(5 * Math.PI * u) / 25;
    ctx.lineTo(x + swing * bow, top + u * (bottom - top));
  }
  ctx.stroke();
}

/** The place it rested at, and the way it has come since. */
function trail(ctx, X, axis, state, view, ink) {
  const r = (view.ball ?? 11) * 0.82;
  if (Math.abs(state.x - state.rest) * view.unit < 2) return;
  ctx.strokeStyle = state.crossed ? ink.red : ink.line;
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.moveTo(X(state.rest), axis);
  ctx.lineTo(X(state.x), axis);
  ctx.stroke();
  disc(ctx, X(state.rest), axis, r, ink.paper);
  ctx.beginPath();
  ctx.arc(X(state.rest), axis, r, 0, TAU);
  ctx.strokeStyle = ink.line;
  ctx.lineWidth = 1.2;
  ctx.setLineDash([2.2, 2.4]);
  ctx.stroke();
  ctx.setLineDash([]);
}

/** Seen from above. The bright meridian wanders across it as it rolls. */
function ball(ctx, x, y, r, rolled, colour, paper) {
  disc(ctx, x, y, r + 2.4, paper);
  disc(ctx, x, y, r, colour);
  ctx.save();
  ctx.beginPath();
  ctx.arc(x, y, r - 1.2, 0, TAU);
  ctx.clip();
  ctx.strokeStyle = paper;
  ctx.lineWidth = r * 0.13;
  for (let i = 0; i < 4; i++) {
    const turn = rolled / r - 0.7 + (i * TAU) / 4;
    if (Math.cos(turn) <= 0) continue;
    ctx.beginPath();
    ctx.ellipse(x, y, Math.abs(Math.sin(turn)) * r, r, 0, turnSide(turn) - Math.PI / 2, turnSide(turn) + Math.PI / 2);
    ctx.stroke();
  }
  ctx.restore();
}

const turnSide = (turn) => (Math.sin(turn) < 0 ? Math.PI : 0);

function disc(ctx, x, y, r, colour) {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, TAU);
  ctx.fillStyle = colour;
  ctx.fill();
}
