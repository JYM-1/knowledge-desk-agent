const config = require("./utils/config");

App({
  globalData: {
    baseUrl: config.baseUrl,
    userId: "demo-user",
    userName: "演示用户",
    sessionId: wx.getStorageSync("kb_session_id") || "",
    health: null,
  },
});
