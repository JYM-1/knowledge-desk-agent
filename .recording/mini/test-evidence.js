const automator = require("C:/Users/jym1/AppData/Local/Temp/kb-mini-automation/node_modules/miniprogram-automator");

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

(async () => {
  const mp = await automator.connect({ wsEndpoint: "ws://127.0.0.1:9420" });
  let page = await mp.currentPage();
  const input = await page.$("input");
  await input.input("年假有多少天？怎么计算？");
  await sleep(350);
  const send = await page.$(".send-btn");
  await send.tap();
  await sleep(3800);
  page = await mp.currentPage();
  const chips = await page.$$(".cite-chip");
  console.log("CHIPS", chips.length);
  if (!chips.length) throw new Error("no citation chips");
  await chips[0].tap();
  await sleep(2200);
  const items = await page.$$(".evidence-item");
  console.log("EVIDENCE ITEMS", items.length);
  await mp.screenshot({ path: "D:/.XM/xm2/.recording/mini/evidence-fixed.png" });
  if (!items.length) throw new Error("evidence sheet empty");
  process.exit(0);
})().catch((error) => {
  console.error("TEST ERROR", error && error.stack ? error.stack : error);
  process.exit(1);
});
