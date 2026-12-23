// The instrument: the field, the ball in it and the ruler under it.
//
// One Stage holds one state and shows it on two faces: the large plate, and a narrow strip
// that stays at the top of the window once the plate has scrolled away.

import { h, phrases } from "./dom.js";
import { engrave } from "./engrave.js";
import { EDGE, SETTLED, clamp, motion, pluck } from "./field.js";

const still = matchMedia("(prefers-reduced-motion: reduce)");
const RINGING = 2.2; // seconds the middle line goes on trembling after the ball ran through it

const onPaper = () => document.documentElement.classList.contains("paper");

/** A short tick in the hand on phones. Browsers want a first touch before they allow it. */
const buzz = (ms) => navigator.userActivation?.hasBeenActive && navigator.vibrate?.(ms);

export class Stage {
  /**
   * choices: the two texts. title: an element that hangs above the field, or nothing.
   * hand: makes the ball movable by hand, see `Hand` below.
   */
  constructor({ choices, title = null, hand = null }) {
    this.plate = new Face(choices, title, "large");
    this.strip = new Face(choices, null, "strip");
    this.faces = [this.plate, this.strip];
    this.element = h("div", { class: "stage" }, this.plate.element);
    this.x = this.t = 0; // where the ball is, and the tilt of the field, both from -1 to 1
    this.v = this.rolled = 0;
    this.rest = null; // where it came to rest before it was pushed
    this.crosses = false; // does the present push carry it over the line?
    if (hand) this.plate.field.append((this.hand = new Hand(this, hand)).element);
    for (const face of this.faces) face.onresize = () => this.draw();
    this.sight = new IntersectionObserver(([entry]) => {
      const gone = !entry.isIntersecting && entry.boundingClientRect.top < 0;
      this.strip.element.classList.toggle("on", gone);
    });
    this.sight.observe(this.plate.scale);
    this.renew = () => this.faces.forEach((face) => face.measure());
    addEventListener("ink", this.renew); // night has come, or the page goes to the printer
  }

  name(choices) {
    for (const face of this.faces) face.name(choices);
  }

  /** Marks on the ruler: rest with its wobble, and ticks as [tilt, crosses, long]. */
  mark({ rest = null, wobble = 0, ticks = [] }) {
    this.rest = rest === null ? null : clamp(rest / 100, -EDGE, EDGE);
    for (const face of this.faces) face.mark(rest, wobble, ticks);
    this.draw();
  }

  /** Let the field turn to a tilt; the ball rolls after it. */
  go(tilt, { crosses = false, jump = false } = {}) {
    this.crosses = crosses;
    this.hand?.set(tilt);
    this.trip = { from: { t: this.t, x: this.x, v: this.v }, to: tilt / 100, rolled: this.rolled, since: performance.now() };
    if (jump || still.matches) this.trip.since -= 1000 * SETTLED;
    this.run();
  }

  /** Held by hand: the ball is where the finger is. With `field`, the field bends along. */
  hold(tilt, { field = false, crosses = false } = {}) {
    const x = clamp(tilt / 100, -EDGE, EDGE);
    if (this.x * x < 0) this.ring = { crossing: { at: 0, speed: 2 * Math.sign(x) }, since: performance.now() };
    if (crosses && !this.crosses) buzz(18);
    this.trip = null;
    this.crosses = crosses;
    this.rolled += x - this.x;
    this.v = 0;
    this.x = x;
    if (field) this.t = x;
    this.run();
  }

  /** Draw now, and go on as long as anything moves. */
  run() {
    cancelAnimationFrame(this.frame);
    const now = performance.now();
    if (this.trip) {
      const time = (now - this.trip.since) / 1000;
      const { t, x, v, rolled, crossing } = motion(this.trip.from, this.trip.to, time);
      Object.assign(this, { t, x, v, rolled: this.trip.rolled + rolled });
      if (crossing && this.trip.at !== crossing.at) {
        this.trip.at = crossing.at;
        this.ring = { crossing: { at: 0, speed: crossing.speed }, since: this.trip.since + 1000 * crossing.at };
        if (this.crosses && time < SETTLED) buzz(18);
      }
      if (time >= SETTLED) this.trip = null;
    }
    if (this.ring && (still.matches || now - this.ring.since > 1000 * RINGING)) this.ring = null;
    this.draw();
    if (this.trip || this.ring) this.frame = requestAnimationFrame(() => this.run());
  }

  draw() {
    const string = this.ring ? pluck(this.ring.crossing, (performance.now() - this.ring.since) / 1000) : 0;
    const there = !this.trip || this.trip.to * this.x > 0; // red only once it is on the other side
    const state = { t: this.t, x: this.x, rolled: this.rolled, rest: this.rest, string, crossed: this.crosses && there };
    for (const face of this.faces) face.draw(state);
  }

  destroy() {
    cancelAnimationFrame(this.frame);
    removeEventListener("ink", this.renew);
    this.sight.disconnect();
    for (const face of this.faces) face.destroy();
  }
}

/** One picture of the state, at one size. Its measures come from the style sheet. */
class Face {
  constructor(choices, title, kind) {
    this.canvas = h("canvas", { "aria-hidden": "true" });
    this.title = title;
    this.number = h("b");
    this.cursor = h("div", { class: "cursor", "aria-hidden": "true" }, this.number);
    this.choices = ["left", "right"].map((side) => h("p", { class: `choice ${side}` }, h("span")));
    this.field = h("div", { class: "field" }, this.canvas, this.choices, this.cursor);
    this.marks = h("div", { class: "marks" });
    this.scale = h("div", { class: "scale", "aria-hidden": "true" }, this.marks, numerals());
    this.element = h("div", { class: `face ${kind}`, "aria-hidden": kind === "strip" && "true" }, title, this.field, this.scale);
    this.name(choices);
    this.size = new ResizeObserver(() => this.measure());
    for (const part of [this.field, title]) if (part) this.size.observe(part);
    this.sight = new IntersectionObserver(([entry]) => {
      this.seen = entry.isIntersecting;
      if (this.seen) this.onresize?.();
    });
    this.sight.observe(this.field);
    this.seen = true;
  }

  name(choices) {
    this.choices.forEach((node, i) => node.firstChild.replaceChildren(...phrases(choices[i])));
  }

  measure() {
    const { clientWidth: width, clientHeight: height } = this.field;
    if (!width) return;
    const unit = this.scale.clientWidth / 2;
    const sharp = onPaper() ? 3 : Math.min(devicePixelRatio || 1, width < 600 ? 3 : 2);
    this.canvas.width = width * sharp;
    this.canvas.height = height * sharp;
    this.ctx = this.canvas.getContext("2d");
    this.ctx.scale(sharp, sharp);
    const share = parseFloat(getComputedStyle(this.field).getPropertyValue("--axis"));
    const hook = this.title?.lastElementChild; // the middle line hangs from the last line of the title
    const box = this.field.getBoundingClientRect();
    const over = hook ? ((hook.getBoundingClientRect().bottom - box.top) * height) / box.height : 0;
    this.view = {
      width,
      height,
      unit,
      axis: Math.round((height * share) / 100),
      top: over > 0 ? over + 14 : 0,
      body: clamp(unit * 0.035, 11, 19),
      ball: clamp(unit * 0.022, 9.5, 12),
      step: unit < 240 ? 0.065 : 0.04,
      force: unit < 240 ? 12 : 18,
      swing: clamp(unit * 0.03, 8, 16),
    };
    this.onresize?.();
  }

  mark(rest, wobble, ticks) {
    const there = ticks.filter(([tilt]) => tilt !== null);
    this.marks.replaceChildren(
      ...there.map(([tilt, crosses, long]) => h("i", { class: `tick${crosses ? " red" : ""}${long ? " long" : ""}`, "--t": tilt / 100 })),
      ...(rest === null ? [] : [h("i", { class: "rest", "--t": rest / 100, "--w": wobble / 100 })]),
    );
  }

  draw(state) {
    if (!this.view || !(this.seen || onPaper())) return;
    const style = getComputedStyle(this.field);
    const ink = Object.fromEntries(["paper", "line", "red"].map((name) => [name, style.getPropertyValue(`--${name}`).trim()]));
    engrave(this.ctx, this.view, state, ink);
    this.cursor.style.setProperty("--t", state.x);
    this.cursor.classList.toggle("red", state.crossed);
    this.cursor.classList.toggle("left", state.x < 0); // the number stands on the outer side, never over the middle line
    this.number.textContent = Math.abs(state.x) >= EDGE - 0.004 ? 100 : Math.round(Math.abs(state.x) * 100);
    this.choices.forEach((node, i) => node.classList.toggle("on", (i ? 1 : -1) * state.x > 0.05));
  }

  destroy() {
    this.size.disconnect();
    this.sight.disconnect();
    this.element.remove();
  }
}

function numerals() {
  const every = [100, 80, 60, 40, 20, 0, 20, 40, 60, 80, 100];
  return every.map((n, i) => h("span", { class: n % 50 ? "small" : "", "--t": (i - 5) / 5 }, String(n)));
}

const KEYS = { ArrowLeft: -10, ArrowDown: -10, ArrowRight: 10, ArrowUp: 10, PageDown: -50, PageUp: 50, Home: -200, End: 200 };

/**
 * The ball as something to take hold of. A native range input does the work, so a finger, a
 * mouse, the arrow keys and a screen reader can all move it.
 *
 * label: its name. says(tilt): the place in words. crosses(tilt): is that over the line?
 * field: does the field bend along? placed(tilt): called when it is let go, on the ten-step
 * scale. play: the ball only swings back, there is nothing to set, so readers may skip it.
 */
class Hand {
  constructor(stage, { label = "", says = String, crosses = () => false, field = false, placed, play = false }) {
    const hold = () => {
      const at = Number(this.element.value);
      const notch = Math.round(at / 10);
      if (notch !== this.notch) buzz(4);
      this.notch = notch;
      stage.hold(at, { field, crosses: crosses(10 * notch) });
      this.element.setAttribute("aria-valuetext", says(10 * notch));
    };
    const put = (tilt) => {
      this.set(tilt);
      placed(tilt, crosses(tilt));
    };
    this.says = says;
    this.element = h("input", {
      type: "range", class: "hand", min: -100, max: 100, step: 1, value: 0,
      "aria-label": label, "aria-hidden": play && "true", tabindex: play && "-1",
      oninput: hold,
      onchange: () => put(10 * Math.round(this.element.value / 10)),
      onkeydown: (event) => {
        if (!KEYS[event.key]) return;
        event.preventDefault();
        put(clamp(10 * (this.notch + Math.sign(KEYS[event.key]) * Math.abs(KEYS[event.key] / 10)), -100, 100));
      },
    });
  }

  set(tilt) {
    this.element.value = tilt;
    this.notch = Math.round(tilt / 10);
    this.element.setAttribute("aria-valuetext", this.says(tilt));
  }
}
