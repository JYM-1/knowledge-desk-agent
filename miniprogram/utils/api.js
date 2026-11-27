const config = require("./config");

function request(path, options = {}) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: `${config.baseUrl}${path}`,
      method: options.method || "GET",
      data: options.data,
      header: Object.assign({ "content-type": "application/json" }, options.header || {}),
      timeout: 30000,
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data);
          return;
        }
        const detail = res.data && res.data.detail;
        reject(new Error(typeof detail === "string" ? detail : `请求失败（${res.statusCode}）`));
      },
      fail() {
        reject(new Error("无法连接服务，请检查 utils/config.js 与后端是否已启动"));
      },
    });
  });
}

module.exports = { request };
