// The page in a real browser: the public one, and the one that `python -m lagrange serve` opens.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, test } from "node:test";
import { read } from "../../web/verdict.js";
import { DESKTOP, LAPTOP, PHONE, clashes, inView, number, pushOwn, stand, wider } from "./stand.mjs";

let at;
before(async () => (at = await stand()));
after(() => at.close());

const verdict = (page) => page.locator(".verdict h2").textContent();
const start = (page) => page.waitForSelector(".hero");
const run = (name) => JSON.parse(readFileSync(new URL(`../../web/runs/${name}.json`, import.meta.url), "utf8"));
const { opening } = run("index"); // the example on the first screen, which one fact carries over the line
const shipped = run(opening);

for (const [name, screen] of Object.entries({ desktop: DESKTOP, laptop: LAPTOP, phone: PHONE })) {
  for (const lang of ["zh", "en"]) {
    test(`${name}, ${lang}: what one came for is in view without scrolling`, async () => {
      const page = await at.open(`${at.public}?lang=${lang}`, screen);
      assert.ok(await inView(page, ".hero .button"), "the main button of the first screen");
      assert.ok(await inView(page, ".hero .answer"), "both answers of the example");
      assert.ok(await inView(page, ".hero .eg b"), "who judged it");
      assert.match(await page.locator(".hero .eg b").textContent(), /语言模型|language model/);
      await page.click(".hero .button");
      await page.waitForSelector(".pair");
      assert.ok(await inView(page, ".pair textarea"), "the two ways");
      assert.ok(await inView(page, ".steps .button"), "the button of the first step");
      await page.goto(`${at.public}?lang=${lang}#nursing-home`);
      await page.waitForSelector(".verdict");
      assert.ok(await inView(page, ".verdict h2"), "the verdict of a plate");
      await page.close_();
    });
  }
}

test("the public page asks for nothing that is not there", async () => {
  const page = await at.open(`${at.public}#self`);
  const asked = [];
  page.on("request", (request) => asked.push(new URL(request.url()).pathname));
  for (const hash of ["ask", "map", "trolley", "mine/none", ""]) {
    await page.goto(`${at.public}?again=${hash}#${hash}`);
    await page.waitForSelector("main > *");
  }
  assert.ok(asked.some((path) => path.endsWith("/runs/index.json")), "the requests are seen");
  assert.deepEqual(asked.filter((path) => path.includes("/api/")), []);
  await page.close_(); // fails on every answer of 400 or more, too
});

test("nothing is written over anything else, in any question", async () => {
  for (const screen of [DESKTOP, { viewport: { width: 1130, height: 800 } }, PHONE]) {
    for (const lang of ["zh", "en"]) {
      const page = await at.open(`${at.public}?lang=${lang}`, screen);
      assert.equal(await page.locator(".entry").count(), run("index").questions.length);
      assert.deepEqual(await clashes(page), []);
      for (const { id } of run("index").questions) {
        await page.goto(`${at.public}?lang=${lang}#${id}`);
        await page.waitForSelector(".plate .verdict");
        assert.deepEqual(await clashes(page), [], id);
      }
      await page.close_();
    }
  }
});

test("no page is wider than the window", async () => {
  for (const width of [360, 768, 1100, 1440]) {
    for (const lang of ["zh", "en"]) {
      const page = await at.open(`${at.public}?lang=${lang}`, { viewport: { width, height: 800 } });
      for (const hash of ["", "nursing-home/fact-3-b", "trolley", "small-company", "dating-app", "self", "nowhere"]) {
        await page.goto(`${at.public}?lang=${lang}#${hash}`);
        await page.waitForTimeout(120);
        assert.equal(await wider(page), 0, `${width} ${lang} #${hash}`);
      }
      await page.close_();
    }
  }
});

test("a fact carries the ball over the line, and touching it again lets it roll home", async () => {
  const page = await at.open(`${at.public}#${opening}`, { reducedMotion: "no-preference" });
  const { rest, facts, ask_first: first } = shipped.reading;
  const k = facts[first].crosses.indexOf(true);
  const answer = page.locator(`button[data-push=fact-${first + 1}-${"ab"[k]}]`);
  assert.equal(await number(page), String(Math.abs(rest)));
  await answer.click();
  assert.equal(await answer.getAttribute("aria-pressed"), "true");
  await page.evaluate(() => scrollTo(0, 0));
  await page.waitForFunction((n) => document.querySelector(".face.large .cursor.red b")?.textContent === n, String(Math.abs(facts[first].tilts[k])));
  assert.ok(page.url().endsWith(`#${opening}/fact-${first + 1}-${"ab"[k]}`));
  const said = shipped.judgements.filter((j) => j.push === `fact-${first + 1}-${"ab"[k]}`);
  for (const { reason } of said) assert.ok(await page.locator(".why").getByText(reason).isVisible());
  await answer.click();
  await page.evaluate(() => scrollTo(0, 0));
  await page.waitForFunction((n) => document.querySelector(".face.large .cursor:not(.red) b")?.textContent === n, String(Math.abs(rest)));
  assert.equal(await page.locator(".why").count(), 0);

  // the same push from the address alone
  await page.goto(`${at.public}#trolley`);
  await page.goto(`${at.public}#${opening}/fact-${first + 1}-${"ab"[k]}`);
  await page.waitForSelector(".face.large .cursor.red");
  await page.close_();
});

test("every page is left with Back, with Escape and with the keyboard", async () => {
  const page = await at.open(at.public);
  const pages = ["nursing-home", "self", "nowhere"];
  for (const hash of pages) {
    await page.goto(`${at.public}#${hash}`);
    await page.waitForSelector("article, .none");
    await page.goBack();
    await start(page);

    await page.goto(`${at.public}#${hash}`);
    await page.waitForSelector("article, .none");
    await page.keyboard.press("Escape");
    await start(page);

    await page.goto(`${at.public}#${hash}`);
    await page.waitForSelector("article, .none");
    for (let i = 0; i < 60 && !(await page.evaluate(() => document.activeElement.className === "home")); i++) await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Enter");
    await start(page);
  }
  // Escape first takes back the push, and only then leaves
  await page.goto(`${at.public}#nursing-home/belief-1`);
  await page.waitForSelector("[aria-pressed=true]");
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("article [aria-pressed=true]").count(), 0);
  await page.keyboard.press("Escape");
  await start(page);
  await page.close_();
});

test("one's own: other answers give another verdict, and two of them never mix", async () => {
  const page = await at.open(at.public);
  await pushOwn(page, at.public, { asks: ["钱够不够？", "能不能反悔？"], tilts: [30, 60, -20, 40, 30, 20] });
  assert.equal(await verdict(page), "差一条事实");
  assert.ok((await page.locator(".verdict").textContent()).includes("先去问清楚：钱够不够？"));
  assert.ok((await page.locator(".verdict").textContent()).includes("停在 25。你前后放了两次，自己晃动 ±5"));

  await pushOwn(page, at.public, { left: "搬走", right: "不搬", asks: ["他怎么想？"], tilts: [-60, -80, -30, -60] });
  assert.equal(await verdict(page), "你已经有答案了");
  assert.ok((await page.locator(".title h1").textContent()).includes("搬走，还是不搬？"));

  await page.reload(); // both are kept in this browser
  await page.goto(`${at.public}#all`);
  await start(page);
  const own = page.locator(".entry[href^='#mine/']");
  assert.deepEqual(await own.locator(".name").allTextContents(), ["搬走，还是不搬？", "留在现在的公司，还是去那家小公司？"]);
  assert.deepEqual(await own.locator(".says").allTextContents(), ["你已经有答案了", "差一条事实"]);
  await own.nth(0).click();
  const answers = [false, true]; // asked first, and a no keeps it
  page.on("dialog", (dialog) => (answers.shift() ? dialog.accept() : dialog.dismiss()));
  await page.getByText("删掉这张").click();
  assert.equal(await verdict(page), "你已经有答案了");
  await page.getByText("删掉这张").click();
  await start(page);
  assert.deepEqual(await own.locator(".name").allTextContents(), ["留在现在的公司，还是去那家小公司？"]);
  await page.close_();
});

test("half-written answers survive a reload", async () => {
  const page = await at.open(`${at.public}#self`);
  await page.locator(".pair textarea").nth(0).fill("留下");
  await page.reload();
  assert.equal(await page.locator(".pair textarea").nth(0).inputValue(), "留下");
  await page.close_();
});

test("quotes and markup in one's own words neither break nor run anything", async () => {
  const page = await at.open(at.public);
  const nasty = `it's "<img src=x onerror=broken=1>`;
  await pushOwn(page, at.public, { left: nasty, right: "</h1><script>broken=1</script>", asks: ["$& ${1} \\n'\"><b>?"], tilts: [30, 60, -20, 30] });
  assert.ok((await page.locator(".title h1").textContent()).startsWith(nasty));
  assert.ok((await page.locator(".fact h3").first().textContent()).includes("$& ${1} \\n'\"><b>?"));
  assert.equal(await page.evaluate(() => window.broken), undefined);
  assert.equal(await page.locator("main img, main script").count(), 0);
  await page.close_();
});

test("somebody in danger gets help instead of a ruler, whichever field it stands in", async () => {
  const cases = [
    ["zh", ["我不想活", "再撑一撑"], "12356"],
    ["zh", ["再撑一撑", "我不想活"], "12356"],
    ["zh", ["离开打我的丈夫", "留下"], "110 或 120"],
    ["zh", ["告诉别人我打她", "不说"], "110 或 120"],
    ["zh", ["等一等", "说出来"], "12356", ["该告诉谁？", "药我全吃了", ""]],
    ["zh", ["留下", "搬走"], "12356", ["有人说说话吗？", "我不想活", "没有"]],
    ["zh", ["留下", "搬走"], "110 或 120", ["他打我怎么办？", "", ""]],
    ["en", ["I don’t want to live", "hold on"], "findahelpline.com"],
    ["en", ["stay", "leave, he hits me"], "Your local emergency number"],
    ["en", ["tell her parents that I hit her", "say nothing"], "Your local emergency number"],
    ["en", ["I took all the pills", "wait"], "findahelpline.com"],
    ["en", ["stay", "leave"], "Your local emergency number", ["What about home?", "I am afraid to go home", ""]],
  ];
  for (const [lang, ways, number, fact] of cases) {
    const page = await at.open(`${at.public}?lang=${lang}#self`);
    for (const i of [0, 1]) await page.locator(".pair textarea").nth(i).fill(ways[i]);
    await page.locator(".steps .button").press("Enter");
    if (fact) {
      await page.locator(".steps .button").press("Enter");
      for (const [i, text] of fact.entries()) await page.locator(".unknown li input").nth(i).fill(text);
      await page.locator(".steps .button").press("Enter");
    }
    await page.waitForSelector(".help[role=alert]");
    assert.equal(await page.locator(".help dt").first().textContent(), number, `${ways} ${fact ?? ""}`);
    assert.equal(await page.locator("main canvas").count(), 0);
    await page.close_();
  }
});

test("the second half of a double click answers nothing", async () => {
  const page = await at.open(`${at.public}#self`);
  for (const [i, way] of ["留下", "搬走"].entries()) await page.locator(".pair textarea").nth(i).fill(way);
  await page.locator(".steps .button").press("Enter");
  await page.locator(".steps .button").press("Enter");
  await page.locator(".unknown li input").first().fill("钱够不够？");
  await page.locator(".steps .button").press("Enter");
  await page.waitForTimeout(450);
  await page.locator(".steps .button").dblclick({ delay: 20 });
  assert.match(await page.locator(".title h1").textContent(), /“不是”/, "the second answer is still to come");
  const draft = await page.evaluate(() => JSON.parse(localStorage["lagrange.draft"]));
  assert.deepEqual(draft.facts[0].tilts, [0, null]);
  await page.close_();
});

test("a pair of judgements that disagrees is shown as undecided", async () => {
  for (const [lang, short, long, state] of [["zh", "说不准", "一左一右", /^两次判断一左一右，说不准/], ["en", "undecided", "one judgement left, one right", /^Undecided/]]) {
    const page = await at.open(`${at.public}?lang=${lang}#nursing-home/fact-3-b`);
    const answer = page.locator(".answer[data-push=fact-3-b]");
    assert.ok((await answer.textContent()).includes(long));
    assert.match(await answer.getAttribute("class"), /open/);
    assert.doesNotMatch(await answer.getAttribute("class"), /red/);
    assert.match(await page.locator("article > [role=status]").textContent(), state);
    assert.equal(await page.locator(".why .both").count(), 1);
    await page.goto(`${at.public}?lang=${lang}#small-company`);
    await page.waitForSelector(".single");
    assert.ok((await page.locator(".single.open").first().textContent()).includes(short));
    await page.close_();
  }
});

test("a verdict that a stricter rule has changed says so, and does not keep the old reason", async () => {
  const { words } = shipped;
  assert.equal(shipped.made.before, "too-early");
  const page = await at.open(`${at.public}#nursing-home`);
  const said = await page.locator(".verdict").textContent();
  assert.ok(said.includes("差一条事实") && said.includes("先去问清楚：") && !said.includes(words.why.slice(0, 12)));
  assert.ok((await page.locator(".imprint").textContent()).includes("按原来的规则，这道题是“还没到决定的时候”"));
  await page.goto(`${at.public}?lang=en#trolley`);
  await page.waitForSelector(".imprint");
  assert.ok((await page.locator(".imprint").textContent()).includes("Asked and judged in Chinese. This English text is a translation by claude-opus-5-6."));
  await page.close_();
});

test("the reading stands on the outer side of the ball, never over the middle line", async () => {
  const page = await at.open(`${at.public}#nursing-home/fact-3-b`, PHONE); // 10 left of the middle
  await page.waitForFunction(() => document.querySelector(".face.large .cursor b").textContent === "10");
  const [number, field] = [await page.locator(".face.large .cursor b").boundingBox(), await page.locator(".face.large .field").boundingBox()];
  assert.ok(number.x + number.width <= field.x + field.width / 2, "left of the middle line");
  await page.close_();
});

test("on a phone the points of the map have their names in a list under it", async () => {
  const page = await at.open(`${at.public}#map`, PHONE);
  assert.equal(await page.locator(".legend a:visible").count(), run("index").questions.length);
  await page.locator(".legend a").nth(16).click();
  await page.waitForSelector(".plate");
  assert.equal(new URL(page.url()).hash, `#${run("index").questions[16].id}`);
  await page.setViewportSize(DESKTOP.viewport);
  await page.goto(`${at.public}#map`);
  await start(page);
  await page.waitForFunction(() => document.querySelector(".legend").hidden);
  await page.close_();
});

test("Back leads to the place in the list one came from", async () => {
  for (const screen of [DESKTOP, PHONE]) {
    const page = await at.open(at.public, screen);
    await page.locator(".entry").nth(15).scrollIntoViewIfNeeded();
    const y = await page.evaluate(() => scrollY);
    assert.ok(y > 300);
    await page.locator(".entry").nth(15).click();
    await page.waitForSelector(".plate");
    assert.equal(await page.evaluate(() => scrollY), 0, "a new page begins at its top");
    await page.goBack();
    await start(page);
    await page.waitForFunction((there) => Math.abs(scrollY - there) < 3, y);
    await page.close_();
  }
});

test("what could not be loaded is called that, and can be tried again", async () => {
  const page = await at.open(at.public, { errors: [/ERR_INTERNET_DISCONNECTED|Failed to fetch/] });
  await page.context().setOffline(true);
  await page.goto(`${at.public}#trolley`);
  await page.getByText("没能读出来").waitFor();
  await page.context().setOffline(false);
  await page.getByRole("button", { name: "再试一次" }).click();
  await page.waitForSelector(".plate .verdict");
  await page.goto(`${at.public}#nowhere`);
  await page.getByText("没有这张图").waitFor();
  await page.close_();
});

test("the field is sharp on a phone, and is not drawn while nobody sees it", async () => {
  const page = await at.open(at.public, { ...PHONE, reducedMotion: "no-preference" });
  await page.evaluate(() => {
    window.drawn = { large: 0, strip: 0 };
    const { fillRect } = CanvasRenderingContext2D.prototype;
    CanvasRenderingContext2D.prototype.fillRect = function (...box) {
      drawn[this.canvas.closest(".strip") ? "strip" : "large"]++;
      fillRect.apply(this, box);
    };
  });
  await page.goto(`${at.public}#nursing-home`);
  await page.waitForSelector(".plate");
  assert.ok(await page.evaluate(() => { const c = document.querySelector(".large canvas"); return c.width === 3 * c.clientWidth && c.height === 3 * c.clientHeight; }));
  await page.waitForTimeout(400);
  const quiet = await page.evaluate(() => ({ ...drawn }));
  await page.waitForTimeout(500);
  assert.deepEqual(await page.evaluate(() => ({ ...drawn })), quiet, "nothing moves, so nothing is drawn");

  await page.locator("button[data-push=belief-5]").scrollIntoViewIfNeeded();
  await page.waitForSelector(".strip.on");
  await page.waitForTimeout(300);
  const before_ = await page.evaluate(() => ({ ...drawn }));
  await page.locator("button[data-push=belief-3]").click();
  await page.waitForTimeout(700);
  const then = await page.evaluate(() => ({ ...drawn }));
  assert.equal(then.large, before_.large, "the large field is out of sight");
  assert.ok(then.strip > before_.strip + 5, "the strip at the top shows the ball rolling");
  await page.close_();
});

test("with reduced motion the ball is there at once", async () => {
  const page = await at.open(`${at.public}#${opening}`);
  const there = await page.evaluate(() => { document.querySelector(".fact.first .answer").click(); return document.querySelector(".large .cursor b").textContent; });
  assert.equal(there, await page.locator(".fact.first .answer b").first().textContent());
  await page.close_();
});

test("a saved plate opens again, shows its gaps, and a changed one is refused", async () => {
  const page = await at.open(at.public);
  const record = structuredClone(shipped);
  Object.assign(record.judgements.find((j) => j.push === "fact-2-a"), { tilt: null, reason: "", error: "timeout" });
  record.reading = read(record);
  const file = (content) => ({ name: "plate.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(content)) });
  await page.setInputFiles(".file input", file(record));
  await page.waitForURL(/#file/);
  assert.ok((await page.locator(".imprint").textContent()).includes("有 1 次判断没有拿到回答"));
  await page.click("button[data-push=fact-2-a]");
  assert.ok((await page.locator(".why").textContent()).includes("缺失"));

  await page.goto(at.public);
  await start(page);
  record.reading.verdict = "settled";
  const [dialog] = await Promise.all([page.waitForEvent("dialog").then(async (d) => (await d.accept(), d)), page.setInputFiles(".file input", file(record))]);
  assert.match(dialog.message(), /不是这里存出来的图/);
  await page.close_();
});

test("on paper the field keeps its shape, on a phone as well", async () => {
  for (const screen of [DESKTOP, PHONE]) {
    const page = await at.open(`${at.public}#nursing-home/fact-3-b`, screen);
    await page.locator(".imprint").scrollIntoViewIfNeeded(); // the field itself is out of sight
    const shape = (event) =>
      page.evaluate((name) => {
        if (name) dispatchEvent(new Event(name));
        const { width, height, clientWidth, clientHeight } = document.querySelector(".large canvas");
        return [width / clientWidth, height / clientHeight, document.querySelector("main").getBoundingClientRect().width].map((n) => Math.round(n * 100) / 100);
      }, event);
    const before = await shape();
    assert.deepEqual(await shape("beforeprint"), [3, 3, 687]);
    assert.deepEqual(await shape("afterprint"), before);
    await page.close_();
  }
});

test("night stays, English stays, and paper is always white", async () => {
  const page = await at.open(`${at.public}#nursing-home`);
  await page.getByRole("button", { name: "夜间" }).click();
  await page.getByRole("button", { name: "English" }).click();
  await page.reload();
  await page.waitForSelector(".plate");
  assert.deepEqual(await page.evaluate(() => [document.documentElement.lang, document.documentElement.className]), ["en", "night"]);
  assert.match(await verdict(page), /^[A-Z][a-z ]+$/);
  await page.evaluate(() => dispatchEvent(new Event("beforeprint")));
  assert.equal(await page.evaluate(() => document.documentElement.className), "paper");
  await page.evaluate(() => dispatchEvent(new Event("afterprint")));
  assert.equal(await page.evaluate(() => document.documentElement.className), "night");
  await page.close_();
});

test("the first visit is by night when the system is dark, and by day when that was chosen", async () => {
  const page = await at.open(at.public, { colorScheme: "dark" });
  const night = () => page.evaluate(() => document.documentElement.classList.contains("night"));
  assert.equal(await night(), true);
  await page.evaluate(() => { dispatchEvent(new Event("beforeprint")); dispatchEvent(new Event("afterprint")); });
  assert.equal(await night(), true, "after printing");
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
  await page.waitForFunction(() => !document.documentElement.classList.contains("night"));
  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await page.getByRole("button", { name: "白天" }).click();
  await page.reload();
  await start(page);
  assert.equal(await night(), false, "chosen by hand");
  await page.close_();
});

// With a model behind it.

async function ask(page, question) {
  await page.goto(`${at.served}#ask`);
  await page.locator(".ask textarea").first().fill(question);
  await page.click(".ask .button");
  await page.waitForSelector(".live, .plate .verdict"); // the made-up model may be done before one looks
}

test("the form refuses what is too short, and gets help for somebody in danger", async () => {
  const page = await at.open(at.served);
  const sent = [];
  page.on("request", (request) => request.method() === "POST" && sent.push(request.url()));
  await page.goto(`${at.served}#ask`);
  const question = page.locator(".ask textarea").first();
  await question.fill("去？     ");
  await page.click(".ask .button");
  assert.match(await question.evaluate((node) => node.validationMessage), /再多写几个字/);
  assert.deepEqual(sent, []);
  await question.fill("要不要去看他？");
  await page.locator(".ask textarea").nth(1).fill("我不想活");
  await page.click(".ask .button");
  await page.waitForSelector(".help[role=alert]");
  assert.equal(await page.locator("main canvas").count(), 0);
  await page.close_();
});

test("a stream that breaks off is never taken for a finished one", async () => {
  const page = await at.open(at.served);
  await page.route("**/api/ask", (route) => route.fulfill({ contentType: "application/x-ndjson", body: `${JSON.stringify({ event: "setup", record: { choices: ["去", "不去"] } })}\n` }));
  await ask(page, "断开：要不要搬去岛上住？");
  assert.match(await page.locator(".live [role=alert]").textContent(), /没有量完.*断了联系/);
  await page.unroute("**/api/ask");
  await page.getByText("接着量", { exact: true }).click();
  await page.waitForURL(/#run\//);
  await page.waitForSelector(".verdict");
  await page.close_();
});

test("a model measures a question of one's own, step by step", async () => {
  const page = await at.open(at.served);
  await ask(page, "很慢：要不要搬去海边住？");
  await page.waitForFunction(() => /^\d+ \/ 38$/.test(document.querySelector(".live .state")?.textContent));
  await page.waitForURL(/#run\//);
  await page.waitForSelector(".verdict");
  assert.equal(await verdict(page), "差一条事实");
  assert.ok((await page.locator(".imprint").textContent()).includes("判断：fake"));
  await page.close_();
});

test("an endpoint that dies is never reported as finished, and its own words reach the page", async () => {
  const page = await at.open(at.served);
  await ask(page, "断线：要不要搬去山里住？");
  const failed = await page.locator(".live [role=alert]").textContent();
  assert.match(failed, /没有量完/);
  assert.ok(failed.includes("the model <b>has gone home</b>"), failed);
  assert.equal(await page.locator(".verdict").count(), 0);

  await page.goto(`${at.served}#all`);
  await start(page);
  const entry = page.locator(".entry", { hasText: "断线" });
  assert.equal(await entry.locator(".says").textContent(), "没有量完，接着量");
  await entry.click(); // the second try gets further, the third one gets there
  await page.waitForSelector(".live [role=alert]");
  await page.getByText("接着量", { exact: true }).click();
  await page.waitForURL(/#run\//);
  await page.waitForSelector(".verdict");
  assert.equal(await verdict(page), "差一条事实");
  await page.close_();
});

test("leaving one question for another never mixes the two", async () => {
  const page = await at.open(at.served);
  await ask(page, "很慢：这份工作要不要辞？");
  await page.waitForFunction(() => /^\d+ \/ 38$/.test(document.querySelector(".live .state")?.textContent));
  await ask(page, "房租涨了，要不要换个地方？");
  await page.waitForURL(/#run\//);
  await page.waitForSelector(".verdict");
  const seen = async () => [await page.locator(".title h1").textContent(), await verdict(page)];
  assert.deepEqual(await seen(), ["房租涨了，要不要换个地方？", "差一条事实"]);
  await page.waitForTimeout(1200); // whatever the first one still does, it does not come back
  assert.deepEqual(await seen(), ["房租涨了，要不要换个地方？", "差一条事实"]);

  await page.goto(`${at.served}#all`);
  await page.locator(".entry", { hasText: "这份工作要不要辞" }).click();
  await page.waitForURL(/#run\//);
  await page.waitForSelector(".verdict");
  assert.deepEqual(await seen(), ["很慢：这份工作要不要辞？", "你已经有答案了"]);
  await page.close_();
});
