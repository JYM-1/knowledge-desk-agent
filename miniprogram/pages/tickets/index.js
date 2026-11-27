const api = require("../../utils/api");

const app = getApp();

const STATUS_LABEL = {
  pending_approval: "待审批",
  approved: "已通过",
  rejected: "已驳回",
  processing: "处理中",
  resolved: "已解决",
  closed: "已关闭",
};

const PRIORITY_LABEL = { low: "低", medium: "中", high: "高" };

const EVENT_LABEL = {
  created: "创建工单",
  approved: "审批通过",
  rejected: "审批驳回",
  processing: "开始处理",
  resolved: "问题解决",
  closed: "关闭工单",
  failed: "执行失败",
};

function toneOf(status) {
  if (status === "pending_approval") return "pending";
  if (status === "approved" || status === "processing") return "active";
  if (status === "rejected") return "rejected";
  return "done";
}

Page({
  data: {
    tickets: [],
    filtered: [],
    stats: {},
    filter: "all",
    categories: ["信息技术", "财务", "人力资源", "行政", "采购", "其他"],
    priorities: [
      { value: "medium", label: "中" },
      { value: "high", label: "高" },
      { value: "low", label: "低" },
    ],
    showDetail: false,
    detail: null,
    comment: "",
    showForm: false,
    form: { title: "", description: "", category: "信息技术", priority: "medium" },
    categoryIndex: 0,
    priorityIndex: 0,
    priorityLabel: "中",
    submitting: false,
  },

  onLoad() {
    this.loadMeta();
  },

  onShow() {
    this.loadTickets();
  },

  async onPullDownRefresh() {
    await this.loadTickets();
    wx.stopPullDownRefresh();
  },

  async loadMeta() {
    try {
      const meta = await api.request("/meta");
      if (meta.categories && meta.categories.length) {
        this.setData({ categories: meta.categories });
      }
    } catch (error) {
      // 使用内置分类兜底
    }
  },

  async loadTickets() {
    try {
      const query = this.data.filter === "mine" ? "?requester=demo-user" : "";
      const data = await api.request(`/tickets${query}`);
      const tickets = data.tickets || [];
      this.setData({
        tickets,
        stats: data.stats || {},
        filtered: this.applyFilter(tickets, this.data.filter),
      });
    } catch (error) {
      wx.showToast({ title: error.message, icon: "none" });
    }
  },

  applyFilter(tickets, filter) {
    if (filter === "pending") {
      return tickets.filter((ticket) => ticket.status === "pending_approval");
    }
    return tickets;
  },

  setFilter(event) {
    const filter = event.currentTarget.dataset.filter;
    this.setData({ filter, filtered: this.applyFilter(this.data.tickets, filter) });
  },

  decorate(ticket) {
    return Object.assign({}, ticket, {
      tone: toneOf(ticket.status),
      statusLabel: ticket.status_label || STATUS_LABEL[ticket.status] || ticket.status,
      priorityLabel: ticket.priority_label || PRIORITY_LABEL[ticket.priority] || "中",
      time: ticket.created_at ? String(ticket.created_at).slice(5, 16) : "",
      updatedTime: ticket.updated_at ? String(ticket.updated_at).slice(5, 16) : "—",
    });
  },

  async openDetail(event) {
    const code = event.currentTarget.dataset.code;
    try {
      const ticket = await api.request(`/tickets/${code}`);
      const events = (ticket.events || []).map((item, index) =>
        Object.assign({}, item, {
          key: `${item.created_at || ""}-${index}`,
          time: item.created_at ? String(item.created_at).slice(5, 16) : "",
          label: EVENT_LABEL[item.event] || item.event || "状态更新",
        }),
      );
      this.setData({
        showDetail: true,
        detail: this.decorate(Object.assign({}, ticket, { events })),
        comment: "",
      });
    } catch (error) {
      wx.showToast({ title: error.message, icon: "none" });
    }
  },

  closeDetail() {
    this.setData({ showDetail: false, detail: null, comment: "" });
  },

  onComment(event) {
    this.setData({ comment: event.detail.value });
  },

  noop() {},

  async ticketAction(event) {
    const action = event.currentTarget.dataset.action;
    const code = this.data.detail && this.data.detail.code;
    if (!code) return;
    let path;
    let payload;
    if (action === "approve" || action === "reject") {
      path = `/tickets/${code}/approve`;
      payload = {
        decision: action,
        comment: this.data.comment,
        approver: "demo-approver",
      };
    } else {
      path = `/tickets/${code}/status`;
      payload = {
        status: action,
        actor: "demo-approver",
        comment: this.data.comment,
      };
    }
    wx.showLoading({ title: "提交中", mask: true });
    try {
      await api.request(path, {
        method: "POST",
        data: payload,
        header: { "X-User-Role": "approver" },
      });
      this.closeDetail();
      await this.loadTickets();
      wx.showToast({ title: "工单已更新", icon: "success" });
    } catch (error) {
      wx.showToast({ title: error.message, icon: "none" });
    } finally {
      wx.hideLoading();
    }
  },

  openForm() {
    this.setData({
      showForm: true,
      form: { title: "", description: "", category: this.data.categories[0] || "其他", priority: "medium" },
      categoryIndex: 0,
      priorityIndex: 0,
      priorityLabel: "中",
    });
  },

  closeForm() {
    this.setData({ showForm: false });
  },

  onFormInput(event) {
    const field = event.currentTarget.dataset.field;
    this.setData({ [`form.${field}`]: event.detail.value });
  },

  onCategoryChange(event) {
    const index = Number(event.detail.value);
    this.setData({ categoryIndex: index, "form.category": this.data.categories[index] });
  },

  onPriorityChange(event) {
    const index = Number(event.detail.value);
    const item = this.data.priorities[index];
    this.setData({ priorityIndex: index, "form.priority": item.value, priorityLabel: item.label });
  },

  async submitTicket() {
    const form = this.data.form;
    if (!form.title.trim() || form.description.trim().length < 5) {
      wx.showToast({ title: "请填写标题与至少 5 个字符的描述", icon: "none" });
      return;
    }
    if (this.data.submitting) return;
    this.setData({ submitting: true });
    try {
      const ticket = await api.request("/tickets", {
        method: "POST",
        data: {
          title: form.title.trim(),
          description: form.description.trim(),
          category: form.category,
          priority: form.priority,
          requester: app.globalData.userId,
        },
      });
      this.closeForm();
      await this.loadTickets();
      wx.showToast({ title: `${ticket.code} 已创建`, icon: "none" });
    } catch (error) {
      wx.showToast({ title: error.message, icon: "none" });
    } finally {
      this.setData({ submitting: false });
    }
  },
});
