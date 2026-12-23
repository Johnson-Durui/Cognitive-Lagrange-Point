// What the tests of the page stand on: a browser, the folder web/ served the way GitHub Pages
// does it, and the local server with a made-up model behind it (tests/fake.py).
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { extname } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const ROOT = new URL("../../", import.meta.url);
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2" };
const FOLDER = "/Cognitive-Lagrange-Point/";

export const DESKTOP = { viewport: { width: 1440, height: 900 } };
export const LAPTOP = { viewport: { width: 1280, height: 720 } };
export const PHONE = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true };

async function freePort() {
  const server = createServer().listen(0, "127.0.0.1");
  await once(server, "listening");
  const { port } = server.address();
  server.close();
  return port;
}

export async function stand() {
  const pages = createServer(async (request, reply) => {
    const path = new URL(request.url, "http://x").pathname;
    const file = path.startsWith(FOLDER) && !path.includes("..") ? path.slice(FOLDER.length) || "index.html" : "";
    try {
      const body = await readFile(new URL(`web/${file}`, ROOT));
      reply.writeHead(200, { "Content-Type": TYPES[extname(file)] ?? "application/octet-stream" }).end(body);
    } catch {
      reply.writeHead(404).end("not found");
    }
  }).listen(0, "127.0.0.1");
  await once(pages, "listening");

  const port = await freePort();
  const python = spawn(process.env.PYTHON || "python", ["tests/fake.py", String(port)], { cwd: fileURLToPath(ROOT), stdio: ["ignore", "inherit", "inherit"] });
  const served = `http://127.0.0.1:${port}/`;
  for (let i = 0; ; i++) {
    if (await fetch(`${served}api/status`).then((r) => r.ok, () => false)) break;
    assert.ok(i < 100 && python.exitCode === null, "tests/fake.py did not start");
    await new Promise((done) => setTimeout(done, 200));
  }

  const args = ["--disable-gpu"];
  const browser = await chromium.launch({ args }).catch(() => chromium.launch({ args, channel: "chrome" }));
  return {
    public: `http://127.0.0.1:${pages.address().port}${FOLDER}`,
    served,
    /** A page in a fresh browser profile. It fails the test on any error, any failed request and any request to another host. */
    async open(url, { errors = [], ...options } = {}) {
      const context = await browser.newContext({ locale: "zh-CN", reducedMotion: "reduce", ...DESKTOP, ...options });
      const page = await context.newPage();
      const wrong = [];
      page.on("pageerror", (error) => wrong.push(error.stack));
      page.on("console", (message) => message.type() === "error" && wrong.push(`${message.text()} ${message.location().url}`));
      page.on("response", (answer) => answer.status() >= 400 && wrong.push(`${answer.status()} ${answer.url()}`));
      page.on("request", (request) => {
        const asked = new URL(request.url());
        if (!["data:", "blob:"].includes(asked.protocol) && asked.origin !== new URL(url).origin) wrong.push(`asked ${asked}`);
      });
      page.close_ = async () => {
        const left = wrong.filter((text) => !errors.some((known) => known.test(text)));
        await context.close();
        assert.deepEqual(left, []);
      };
      await page.goto(url);
      await page.waitForSelector("main > *");
      await page.evaluate(() => document.fonts.ready.then(() => {})); // the lines have their final length
      return page;
    },
    async close() {
      await browser.close();
      python.kill();
      pages.close();
    },
  };
}

/** Is the whole element inside the window, without scrolling? */
export async function inView(page, selector) {
  const { width, height } = page.viewportSize();
  for (const node of await page.locator(selector).all()) {
    const box = await node.boundingBox();
    if (!box || box.x < 0 || box.y < 0 || box.x + box.width > width + 0.5 || box.y + box.height > height + 0.5) return false;
  }
  return (await page.locator(selector).count()) > 0;
}

/** Everything on the page that is written over something else, or squeezed into a column. */
export const clashes = (page) =>
  page.evaluate(() => {
    const found = [];
    const box = (node) => {
      if (!node.firstChild || node.matches(".says")) return node.getBoundingClientRect();
      const range = document.createRange();
      range.selectNodeContents(node);
      return range.getBoundingClientRect(); // only the words, not the room around them
    };
    const apart = (part, upper, lower) => {
      const [these, those] = [upper, lower].map((names) => [...part.querySelectorAll(names)].map((node) => [node, box(node)]));
      for (const [one, a] of these) {
        for (const [other, b] of those) {
          const meet = a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
          if (one !== other && meet) found.push(`${one.textContent || one.className} / ${other.textContent || other.className}`);
        }
      }
    };
    for (const face of document.querySelectorAll(".face.large")) apart(face, ".choice > span", ".title h1 .phrase, .title .context .phrase, .cursor b, .choice > span");
    for (const row of document.querySelectorAll(".row")) apart(row, ".answer b, .answer .says", ".answer b, .answer .says, .mark");
    for (const entry of document.querySelectorAll(".entry")) apart(entry, ".name, .says", ".name, .says, .cut, .home");
    for (const words of document.querySelectorAll(".answer .says")) if (box(words).height > 190) found.push(`a column: ${words.textContent}`);
    return found;
  });

export const wider = (page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
export const number = (page) => page.locator(".face.large .cursor b").textContent();

/** Push one's own, with nothing but the keyboard. `tilts`: rest, two for every fact, rest once more. */
export async function pushOwn(page, base, { left = "留在现在的公司", right = "去那家小公司", asks = ["钱够不够？"], tilts }) {
  await page.goto(`${base}#self`);
  await page.locator(".pair textarea").nth(0).fill(left);
  await page.keyboard.press("Tab");
  await page.keyboard.type(right);
  await page.keyboard.press("Enter");
  const put = async (tilt) => {
    await page.keyboard.press("Home"); // the ball has the focus: go to the left end, then step by step
    for (let at = -100; at < tilt; at += 10) await page.keyboard.press("ArrowRight");
    assert.equal(await number(page), String(Math.abs(tilt) || 0));
    await page.keyboard.press("Enter");
  };
  await put(tilts[0]);
  for (const [i, ask] of asks.entries()) {
    if (i) await page.getByText("再加一件").click();
    await page.locator(".unknown li").nth(i).locator("input").first().fill(ask);
  }
  await page.keyboard.press("Enter");
  for (const tilt of tilts.slice(1)) await put(tilt);
  await page.waitForURL(/#mine\//);
  await page.waitForSelector(".verdict");
}
