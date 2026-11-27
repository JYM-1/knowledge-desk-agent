const automator = require("C:/Users/jym1/AppData/Local/Temp/kb-mini-automation/node_modules/miniprogram-automator");

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

(async () => {
  const mp = await automator.connect({ wsEndpoint: "ws://127.0.0.1:9420" });
  await mp.reLaunch("/pages/chat/index");
  await sleep(3000);
  const page = await mp.currentPage();
  const newSession = await page.$(".link");
  if (newSession) {
    await newSession.tap();
    await sleep(1800);
  }
  console.log("PREP READY", page.path);
  process.exit(0);
})().catch((error) => {
  console.error("PREP ERROR", error && error.stack ? error.stack : error);
  process.exit(1);
});
