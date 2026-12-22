// Makes the pictures of the README, and the card that links to the page show, from the page itself.
//
//     npm ci && npx playwright install chromium
//     node scripts/pictures.mjs              all of them
//     node scripts/pictures.mjs hero push    some of them: hero, how, map, push, card
//
// Everything in them is drawn by the modules in web/ from the recorded runs. The moving one is
// the page itself, filmed with a clock that stands still while each frame is taken.

import { once } from "node:events";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { extname } from "node:path";
import { chromium } from "playwright";

const ROOT = new URL("../", import.meta.url);
const OUT = new URL("docs/pictures/", ROOT);
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2" };
const wanted = process.argv.slice(2);
const want = (name) => !wanted.length || wanted.includes(name);
const LOOKS = [["zh", false], ["zh", true], ["en", false], ["en", true]];
const fileOf = (name, lang, night) => new URL(`${name}${night ? "-dark" : ""}${lang === "en" ? ".en" : ""}.webp`, OUT);

const server = createServer(async (request, reply) => {
  const path = new URL(request.url, "http://x").pathname;
  const body = await readFile(new URL(`.${path.endsWith("/") ? `${path}index.html` : path}`, ROOT)).catch(() => null);
  reply.writeHead(body ? 200 : 404, { "Content-Type": TYPES[extname(path)] ?? "text/html" }).end(body);
}).listen(0, "127.0.0.1");
await once(server, "listening");
const home = `http://127.0.0.1:${server.address().port}`;
const args = ["--disable-gpu"];
const browser = await chromium.launch({ args }).catch(() => chromium.launch({ args, channel: "chrome" }));
await mkdir(OUT, { recursive: true });

async function open(address, options) {
  const page = await (await browser.newContext(options)).newPage();
  page.on("pageerror", (error) => { throw error; });
  await page.goto(home + address);
  return page;
}

/** PNG in, WebP out; the browser does the work. */
const encoder = await open("/scripts/pictures.html");
const toWebp = async (png, quality, change = false) => {
  const done = await encoder.evaluate((what) => encode(...what), [png.toString("base64"), quality, change]);
  return done && { ...done, bytes: Buffer.from(done.bytes, "base64") };
};

async function keep(file, bytes) {
  await writeFile(file, bytes);
  console.log(`${file.pathname.split("/").slice(-3).join("/")}  ${Math.round(bytes.length / 1024)} KB`);
}

for (const name of ["hero", "how", "map"].filter(want)) {
  const page = await open("/scripts/pictures.html", { viewport: { width: 1200, height: 1600 }, deviceScaleFactor: 2 });
  for (const [lang, night] of LOOKS) {
    const height = await page.evaluate((what) => draw(what), { name, lang, night });
    const png = await page.screenshot({ clip: { x: 0, y: 0, width: 1200, height } });
    await keep(fileOf(name, lang, night), (await toWebp(png, 0.86)).bytes);
  }
}

if (want("card")) {
  const page = await open("/scripts/pictures.html", { viewport: { width: 1200, height: 630 } });
  await page.evaluate((what) => draw(what), { name: "card", lang: "zh", night: false });
  await keep(new URL("web/card.png", ROOT), await page.screenshot());
}

if (want("push")) for (const [lang, night] of LOOKS) await film(lang, night);

/** The first screen: a pointer touches one answer and then the other one, so the end leads into the beginning. */
async function film(lang, night) {
  const [width, sharp, quality] = [720, 1.2, 0.3]; // a visitor loads this unasked, so it stays below 1.5 MB
  const page = await open(`/web/?lang=${lang}`, { viewport: { width, height: 900 }, deviceScaleFactor: sharp, bypassCSP: true });
  await page.clock.install({ time: new Date("2027-01-01T08:00:00Z") });
  await page.reload();
  await page.waitForSelector(".hero");
  await page.addStyleTag({ content: `* { transition: none !important } .title, .example > .state ~ * { visibility: hidden }
    #pointer { position: fixed; z-index: 9; left: 0; top: 0; pointer-events: none; fill: var(--paper); stroke: var(--line); stroke-width: 1.6 }` });
  await page.evaluate((dark) => {
    document.documentElement.classList.toggle("night", dark);
    document.body.insertAdjacentHTML("beforeend", `<svg id="pointer" width="24" height="30"><path d="M2 2v21l5.5-5 4 9 4-2-4-8.500h8z"/></svg>`);
    return document.fonts.ready;
  }, night);
  await page.clock.pauseAt(new Date("2027-01-01T09:00:00Z"));

  const [red, black] = [".hero .answer.red", ".hero .answer:not(.red)"];
  const motto = await page.locator(".motto").boundingBox();
  const top = Math.round(motto.y + motto.height - 8); // the bar and the title are left out, the picture above has them
  let height = 0; // room for the longest thing it says
  for (const answer of [red, black]) {
    await page.click(answer);
    const { y, height: tall } = await page.locator(".example .state").boundingBox();
    height = Math.max(height, 10 * Math.ceil((y + tall + 12 - top) / 10));
  }
  await page.mouse.move(0, 0);
  await page.clock.runFor(5000);

  const frames = []; // { left, top, width, height, bytes, time }
  let at;
  async function shoot(ms, step) {
    for (let time = 0; time < ms; time += step) {
      await page.clock.runFor(step);
      const png = await page.screenshot({ clip: { x: 0, y: top, width, height } });
      const frame = await toWebp(png, quality, frames.length > 0);
      if (frame) frames.push({ ...frame, time: step });
      else frames.at(-1).time += step;
    }
  }
  const put = ([x, y]) => page.evaluate(([x, y]) => (document.getElementById("pointer").style.transform = `translate(${x}px, ${y}px)`), [x, y]);
  async function moveTo(target, ms) {
    const from = at;
    const step = 40;
    for (let time = step; time <= ms; time += step) {
      const u = time / ms;
      const eased = u * u * (3 - 2 * u);
      at = from.map((v, i) => v + (target[i] - v) * eased);
      await put(at);
      await shoot(step, step);
    }
  }
  const centre = async (selector, dx) => { const box = await page.locator(selector).boundingBox(); return [box.x + box.width / 2 + dx, box.y + box.height * 0.6]; };

  async function touch(answer) {
    await moveTo(await centre(`${answer} .says`, 40), 600);
    await page.click(answer);
    await shoot(920, 46); // fast at first, so more frames
    await shoot(2560, 80);
  }

  at = await centre(`${black} .says`, 40);
  await put(at);
  await shoot(700, 700);
  await touch(red);
  await touch(black);
  await keep(fileOf("push", lang, night), animated(frames, Math.round(sharp * width), Math.round(sharp * height)));
  await page.context().close();
}

/** An animated WebP from still ones, see https://developers.google.com/speed/webp/docs/riff_container */
function animated(frames, width, height) {
  const u24 = (n) => [n & 255, (n >> 8) & 255, (n >> 16) & 255];
  const chunk = (name, body) => {
    const size = Buffer.alloc(4);
    size.writeUInt32LE(body.length);
    return Buffer.concat([Buffer.from(name), size, body, Buffer.alloc(body.length % 2)]);
  };
  const parts = frames.map(({ left, top, width: w, height: tall, time, bytes }) => {
    const NO_BLENDING = 2;
    const place = [...u24(left / 2), ...u24(top / 2), ...u24(w - 1), ...u24(tall - 1), ...u24(time), NO_BLENDING];
    let at = 12; // behind the header of the still picture stand its chunks; only the picture itself is wanted
    while (bytes.toString("latin1", at, at + 4) !== "VP8 ") at += 8 + bytes.readUInt32LE(at + 4) + (bytes.readUInt32LE(at + 4) % 2);
    return chunk("ANMF", Buffer.concat([Buffer.from(place), bytes.subarray(at)]));
  });
  const ANIMATION = 2;
  const head = chunk("VP8X", Buffer.from([ANIMATION, 0, 0, 0, ...u24(width - 1), ...u24(height - 1)]));
  return chunk("RIFF", Buffer.concat([Buffer.from("WEBP"), head, chunk("ANIM", Buffer.from([255, 255, 255, 255, 0, 0])), ...parts]));
}

server.close();
await Promise.race([browser.close(), new Promise((done) => setTimeout(done, 5000))]);
process.exit(0);
