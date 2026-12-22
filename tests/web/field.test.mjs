// The physics of the picture: the balance point, the contour lines, and how the ball moves.
import assert from "node:assert/strict";
import { test } from "node:test";
import { EDGE, SETTLED, contours, linesOfForce, motion, pluck, potential, push } from "../../web/field.js";

const TILTS = [-0.9, -0.35, 0, 0.1, 0.6, 0.95];
const near = (a, b, off, what) => assert.ok(Math.abs(a - b) <= off, `${what}: ${a} is not ${b}`);

test("the pushes cancel exactly where the ruler says, and nowhere else on the axis", () => {
  for (const t of TILTS) {
    near(push(t, 0, t)[2], 0, 1e-12, `at rest at ${t}`);
    for (const x of [-0.97, -0.5, 0.05, 0.5, 0.97]) {
      const [direction, , strength] = push(x, 0, t);
      assert.ok(strength > 0 && Math.sign(direction) === Math.sign(t - x), `at ${x} it is pushed towards ${t}`);
    }
  }
});

test("every point of a contour line lies on its height", () => {
  for (const t of TILTS) {
    const lines = contours(t, { outer: 24 });
    assert.ok(lines.length > 40);
    for (const { k, xs, ys } of lines) {
      const level = potential(xs[0], ys[0], t);
      for (let i = 0; i < xs.length; i++) near(potential(xs[i], ys[i], t), level, 2e-5 * (1 + Math.abs(level)), `t ${t}, line ${k}, point ${i}`);
    }
  }
});

test("the lines of force run along the push", () => {
  for (const t of [-0.35, 0, 0.6]) {
    for (const line of linesOfForce(t, 18)) {
      for (let i = 1; i + 1 < line.length; i += 6) {
        const [[ax, ay], [x, y], [bx, by]] = [line[i - 1], line[i], line[i + 1]];
        const [fx, fy] = push(x, y, t);
        near(((bx - ax) * fy - (by - ay) * fx) / Math.hypot(bx - ax, by - ay), 0, 0.02, `t ${t} at ${x}, ${y}`);
      }
    }
  }
});

test("the ball comes to rest at the tilt it was sent to, and the same moment always looks the same", () => {
  for (const from of TILTS) {
    for (const to of [-1, ...TILTS, 1]) {
      const start = { t: from, x: from };
      const { x, v, t } = motion(start, to, SETTLED);
      const goal = Math.max(-EDGE, Math.min(EDGE, to));
      near(x, goal, 0.004, `from ${from} to ${to}`);
      near(t, goal, 1e-6, "the field");
      assert.ok(Math.abs(v) < 0.02);
      assert.deepEqual(motion(start, to, 0.37), motion(start, to, 0.37));
    }
  }
});

test("it never touches a body, however hard it is thrown", () => {
  for (let time = 0; time < 2; time += 0.05) assert.ok(Math.abs(motion({ t: 0.9, x: 0.9, v: 40 }, -1, time).x) <= EDGE);
});

test("the line rings only when the ball runs through it", () => {
  const over = motion({ t: 0.6, x: 0.6 }, -0.35, SETTLED).crossing;
  assert.ok(over.at > 0 && over.at < 1 && over.speed < 0);
  assert.equal(motion({ t: 0.6, x: 0.6 }, 0.25, SETTLED).crossing, null);
  assert.equal(pluck(null, 1), 0);
  near(pluck(over, over.at), 0, 1e-12, "at the moment of crossing");
  assert.ok(Math.abs(pluck(over, over.at + 0.1)) > 0.1);
  near(pluck(over, over.at + 4), 0, 0.001, "after four seconds it is still");
});
