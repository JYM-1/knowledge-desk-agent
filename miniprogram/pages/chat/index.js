const api = require("../../utils/api");

const app = getApp();

const INTENT_LABEL = {
  knowledge_query: "制度问答",
  create_ticket: "创建工单",
  query_ticket: "查询工单",
  approve_ticket: "审批工单",
  chitchat: "日常交流",
  unknown: "其他",
};

const PRIORITY_LABEL = { low: "低", medium: "中", high: "高" };

const NODE_LABEL = {
  prepare: "输入",
  classify: "意图",
  retrieve: "检索",
  compose: "回答",
  validate: "校验",
  extract_ticket: "抽取",
  query_ticket: "查询",
  approve_lookup: "审批校验",
  chitchat: "闲聊",
  human_confirm: "人工确认",
  tool_call: "工具",
  finalize: "完成",
  persist: "写入",
  error: "异常",
};

Page({
  data: {
    messages: [],
    input: "",
    sending: false,
    sessionId: "",
    sessionTitle: "",
    quickPrompts: [],
    providerLabel: "连接中",
    scrollInto: "",
    showEvidence: false,
    evidence: null,
    activeCite: 0,
  },

  onLoad() {
    const stored = wx.getStorageSync("kb_session_id") || "";
    this.setData({ sessionId: stored });
    this.loadMeta();
    if (stored) this.loadHistory();
  },

  async loadMeta() {
    try {
      const [meta, health] = await Promise.all([api.request("/meta"), api.request("/health")]);
      const llm = health.llm || {};
      this.setData({
        quickPrompts: meta.quick_prompts || [],
        providerLabel: llm.mode === "remote" ? `${llm.provider} · ${llm.model}` : "离线演示 Mock",
      });
      app.globalData.health = health;
    } catch (error) {
      wx.showToast({ title: error.message, icon: "none" });
    }
  },

  async loadHistory() {
    const sessionId = this.data.sessionId;
    if (!sessionId) {
      this.setData({ messages: [], sessionTitle: "" });
      return;
    }
    try {
      const data = await api.request(`/chat/history/${sessionId}`);
      const messages = (data.messages || []).map((message) => this.normalizeMessage(message));
      const sessionTitle = data.session && data.session.title ? data.session.title : "";
      this.setData({
        messages,
        sessionTitle,
        scrollInto: messages.length ? `msg-${messages.length - 1}` : "",
      });
    } catch (error) {
      wx.showToast({ title: error.message, icon: "none" });
    }
  },

  cleanDocText(text) {
    return String(text || "")
      .replace(/\*\*/g, "")
      .replace(/^#{1,6}\s*/gm, "")
      .trim();
  },

  normalizeMessage(message) {
    const citations = (message.citations || []).map((citation) =>
      Object.assign({}, citation, {
        snippet: this.cleanDocText(citation.snippet).replace(/\s+/g, " "),
        content: this.cleanDocText(citation.content),
      }),
    );
    const trace = (message.trace || []).map((step, index) =>
      Object.assign({}, step, {
        key: `${step.at || ""}-${index}`,
        shortTitle: NODE_LABEL[step.node] || step.title || "步骤",
      }),
    );
    const flowSteps = trace.filter((step) => step.node !== "persist");
    return Object.assign({}, message, {
      cleanContent: String(message.content || "").replace(/\*\*/g, ""),
      time: message.created_at ? String(message.created_at).slice(5, 16) : "",
      citations,
      trace,
      flowSteps,
      showTrace: false,
      feedback: 0,
      intentLabel: message.intent_label || INTENT_LABEL[message.intent] || "处理结果",
      priorityLabel: PRIORITY_LABEL[(message.pending_action && message.pending_action.payload || {}).priority] || "中",
    });
  },

  onInput(event) {
    this.setData({ input: event.detail.value });
  },

  useQuick(event) {
    const prompt = this.data.quickPrompts[event.currentTarget.dataset.index];
    if (!prompt) return;
    this.setData({ input: prompt }, () => this.send());
  },

  async send() {
    const text = String(this.data.input || "").trim();
    if (!text || this.data.sending) return;
    const temp = {
      id: `tmp-${Date.now()}`,
      role: "user",
      content: text,
      cleanContent: text,
      time: "刚刚",
      citations: [],
      trace: [],
    };
    const messages = this.data.messages.concat([temp]);
    this.setData({
      messages,
      input: "",
      sending: true,
      scrollInto: `msg-${messages.length - 1}`,
    });

    try {
      const data = await api.request("/chat", {
        method: "POST",
        data: {
          message: text,
          session_id: this.data.sessionId || null,
          user_id: app.globalData.userId,
          user_name: app.globalData.userName,
        },
      });
      this.setData({ sessionId: data.session_id });
      wx.setStorageSync("kb_session_id", data.session_id);
      app.globalData.sessionId = data.session_id;
      await this.loadHistory();
      if (data.pending_action) {
        wx.showToast({ title: "已生成待确认操作", icon: "none" });
      }
    } catch (error) {
      wx.showToast({ title: error.message, icon: "none" });
      this.setData({ messages: this.data.messages.filter((item) => item.id !== temp.id) });
    } finally {
      this.setData({ sending: false });
    }
  },

  newSession() {
    wx.removeStorageSync("kb_session_id");
    app.globalData.sessionId = "";
    this.setData({
      sessionId: "",
      sessionTitle: "",
      messages: [],
      scrollInto: "",
      showEvidence: false,
    });
  },

  toggleTrace(event) {
    const index = event.currentTarget.dataset.index;
    this.setData({ [`messages[${index}].showTrace`]: !this.data.messages[index].showTrace });
  },

  openEvidence(event) {
    const index = event.currentTarget.dataset.msgIndex;
    const cite = event.currentTarget.dataset.citeIndex;
    const message = this.data.messages[index];
    if (!message) return;
    this.setData({
      showEvidence: true,
      evidence: message,
      activeCite: cite == null ? 0 : Number(cite),
    });
  },

  closeEvidence() {
    this.setData({ showEvidence: false });
  },

  noop() {},

  async feedback(event) {
    const index = event.currentTarget.dataset.index;
    const rating = Number(event.currentTarget.dataset.rating);
    const message = this.data.messages[index];
    if (!message || !message.id) return;
    try {
      await api.request("/feedback", {
        method: "POST",
        data: { message_id: message.id, rating, comment: "" },
      });
      this.setData({ [`messages[${index}].feedback`]: rating });
      wx.showToast({ title: "已记录反馈", icon: "success" });
    } catch (error) {
      wx.showToast({ title: error.message, icon: "none" });
    }
  },

  async confirmAction(event) {
    const actionId = event.currentTarget.dataset.id;
    const decision = event.currentTarget.dataset.decision;
    wx.showLoading({ title: "处理中", mask: true });
    try {
      await api.request("/chat/confirm", {
        method: "POST",
        data: {
          session_id: this.data.sessionId,
          action_id: actionId,
          decision,
          actor: app.globalData.userId,
          user_name: app.globalData.userName,
        },
      });
      await this.loadHistory();
      wx.showToast({ title: decision === "confirm" ? "已执行" : "已取消", icon: "success" });
    } catch (error) {
      wx.showToast({ title: error.message, icon: "none" });
    } finally {
      wx.hideLoading();
    }
  },
});
