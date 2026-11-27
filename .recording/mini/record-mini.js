const automator = require("C:/Users/jym1/AppData/Local/Temp/kb-mini-automation/node_modules/miniprogram-automator");
const fs = require("fs");
const path = require("path");

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const CAPTURE = process.env.MINI_CAPTURE === "1";
const FRAME_DIR = "D:/.XM/xm2/.recording/mini/frames-live";
let capturing = false;
let captureLoopPromise = null;

async function startCapture(mp) {
  if (!CAPTURE) return;
  fs.rmSync(FRAME_DIR, { recursive: true, force: true });
  fs.mkdirSync(FRAME_DIR, { recursive: true });
  capturing = true;
  const started = Date.now();
  const stamps = [];
  let index = 0;
  captureLoopPromise = (async () => {
    while (capturing) {
      const file = path.join(FRAME_DIR, `f-${String(index).padStart(5, "0")}.png`);
      const t = Date.now() - started;
      try {
        await mp.screenshot({ path: file });
        stamps.push({ file, t });
        index += 1;
      } catch (error) {
        console.error("FRAME ERROR", error && error.message ? error.message : error);
      }
      await sleep(80);
    }
    fs.writeFileSync(path.join(FRAME_DIR, "timestamps.json"), JSON.stringify(stamps));
    console.log("FRAMES", stamps.length);
  })();
}

async function stopCapture() {
  if (!CAPTURE) return;
  capturing = false;
  if (captureLoopPromise) await captureLoopPromise;
}

async function required(page, selector, label) {
  const element = await page.$(selector);
  if (!element) {
    throw new Error(`Missing ${label}: ${selector}`);
  }
  return element;
}

async function chat(mp, text, waitMs = 3200) {
  const page = await mp.currentPage();
  const input = await required(page, "input", "chat input");
  await input.input(text);
  await sleep(350);
  const send = await required(page, ".send-btn", "send button");
  await send.tap();
  await sleep(waitMs);
  return mp.currentPage();
}

(async () => {
  const mp = await automator.connect({ wsEndpoint: "ws://127.0.0.1:9420" });
  await startCapture(mp);
  await mp.switchTab("/pages/chat/index");
  await sleep(1200);

  let page = await mp.currentPage();
  console.log("STEP new-session");
  const newSession = await page.$(".link");
  if (newSession) {
    await newSession.tap();
    await sleep(1200);
  }

  console.log("STEP knowledge-query");
  page = await chat(mp, "年假有多少天？怎么计算？", 3500);
  await sleep(900);

  console.log("STEP evidence-sheet");
  const citations = await page.$$(".cite-chip");
  if (citations.length) {
    await citations[0].tap();
    await sleep(2600);
    const evidenceItems = await page.$$(".evidence-item");
    console.log("EVIDENCE ITEMS", evidenceItems.length);
    if (!evidenceItems.length) {
      throw new Error("证据夹没有加载引用内容");
    }
    const sheet = await page.$(".sheet-body");
    if (sheet) {
      await sheet.scrollTo(0, 1200);
      await sleep(2000);
      await sheet.scrollTo(0, await sheet.scrollHeight());
      await sleep(1800);
    }
    const close = await page.$(".sheet-close");
    if (close) {
      await close.tap();
      await sleep(1000);
    }
  }

  console.log("STEP low-confidence");
  page = await chat(mp, "公司年会有抽奖奖品吗？", 4200);
  await sleep(700);

  console.log("STEP feedback");
  const feedbackButtons = await page.$$(".fb");
  for (const button of feedbackButtons) {
    const text = await button.text();
    if (text && text.includes("有帮助")) {
      await button.tap();
      await sleep(900);
      break;
    }
  }

  console.log("STEP create-ticket");
  page = await chat(mp, "财务部三楼打印机坏了，帮我报修", 3200);
  await sleep(1000);
  await page.setData({ scrollInto: "chat-bottom" });
  await sleep(2000);
  const confirm = await page.$(".btn-signal");
  if (confirm) {
    await confirm.tap();
    await sleep(2500);
  }

  console.log("STEP tickets");
  await mp.switchTab("/pages/tickets/index");
  await sleep(1800);
  page = await mp.currentPage();

  let cards = await page.$$(".ticket-card");
  if (cards.length) {
    await cards[0].tap();
    await sleep(2400);
    const approve = await page.$(".sheet-actions .btn-signal");
    if (approve) {
      await approve.tap();
      await sleep(2200);
    }
  }

  console.log("STEP ticket-processing");
  cards = await page.$$(".ticket-card");
  if (cards.length) {
    await cards[0].tap();
    await sleep(1600);
    const next = await page.$(".sheet-actions .btn-primary");
    if (next) {
      await next.tap();
      await sleep(2000);
    }
  }

  console.log("STEP ticket-resolved");
  cards = await page.$$(".ticket-card");
  if (cards.length) {
    await cards[0].tap();
    await sleep(1000);
    const next = await page.$(".sheet-actions .btn-primary");
    if (next) {
      await next.tap();
      await sleep(1800);
    }
  }

  console.log("STEP new-ticket-form");
  const add = await page.$(".add-btn");
  if (add) {
    await add.tap();
    await sleep(1000);
    const title = await required(page, ".form-body input", "ticket title input");
    await title.input("演示：会议室投影仪无信号");
    const description = await required(page, ".form-body textarea", "ticket description");
    await description.input("8 楼大会议室投影仪无法识别 HDMI 信号，下午客户来访需要使用。");
    await sleep(1600);
    const submit = await required(page, ".form-submit", "ticket submit");
    await submit.tap();
    await sleep(2200);
  }

  console.log("STEP filters");
  const chips = await page.$$(".filter-chip");
  if (chips[1]) {
    await chips[1].tap();
    await sleep(1000);
  }
  if (chips[0]) {
    await chips[0].tap();
    await sleep(1000);
  }

  console.log("STEP about");
  await mp.switchTab("/pages/about/index");
  await sleep(3200);

  await stopCapture();
  console.log("MINI DEMO DONE");
  process.exit(0);
})().catch((error) => {
  console.error("MINI DEMO ERROR", error && error.stack ? error.stack : error);
  process.exit(1);
});
