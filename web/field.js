// The Lagrange field: the physics behind the picture, and nothing about drawing.
//
// Two bodies lie at x = -1 (the first choice) and x = +1 (the second). Each one stands
// for the price of its choice and pushes the question away, with a force that falls off
// as 1 / distance. A tilt t from -1 to +1 splits one unit of strength between them:
//
//     left body p = (1 + t) / 2        right body q = (1 - t) / 2
//     potential  = -p ln(distance to left) - q ln(distance to right)
//
// Between them is one point where the two pushes cancel, the pass between two hills.
// On the axis the condition p / (1 + x) = q / (1 - x) gives exactly x = t. So the place
// where the ball comes to rest and the number on the ruler are the same thing.
//
// Everything here is a pure function of its arguments: the same state and the same time
// always give the same picture, which is how the frames for the README are made.

export const EDGE = 0.985; // the ball never quite reaches a body

export const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

export const shares = (t) => [(1 + t) / 2, (1 - t) / 2];

export function potential(x, y, t) {
  const [p, q] = shares(t);
  return -0.5 * (p * Math.log((x + 1) ** 2 + y * y) + q * Math.log((x - 1) ** 2 + y * y));
}

/** The push on the question at (x, y): direction [fx, fy] and strength. */
export function push(x, y, t) {
  const [p, q] = shares(t);
  const a = (x + 1) ** 2 + y * y;
  const b = (x - 1) ** 2 + y * y;
  const fx = (p * (x + 1)) / a + (q * (x - 1)) / b;
  const fy = (p * y) / a + (q * y) / b;
  const strength = Math.hypot(fx, fy);
  return strength ? [fx / strength, fy / strength, strength] : [0, 0, 0];
}

// Contour lines.
//
// Line k = 0 runs through the pass and crosses itself there. Higher lines ring one body,
// lower ones ring both. Heights are counted from the pass, so a ring keeps its number
// while the field changes, and bends instead of jumping.

const rise = (k, step) => Math.sign(k) * step * Math.abs(k) ** 1.32;

/** All contour lines as { k, side, xs, ys } holding the upper half; the lower is its mirror image. */
export function contours(t, { step = 0.04, inner = 60, outer = 40, smallest = 0.03, detail = 80 } = {}) {
  const pass = potential(t, 0, t);
  const lines = [];
  for (let k = -outer; k < 0; k++) {
    const level = pass + rise(k, step);
    lines.push({ k, side: 0, ...half(level, t, onAxis(level, t, -1, -1), onAxis(level, t, 1, 1), 2 * detail) });
  }
  for (let k = 0; k <= inner; k++) {
    const level = pass + rise(k, step);
    for (const side of [-1, 1]) {
      const near = k ? onAxis(level, t, side, -side) : t;
      const far = onAxis(level, t, side, side);
      if (Math.abs(far - near) < 2 * smallest) continue;
      const points = Math.round(clamp(detail * Math.abs(far - near), 18, 1.6 * detail));
      lines.push({ k, side, ...half(level, t, Math.min(near, far), Math.max(near, far), points) });
    }
  }
  return lines;
}

/** Where a line crosses the axis next to `body`, looking in `direction`. */
function onAxis(level, t, body, direction) {
  let high = 0; // distance from the body: the potential falls as it grows
  let low = body === direction ? Math.exp(-level) + 2 : Math.abs(t - body);
  for (let i = 0; i < 46; i++) {
    const middle = (high + low) / 2;
    if (potential(body + direction * middle, 0, t) > level) high = middle;
    else low = middle;
  }
  return body + direction * ((high + low) / 2);
}

/** For each x there is exactly one height y on the line. Newton's method finds it from any start. */
function half(level, t, x0, x1, n) {
  const [p, q] = shares(t);
  const xs = new Float64Array(n + 1);
  const ys = new Float64Array(n + 1);
  let g = 0; // y squared; the previous point is a good first guess
  for (let i = 0; i <= n; i++) {
    const x = (x0 + x1) / 2 - ((x1 - x0) / 2) * Math.cos((Math.PI * i) / n);
    xs[i] = x;
    if (i === 0 || i === n) continue;
    const u = (x + 1) ** 2;
    const v = (x - 1) ** 2;
    for (let turn = 0; turn < 30; turn++) {
      const off = (p * Math.log(u + g) + q * Math.log(v + g) + 2 * level) / (p / (u + g) + q / (v + g));
      g = Math.max(1e-12, g - off);
      if (Math.abs(off) < 1e-9 * (1 + g)) break;
    }
    ys[i] = Math.sqrt(g);
  }
  return { xs, ys };
}

/**
 * Lines of force, upper half: the paths along which the question is pushed. Each keeps
 * p·A + q·B constant, where A and B are the angles at which the two bodies see it.
 */
export function linesOfForce(t, count, from = 0.04, to = 4) {
  const [p, q] = shares(t);
  const lines = [];
  for (let i = 0; i < count; i++) {
    const flux = ((i + 0.5) / count) * Math.PI;
    const left = flux > q * Math.PI; // which body the line starts from
    const [own, other] = left ? [p, q] : [q, p];
    const start = left ? (flux - q * Math.PI) / p : flux / q;
    const turn = flux - start || 1e-9; // from its angle at the body to its angle far away
    const bend = Math.abs((other * Math.sin(start)) / (2 * own * turn));
    const line = [];
    let far = 0;
    for (let r = from; far < to && line.length < 200; r *= 1.12) {
      const angle = flux - turn / (1 + bend * r);
      const across = (flux - own * angle) / other;
      const [a, b] = left ? [angle, across] : [across, angle];
      const y = 2 / (1 / Math.tan(a) - 1 / Math.tan(b));
      const x = -1 + y / Math.tan(a);
      line.push([x, y]);
      far = Math.max(Math.abs(x), Math.abs(y));
    }
    lines.push(line);
  }
  return lines;
}

// Motion.
//
// The ball feels the real push of the field along the axis, (t - x) / (1 - x²), and some
// drag. A new fact turns the strengths within a tenth of a second; the ball follows.

const PULL = 30;
const DRAG = 5.8;
const TURN = 0.1;
const TICK = 1 / 480;
export const SETTLED = 2.4; // seconds after which nothing visible moves any more

/**
 * The state `time` seconds after the field was told to go to tilt `to`.
 * `from` is { t, x, v }: the tilt, place and speed at that moment.
 */
export function motion(from, to, time) {
  const goal = clamp(to, -EDGE, EDGE);
  const steps = Math.round(clamp(time, 0, 8) / TICK);
  let { t, x, v = 0 } = from;
  let rolled = 0;
  let crossing = null; // when and how fast it last passed the middle line
  for (let i = 1; i <= steps; i++) {
    const late = (i * TICK) / TURN;
    t = goal + (from.t - goal) * (1 + late) * Math.exp(-late);
    v += (PULL * ((t - x) / (1 - x * x)) - DRAG * v) * TICK;
    const next = clamp(x + v * TICK, -EDGE, EDGE);
    if (x * next < 0 || (x !== 0 && next === 0)) crossing = { at: i * TICK, speed: v };
    rolled += next - x;
    x = next;
  }
  return { t, x, v, rolled, crossing };
}

/** The middle line is a taut string: how far it is out at its widest, `since` seconds after a crossing. */
export function pluck(crossing, time) {
  if (!crossing) return 0;
  const since = time - crossing.at;
  return clamp(crossing.speed / 2.5, -1, 1) * Math.exp(-2.6 * since) * Math.cos(30 * since) * (1 - Math.exp(-60 * since));
}
