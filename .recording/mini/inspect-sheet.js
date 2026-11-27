const automator = require("C:/Users/jym1/AppData/Local/Temp/kb-mini-automation/node_modules/miniprogram-automator");

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

(async () => {
  const mp = await automator.connect({ wsEndpoint: "ws://127.0.0.1:9420" });
  let page = await mp.currentPage();
  const input = await page.$("input");
  await input.input("年假有多少天？怎么计算？");
  await sleep(300);
  await (await page.$(".send-btn")).tap();
  await sleep(3800);
  page = await mp.currentPage();
  const chips = await page.$$(".cite-chip");
  await chips[0].tap();
  await sleep(1500);
  const sheet = await page.$(".sheet-body");
  console.log("SHEET", await sheet.size(), "scrollHeight", await sheet.scrollHeight());
  await sheet.scrollTo(0, 700);
  await sleep(1500);
  await mp.screenshot({ path: "D:/.XM/xm2/.recording/mini/sheet-700.png" });
  await sheet.scrollTo(0, await sheet.scrollHeight());
  await sleep(1500);
  await mp.screenshot({ path: "D:/.XM/xm2/.recording/mini/sheet-bottom.png" });
  process.exit(0);
})().catch((error) => {
  console.error("INSPECT ERROR", error && error.stack ? error.stack : error);
  process.exit(1);
});
