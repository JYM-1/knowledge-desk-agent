const api = require("../../utils/api");
const config = require("../../utils/config");

Page({
  data: {
    baseUrl: config.baseUrl,
    health: null,
    loading: true,
    error: "",
  },

  onShow() {
    this.checkHealth();
  },

  async checkHealth() {
    this.setData({ loading: true, error: "" });
    try {
      const health = await api.request("/health");
      this.setData({ health, loading: false });
      getApp().globalData.health = health;
    } catch (error) {
      this.setData({ loading: false, error: error.message });
    }
  },

  copyBaseUrl() {
    wx.setClipboardData({
      data: config.baseUrl,
      success() {
        wx.showToast({ title: "已复制", icon: "success" });
      },
    });
  },
});
