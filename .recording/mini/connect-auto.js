const automator = require("C:/Users/jym1/AppData/Local/Temp/kb-mini-automation/node_modules/miniprogram-automator");
(async () => {
  const mp = await automator.connect({ wsEndpoint: "ws://127.0.0.1:9420" });
  const page = await mp.currentPage();
  console.log("PAGE", page.path);
  const data = await page.data();
  console.log("KEYS", Object.keys(data).slice(0, 20));
  await mp.screenshot({ path: "D:/.XM/xm2/.recording/mini/auto-test.png" });
  console.log("SCREENSHOT OK");
  process.exit(0);
})().catch((e) => { console.error("ERR", e && e.stack ? e.stack : e); process.exit(1); });
