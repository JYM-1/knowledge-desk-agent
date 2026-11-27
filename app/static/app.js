(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const API = "/api";
  const USER_ID = "demo-user";
  const USER_NAME = "演示用户";
  const ACTOR = "demo-approver";

  const VIEW_META = {
    chat: { kicker: "企业服务台", title: "智能问答", subtitle: "问制度，查依据，办工单。" },
    knowledge: { kicker: "知识底稿", title: "知识档案", subtitle: "维护制度文档、重建索引，并测试检索质量。" },
    tickets: { kicker: "服务调度", title: "工单调度", subtitle: "人工确认每一条写操作，按状态推进处理。" },
    dashboard: { kicker: "服务度量", title: "服务看板", subtitle: "观察回答质量、意图分布与工单流转。" },
  };

  const INTENT_LABEL = {
    knowledge_query: "制度问答",
    create_ticket: "创建工单",
    query_ticket: "查询工单",
    approve_ticket: "审批工单",
    chitchat: "日常交流",
    unknown: "其他",
  };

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

  const TOOL_LABEL = {
    create_ticket: "创建工单",
    approve_ticket: "审批工单",
    query_ticket: "查询工单",
    search_knowledge: "知识检索",
    update_ticket_status: "更新工单状态",
  };

  const LANES = [
    { title: "待审批", tone: "pending", statuses: ["pending_approval"] },
    { title: "处理中", tone: "active", statuses: ["approved", "processing"] },
    { title: "已解决", tone: "done", statuses: ["resolved", "closed"] },
    { title: "已驳回", tone: "rejected", statuses: ["rejected"] },
  ];

  const state = {
    view: "chat",
    sessionId: localStorage.getItem("kb_session_id") || null,
    sessionTitle: "",
    messages: [],
    activeMessageId: null,
    activeCiteIndex: null,
    pendingUser: null,
    typing: false,
    sending: false,
    health: null,
    meta: null,
    docs: [],
    docStats: null,
    tickets: [],
    dashboard: null,
    feedback: {},
    ticketSearch: "",
    onlyMine: false,
    confirmCallback: null,
  };

  /* ---------- 基础工具 ---------- */

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function escapeAttr(value) {
    return escapeHtml(value);
  }

  function truncate(text, limit = 80) {
    const value = String(text == null ? "" : text).replace(/\s+/g, " ").trim();
    return value.length <= limit ? value : `${value.slice(0, limit - 1)}…`;
  }

  function cleanDocText(text) {
    return String(text == null ? "" : text)
      .replace(/\*\*/g, "")
      .replace(/^#{1,6}\s*/gm, "")
      .trim();
  }

  function cleanSnippet(text) {
    return cleanDocText(text).replace(/\s+/g, " ").trim();
  }

  function fieldValue(form, name) {
    const element = form.elements.namedItem(name);
    return element ? element.value : "";
  }

  function parseDate(value) {
    if (!value) return null;
    const date = new Date(String(value).replace(" ", "T"));
    return Number.isNaN(date.getTime()) ? null : date;
  }

  function pad(value) {
    return String(value).padStart(2, "0");
  }

  function formatTime(value) {
    const date = parseDate(value);
    if (!date) return "";
    return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  function formatDate(value) {
    const date = parseDate(value);
    if (!date) return "—";
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  }

  function formatDuration(ms) {
    const value = Number(ms) || 0;
    return value < 1000 ? `${value} ms` : `${(value / 1000).toFixed(1)} s`;
  }

  function debounce(fn, wait = 240) {
    let timer = null;
    return (...args) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => fn(...args), wait);
    };
  }

  async function api(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (options.body && !(options.body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
    }
    const response = await fetch(`${API}${path}`, { ...options, headers });
    if (!response.ok) {
      let detail = "";
      try {
        const data = await response.json();
        detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data);
      } catch (error) {
        detail = "";
      }
      throw new Error(detail || `请求失败（${response.status}）`);
    }
    return response.json();
  }

  async function apiForm(path, formData) {
    const response = await fetch(`${API}${path}`, { method: "POST", body: formData });
    if (!response.ok) {
      let detail = "";
      try {
        detail = (await response.json()).detail || "";
      } catch (error) {
        detail = "";
      }
      throw new Error(detail || `上传失败（${response.status}）`);
    }
    return response.json();
  }

  function toast(message, type = "info") {
    const el = document.createElement("div");
    el.className = `toast${type === "error" ? " is-error" : type === "success" ? " is-success" : ""}`;
    el.textContent = message;
    $("#toast-stack").appendChild(el);
    window.setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translateY(4px)";
      window.setTimeout(() => el.remove(), 220);
    }, 3200);
  }

  function renderRich(text) {
    const escaped = escapeHtml(text);
    return escaped
      .split(/\n/)
      .map((line) => {
        if (!line.trim()) return '<div class="rich-gap"></div>';
        const html = line
          .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
          .replace(/\[(\d{1,2})\]/g, '<button type="button" class="cite-ref" data-cite="$1">[$1]</button>');
        return `<p>${html}</p>`;
      })
      .join("");
  }

  function emptyNote(text) {
    return `<p class="empty-note">${escapeHtml(text)}</p>`;
  }

  /* ---------- 视图与页头 ---------- */

  function setView(view) {
    if (!VIEW_META[view]) return;
    state.view = view;
    $$(".nav-item").forEach((item) => item.classList.toggle("is-active", item.dataset.view === view));
    $$(".view").forEach((section) => {
      section.hidden = section.id !== `view-${view}`;
    });
    $("#main").classList.toggle("is-scroll", view !== "chat");
    const meta = VIEW_META[view];
    $("#view-kicker").textContent = meta.kicker;
    $("#view-title").textContent = meta.title;
    $("#view-subtitle").textContent = meta.subtitle;
    renderTopbarActions();
    if (view === "knowledge") loadDocs();
    if (view === "tickets") loadTickets();
    if (view === "dashboard") loadDashboard();
    if (view === "chat") {
      window.setTimeout(() => scrollChat(), 20);
    }
  }

  function renderTopbarActions() {
    const templates = {
      chat: '<button class="btn btn-ghost" data-action="new-session">新会话</button>',
      knowledge:
        '<button class="btn btn-ghost" data-action="refresh-docs"><svg class="icon"><use href="#i-refresh"></use></svg>刷新档案</button>',
      tickets: '<button class="btn btn-ghost" data-action="refresh-tickets"><svg class="icon"><use href="#i-refresh"></use></svg>刷新工单</button>',
      dashboard: '<button class="btn btn-ghost" data-action="refresh-dashboard">刷新数据</button>',
    };
    $("#topbar-actions").innerHTML = (templates[state.view] || "") + themeButtonHTML();
  }

  function themeButtonHTML() {
    const light = document.documentElement.dataset.theme === "light";
    const label = light ? "切换到深色模式" : "切换到浅色模式";
    return `<button class="icon-btn theme-toggle" type="button" data-action="toggle-theme" aria-label="${label}" title="${label}"><svg class="icon"><use href="#${light ? "i-moon" : "i-sun"}"></use></svg></button>`;
  }

  function applyTheme(theme) {
    const next = theme === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("kb_theme", next);
    const button = $(".theme-toggle");
    if (button) {
      const label = next === "light" ? "切换到深色模式" : "切换到浅色模式";
      button.innerHTML = `<svg class="icon"><use href="#${next === "light" ? "i-moon" : "i-sun"}"></use></svg>`;
      button.setAttribute("aria-label", label);
      button.title = label;
    }
  }

  function toggleTheme() {
    applyTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light");
  }

  function renderProvider(health) {
    const llm = health.llm || {};
    const knowledge = health.knowledge || {};
    const live = llm.mode === "remote";
    $("#provider-badge").classList.toggle("is-live", live);
    $("#provider-label").textContent = live
      ? `${llm.provider || "remote"} · ${llm.model || ""}`
      : "离线演示 · Mock";
    $("#rail-meta").innerHTML =
      `${knowledge.documents || 0} 篇文档 · ${knowledge.chunks || 0} 个分块<br>` +
      `${escapeHtml(knowledge.vector_backend || "local")} · ${escapeHtml(knowledge.embedder || "local")}`;
  }

  /* ---------- 对话 ---------- */

  function updateSessionChip() {
    const chip = $("#session-chip");
    if (!state.sessionId) {
      chip.textContent = "新会话 · 未开始";
      return;
    }
    const turns = state.messages.filter((message) => message.role === "user").length;
    chip.textContent = `${state.sessionTitle || "会话"}${turns ? ` · ${turns} 轮` : ""}`;
    chip.title = state.sessionTitle || "";
  }

  function renderMessages() {
    const container = $("#messages");
    const intro = $("#chat-intro");
    const hasContent = state.messages.length > 0 || state.pendingUser;
    intro.hidden = hasContent;

    const parts = state.messages.map(renderMessage);
    if (state.pendingUser) {
      parts.push(`
        <div class="message user">
          <div class="user-bubble">${escapeHtml(state.pendingUser.content)}</div>
          <div class="msg-time">刚刚</div>
        </div>
      `);
    }
    if (state.typing) {
      parts.push(`
        <div class="typing-row">
          <span class="agent-mark">A</span>
          <span class="typing-dots"><span></span><span></span><span></span></span>
          <span>正在检索知识库并校验依据</span>
          <span class="typing-caret" aria-hidden="true"></span>
        </div>
      `);
    }
    container.innerHTML = parts.join("");
  }

  function renderMessage(message) {
    if (message.role === "user") {
      return `
        <div class="message user">
          <div class="user-bubble">${escapeHtml(message.content)}</div>
          <div class="msg-time">${formatTime(message.created_at)}</div>
        </div>
      `;
    }
    return renderAssistant(message);
  }

  function renderAssistant(message) {
    const citations = message.citations || [];
    const trace = message.trace || [];
    const plan = message.plan || [];
    const pending = message.pending_action;
    const active = state.activeMessageId === message.id;
    const rating = state.feedback[message.id];
    const intent = message.intent_label || INTENT_LABEL[message.intent] || "处理结果";
    return `
      <article class="message assistant${active ? " is-active" : ""}" data-message-id="${escapeAttr(message.id)}">
        <div class="assistant-body">
          <div class="assistant-head">
            <div class="agent-id">
              <span class="agent-mark">A</span>
              <div>
                <strong>服务 Agent</strong>
                <span class="intent-label">${escapeHtml(intent)}</span>
              </div>
            </div>
            <span class="msg-time">${formatTime(message.created_at)}</span>
          </div>
          <div class="rich-text">${renderRich(message.content)}</div>
          ${pending ? renderPending(pending, message.session_id || state.sessionId) : ""}
          ${citations.length ? renderSourceList(citations, message.id) : ""}
          <div class="msg-meta">
            <div class="plan-path">${renderPlan(plan)}</div>
            <div class="msg-actions">
              <button class="mini-btn${rating === 1 ? " is-on" : ""}" data-feedback="1" data-message="${escapeAttr(message.id)}">有帮助</button>
              <button class="mini-btn${rating === -1 ? " is-on" : ""}" data-feedback="-1" data-message="${escapeAttr(message.id)}">需改进</button>
              ${citations.length || trace.length ? `<button class="mini-btn" data-evidence="${escapeAttr(message.id)}"><svg class="icon"><use href="#i-evidence"></use></svg>证据</button>` : ""}
              <button class="mini-btn" data-copy="${escapeAttr(message.id)}"><svg class="icon"><use href="#i-copy"></use></svg>复制</button>
            </div>
          </div>
          ${trace.length ? renderTrace(trace) : ""}
        </div>
      </article>
    `;
  }

  function renderPlan(plan) {
    const steps = plan && plan.length ? plan : [];
    if (!steps.length) return "";
    return steps
      .map((step, index) => `${index ? '<span class="plan-sep">›</span>' : ""}<span>${escapeHtml(step)}</span>`)
      .join("");
  }

  function renderSourceList(citations, messageId) {
    return `
      <div class="source-list">
        ${citations
          .map(
            (citation) => `
          <button type="button" class="source-card" data-evidence="${escapeAttr(messageId)}" data-cite-index="${citation.index}">
            <span class="source-top">
              <span class="source-num">[${citation.index}]</span>
              <strong>${escapeHtml(citation.doc_title)}</strong>
            </span>
            <span class="source-section">${escapeHtml(citation.section)} · ${escapeHtml(citation.category || "制度")}</span>
            <span class="source-snippet">${escapeHtml(cleanSnippet(citation.snippet))}</span>
          </button>
        `,
          )
          .join("")}
      </div>
    `;
  }

  function renderPending(pending, sessionId) {
    const done = pending.status && pending.status !== "pending";
    const payload = pending.payload || {};
    const isCreate = pending.type === "create_ticket";
    const fields = isCreate
      ? [
          ["标题", payload.title],
          ["类别", payload.category],
          ["优先级", PRIORITY_LABEL[payload.priority] || payload.priority || "中"],
          ["提交人", payload.requester],
          ["描述", payload.description, true],
        ]
      : [
          ["工单号", payload.code],
          ["审批结果", payload.decision === "reject" ? "驳回" : "通过"],
          ["审批人", payload.approver],
          ["备注", payload.comment || "—", true],
        ];
    const stamp = done
      ? pending.status === "cancelled"
        ? "已取消"
        : pending.status === "executed"
          ? "已执行"
          : "未完成"
      : "待人工确认";
    const title = isCreate ? "创建工单" : "提交审批";
    return `
      <div class="pending-card${done ? " is-done" : ""}">
        <span class="pending-stamp">${stamp}</span>
        <h4>${escapeHtml(title)}：${escapeHtml(pending.summary || "")}</h4>
        <dl class="pending-fields">
          ${fields
            .filter(([, value]) => value != null && value !== "")
            .map(
              ([label, value, wide]) =>
                `<div class="${wide ? "span-2" : ""}"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`,
            )
            .join("")}
        </dl>
        ${
          done
            ? ""
            : `<div class="pending-actions">
                <button class="btn btn-signal" data-confirm="confirm" data-action-id="${escapeAttr(pending.id)}" data-session="${escapeAttr(sessionId || state.sessionId || "")}">确认执行</button>
                <button class="btn btn-ghost" data-confirm="cancel" data-action-id="${escapeAttr(pending.id)}" data-session="${escapeAttr(sessionId || state.sessionId || "")}">取消</button>
              </div>`
        }
      </div>
    `;
  }

  function renderTrace(trace) {
    return `
      <details class="trace">
        <summary>处理轨迹 · ${trace.length} 步</summary>
        <ol class="trace-list">${trace.map(traceStep).join("")}</ol>
      </details>
    `;
  }

  function traceStep(step) {
    return `
      <li class="trace-step status-${escapeAttr(step.status || "ok")}">
        <span class="trace-dot"></span>
        <div class="trace-title">
          <span>${escapeHtml(localizeTraceTitle(step.title || step.node || "步骤"))}</span>
          <em>${formatDuration(step.duration_ms)}</em>
        </div>
        <p>${escapeHtml(step.detail || "")}</p>
      </li>
    `;
  }

  function localizeTraceTitle(title) {
    const match = /^执行工具\s+(\S+)$/.exec(title || "");
    if (match) return `执行工具 · ${TOOL_LABEL[match[1]] || match[1]}`;
    return title;
  }

  function nodeShortName(node, title) {
    const labels = {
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
      tool_call: "工具调用",
      finalize: "完成",
      persist: "写入",
      error: "异常",
    };
    return labels[node] || title || "步骤";
  }

  function renderFlow(trace) {
    const steps = (trace || []).filter((step) => step.node !== "persist");
    if (!steps.length) return "";
    return `
      <div class="flow-strip">
        ${steps
          .map(
            (step) => `
          <div class="flow-node status-${escapeAttr(step.status || "ok")}" title="${escapeAttr(step.detail || step.title || "")}">
            <i class="flow-dot"></i>
            <strong>${escapeHtml(nodeShortName(step.node, step.title))}</strong>
            <span>${formatDuration(step.duration_ms)}</span>
          </div>
        `,
          )
          .join("")}
      </div>
    `;
  }

  function scrollChat() {
    const scroller = $("#chat-scroll");
    if (!scroller) return;
    scroller.scrollTop = scroller.scrollHeight;
  }

  async function loadHistory(options = {}) {
    if (!state.sessionId) {
      state.messages = [];
      state.sessionTitle = "";
      updateSessionChip();
      renderMessages();
      renderEvidenceEmpty();
      return;
    }
    try {
      const data = await api(`/chat/history/${encodeURIComponent(state.sessionId)}`);
      state.messages = data.messages || [];
      state.sessionTitle = (data.session && data.session.title) || "";
      updateSessionChip();
      renderMessages();
      const activeExists = state.messages.some((message) => message.id === state.activeMessageId);
      if (!activeExists) {
        const last = [...state.messages]
          .reverse()
          .find((message) => message.role === "assistant" && ((message.citations || []).length || (message.trace || []).length));
        if (last && !options.keepEvidence) {
          setEvidence(last.id, null, false);
        } else {
          renderEvidenceEmpty();
        }
      }
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function sendMessage(text) {
    const value = String(text || "").trim();
    if (!value || state.sending) return;
    state.sending = true;
    state.pendingUser = { role: "user", content: value, created_at: new Date().toISOString() };
    state.typing = true;
    setSending(true);
    renderMessages();
    scrollChat();
    $("#chat-input").value = "";
    autoResize();

    try {
      const data = await api("/chat", {
        method: "POST",
        body: JSON.stringify({
          message: value,
          session_id: state.sessionId,
          user_id: USER_ID,
          user_name: USER_NAME,
        }),
      });
      state.sessionId = data.session_id;
      localStorage.setItem("kb_session_id", state.sessionId);
      state.pendingUser = null;
      await loadHistory();
      setEvidence(data.message_id, null, false);
      if (data.pending_action) toast("已生成待确认操作，请核对后确认执行");
      loadTickets().catch(() => {});
    } catch (error) {
      state.pendingUser = null;
      toast(error.message || "发送失败，请稍后重试", "error");
    } finally {
      state.sending = false;
      state.typing = false;
      setSending(false);
      renderMessages();
      scrollChat();
      $("#chat-input").focus();
    }
  }

  function setSending(sending) {
    const button = $("#send-btn");
    button.disabled = sending;
    button.innerHTML = sending ? "思考中…" : '发送 <svg class="icon"><use href="#i-send"></use></svg>';
  }

  function autoResize() {
    const input = $("#chat-input");
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 150)}px`;
  }

  async function handleConfirm(button) {
    const decision = button.dataset.confirm;
    const actionId = button.dataset.actionId;
    const sessionId = button.dataset.session || state.sessionId;
    if (!actionId || !sessionId) return;
    const buttons = button.parentElement.querySelectorAll("button");
    buttons.forEach((item) => (item.disabled = true));
    button.textContent = decision === "confirm" ? "执行中…" : "取消中…";
    try {
      await api("/chat/confirm", {
        method: "POST",
        body: JSON.stringify({
          session_id: sessionId,
          action_id: actionId,
          decision,
          actor: ACTOR,
          user_name: "演示审批人",
        }),
      });
      await loadHistory({ keepEvidence: true });
      const last = [...state.messages].reverse().find((message) => message.role === "assistant");
      if (last) setEvidence(last.id, null, false);
      toast(decision === "confirm" ? "操作已执行" : "操作已取消", decision === "confirm" ? "success" : "info");
      loadTickets().catch(() => {});
      loadDashboard().catch(() => {});
    } catch (error) {
      toast(error.message, "error");
      renderMessages();
    }
  }

  function renderEvidenceEmpty() {
    $("#evidence-body").innerHTML = `
      <div class="evidence-empty">
        <div class="empty-mark"></div>
        <strong>引用会在这里展开</strong>
        <p>点击回答中的 [n] 或来源卡片，可查看原文片段、相关度与工作流轨迹。</p>
      </div>
    `;
  }

  function setEvidence(messageId, citeIndex = null, openDrawer = false) {
    const message = state.messages.find((item) => item.id === messageId);
    if (!message) return;
    state.activeMessageId = messageId;
    state.activeCiteIndex = citeIndex;
    const citations = message.citations || [];
    const trace = message.trace || [];
    const body = $("#evidence-body");

    if (!citations.length && !trace.length) {
      renderEvidenceEmpty();
    } else {
      body.innerHTML = `
        <div class="evidence-label">引用依据 <span>${citations.length}</span></div>
        ${
          citations.length
            ? citations.map((citation) => renderEvidenceCitation(citation, citation.index === citeIndex)).join("")
            : emptyNote("这条回答没有引用知识库原文。")
        }
        <div class="evidence-label">工作流 <span>${trace.length} 步</span></div>
        ${trace.length ? renderFlow(trace) : emptyNote("还没有可展示的工作流轨迹。")}
        <div class="evidence-label">处理轨迹 <span>${trace.length}</span></div>
        ${
          trace.length
            ? `<ol class="evidence-trace">${trace.map(traceStep).join("")}</ol>`
            : emptyNote("没有记录到处理轨迹。")
        }
        <div class="evidence-footnote">引用来自检索片段，相关度为向量相似度与关键词重排后的综合分数。写操作会在人工确认后才执行。</div>
      `;
    }

    $$(".message.assistant").forEach((element) => {
      element.classList.toggle("is-active", element.dataset.messageId === messageId);
    });

    if (openDrawer) openEvidenceDrawer();
    if (citeIndex) {
      window.requestAnimationFrame(() => {
        const target = body.querySelector(`[data-cite-index="${citeIndex}"]`);
        if (target) target.scrollIntoView({ block: "nearest", behavior: "smooth" });
      });
    }
  }

  function renderEvidenceCitation(citation, active) {
    const score = Math.min(100, Math.round(Number(citation.score || 0) * 180));
    return `
      <article class="evidence-citation${active ? " is-active" : ""}" data-cite-index="${citation.index}">
        <div class="cite-head">
          <span class="cite-num">[${citation.index}]</span>
          <div>
            <h3>${escapeHtml(citation.doc_title)}</h3>
            <div class="cite-section">${escapeHtml(citation.section)} · ${escapeHtml(citation.category || "制度")}</div>
          </div>
        </div>
        <p class="evidence-snippet">${escapeHtml(cleanSnippet(citation.snippet))}</p>
        <details>
          <summary>展开原文</summary>
          <p>${escapeHtml(cleanDocText(citation.content))}</p>
        </details>
        <div class="score-line">
          <span class="score-track"><span style="width:${score}%"></span></span>
          <span>相关度 ${Number(citation.score || 0).toFixed(2)}</span>
        </div>
      </article>
    `;
  }

  function openEvidenceDrawer() {
    if (!window.matchMedia("(max-width: 1120px)").matches) return;
    $("#evidence").classList.add("is-open");
    $("#drawer-backdrop").hidden = false;
  }

  function closeEvidenceDrawer() {
    $("#evidence").classList.remove("is-open");
    $("#drawer-backdrop").hidden = true;
  }

  async function sendFeedback(messageId, rating) {
    if (!messageId) return;
    state.feedback[messageId] = rating;
    $$(`[data-feedback][data-message="${CSS.escape(messageId)}"]`).forEach((button) => {
      button.classList.toggle("is-on", Number(button.dataset.feedback) === rating);
    });
    try {
      await api("/feedback", {
        method: "POST",
        body: JSON.stringify({ message_id: messageId, rating, comment: "" }),
      });
      toast("已记录你的反馈", "success");
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function copyAnswer(messageId) {
    const message = state.messages.find((item) => item.id === messageId);
    if (!message) return;
    try {
      await navigator.clipboard.writeText(message.content || "");
      toast("已复制回答", "success");
    } catch (error) {
      toast("复制失败，请手动选择文本", "error");
    }
  }

  /* ---------- 知识库 ---------- */

  async function loadDocs() {
    try {
      const data = await api("/knowledge/documents");
      state.docs = data.documents || [];
      state.docStats = data.stats || {};
      renderDocs();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  function renderDocs() {
    const stats = state.docStats || {};
    $("#doc-stats").innerHTML = [
      ["文档", stats.documents || state.docs.length, "篇"],
      ["分块", stats.chunks || 0, "块"],
      ["向量后端", stats.vector_backend || "local", ""],
      ["向量化", stats.embedder || "local", ""],
    ]
      .map(
        ([label, value, unit]) => `
        <div class="doc-stat">
          <span>${escapeHtml(label)}</span>
          <strong>${escapeHtml(value)}${unit ? `<small style="font-size:10px;font-family:var(--font-body);color:var(--muted);margin-left:2px">${escapeHtml(unit)}</small>` : ""}</strong>
        </div>
      `,
      )
      .join("");

    const tbody = $("#doc-tbody");
    if (!state.docs.length) {
      tbody.innerHTML = `<tr><td colspan="6">${emptyNote("还没有文档。上传一份制度文件，或在右侧粘贴文本。")}</td></tr>`;
      return;
    }
    tbody.innerHTML = state.docs
      .map(
        (doc) => `
      <tr>
        <td>
          <span class="doc-title">${escapeHtml(doc.title)}</span>
          <span class="doc-source">${escapeHtml(doc.source || "manual")}</span>
        </td>
        <td><span class="category-tag">${escapeHtml(doc.category || "未分类")}</span></td>
        <td><span class="mono-cell">${doc.chunk_count || 0}</span></td>
        <td><span class="mono-cell">${escapeHtml(doc.version || "v1.0")}</span></td>
        <td><span class="mono-cell">${formatDate(doc.updated_at)}</span></td>
        <td class="align-right">
          <button class="icon-btn delete-doc" type="button" data-delete-doc="${escapeAttr(doc.id)}" data-doc-title="${escapeAttr(doc.title)}" aria-label="删除 ${escapeAttr(doc.title)}">
            <svg class="icon"><use href="#i-close"></use></svg>
          </button>
        </td>
      </tr>
    `,
      )
      .join("");
  }

  async function uploadFile(file) {
    if (!file) return;
    const formData = new FormData();
    formData.append("file", file);
    toast(`正在解析并索引《${file.name}》…`);
    try {
      const data = await apiForm("/knowledge/upload", formData);
      toast(`已入库《${data.document.title}》，生成 ${data.document.chunks} 个分块`, "success");
      await loadDocs();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function reindexDocs() {
    try {
      const data = await api("/knowledge/reindex", { method: "POST" });
      toast(`索引重建完成，处理 ${(data.ingested || []).length} 篇文档`, "success");
      await loadDocs();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function deleteDoc(docId, title) {
    openConfirm({
      title: "移除文档",
      message: `确认从知识库移除《${title}》？其分块与向量会一并删除，操作不可恢复。`,
      confirmLabel: "移除文档",
      onConfirm: async () => {
        await api(`/knowledge/documents/${encodeURIComponent(docId)}`, { method: "DELETE" });
        toast("文档已移除", "success");
        await loadDocs();
      },
    });
  }

  async function searchKnowledge(event) {
    event.preventDefault();
    const query = $("#kb-search-input").value.trim();
    if (query.length < 2) {
      toast("请输入至少 2 个字符");
      return;
    }
    try {
      const data = await api(`/knowledge/search?q=${encodeURIComponent(query)}&top_k=5`);
      const citations = data.citations || [];
      $("#kb-search-title").textContent = `检索「${query}」`;
      $("#kb-search-panel").hidden = false;
      $("#kb-search-results").innerHTML = citations.length
        ? citations
            .map(
              (citation) => `
          <article class="result-card">
            <h3>[${citation.index}] ${escapeHtml(citation.doc_title)}</h3>
            <div class="result-meta">${escapeHtml(citation.section)} · 相关度 ${Number(citation.score || 0).toFixed(2)}</div>
            <p>${escapeHtml(cleanSnippet(citation.snippet))}</p>
            <div class="score-line">
              <span class="score-track"><span style="width:${Math.min(100, Math.round(Number(citation.score || 0) * 180))}%"></span></span>
            </div>
          </article>
        `,
            )
            .join("")
        : emptyNote("没有检索到相关制度。可以换个说法，或检查文档是否已入库。");
      $("#kb-search-panel").scrollIntoView({ block: "nearest", behavior: "smooth" });
    } catch (error) {
      toast(error.message, "error");
    }
  }

  async function submitTextDoc(event) {
    event.preventDefault();
    const form = event.target;
    const payload = {
      title: fieldValue(form, "title").trim(),
      category: fieldValue(form, "category").trim() || "未分类",
      content: fieldValue(form, "content").trim(),
    };
    if (!payload.title || payload.content.length < 20) {
      toast("请填写标题，并保证正文不少于 20 个字符");
      return;
    }
    const button = form.querySelector('button[type="submit"]');
    button.disabled = true;
    try {
      const data = await api("/knowledge/text", { method: "POST", body: JSON.stringify(payload) });
      toast(`已入库《${data.document.title}》，生成 ${data.document.chunks} 个分块`, "success");
      form.reset();
      $("#text-form").hidden = true;
      await loadDocs();
    } catch (error) {
      toast(error.message, "error");
    } finally {
      button.disabled = false;
    }
  }

  /* ---------- 工单 ---------- */

  async function loadTickets() {
    try {
      const params = new URLSearchParams();
      if (state.ticketSearch) params.set("q", state.ticketSearch);
      if (state.onlyMine) params.set("requester", USER_ID);
      const data = await api(`/tickets${params.toString() ? `?${params}` : ""}`);
      state.tickets = data.tickets || [];
      renderBoard();
      const pending = data.stats && data.stats.pending_approval;
      const badge = $("#nav-ticket-count");
      if (pending) {
        badge.textContent = String(pending);
        badge.hidden = false;
      } else {
        badge.hidden = true;
      }
    } catch (error) {
      toast(error.message, "error");
    }
  }

  function ticketTone(status) {
    if (status === "pending_approval") return "pending";
    if (status === "approved" || status === "processing") return "active";
    if (status === "rejected") return "rejected";
    return "done";
  }

  function renderBoard() {
    const board = $("#ticket-board");
    board.innerHTML = LANES.map((lane) => {
      const tickets = state.tickets.filter((ticket) => lane.statuses.includes(ticket.status));
      return `
        <section class="lane tone-${lane.tone}">
          <div class="lane-head">
            <span>${lane.title}</span>
            <span class="lane-count">${tickets.length}</span>
          </div>
          <div class="lane-body">
            ${
              tickets.length
                ? tickets.map(renderTicketCard).join("")
                : `<div class="lane-empty">${lane.tone === "pending" ? "没有待审批工单" : "暂无工单"}</div>`
            }
          </div>
        </section>
      `;
    }).join("");
  }

  function renderTicketCard(ticket) {
    const tone = ticketTone(ticket.status);
    return `
      <article class="ticket-card tone-${tone}" data-open-ticket="${escapeAttr(ticket.code)}" tabindex="0" role="button" aria-label="查看工单 ${escapeAttr(ticket.code)}">
        <div class="ticket-card-top">
          <span class="ticket-code">${escapeHtml(ticket.code)}</span>
          <span class="stamp">${escapeHtml(ticket.status_label || STATUS_LABEL[ticket.status] || ticket.status)}</span>
        </div>
        <h4>${escapeHtml(ticket.title)}</h4>
        <div class="ticket-meta">
          <span class="ticket-tag">${escapeHtml(ticket.category || "其他")}</span>
          <span class="ticket-tag priority-${escapeAttr(ticket.priority || "medium")}">
            <i class="priority-dot"></i>${escapeHtml(ticket.priority_label || PRIORITY_LABEL[ticket.priority] || "中")}
          </span>
        </div>
        <div class="ticket-foot">
          <span>${escapeHtml(ticket.requester || "—")}</span>
          <span>${formatTime(ticket.created_at)}</span>
        </div>
      </article>
    `;
  }

  function openModal({ title, kicker = "", body, footer = "", wide = false }) {
    const root = $("#modal-root");
    root.innerHTML = `
      <div class="modal${wide ? " is-wide" : ""}" role="dialog" aria-modal="true" aria-label="${escapeAttr(title)}">
        <div class="modal-head">
          <div>
            ${kicker ? `<div class="eyebrow">${escapeHtml(kicker)}</div>` : ""}
            <h2>${escapeHtml(title)}</h2>
          </div>
          <button class="icon-btn" type="button" data-close-modal aria-label="关闭">
            <svg class="icon"><use href="#i-close"></use></svg>
          </button>
        </div>
        <div class="modal-body">${body}</div>
        ${footer ? `<div class="modal-foot">${footer}</div>` : ""}
      </div>
    `;
    root.hidden = false;
    window.setTimeout(() => {
      const focusable = root.querySelector("input, textarea, select, button");
      if (focusable) focusable.focus();
    }, 30);
  }

  function closeModal() {
    const root = $("#modal-root");
    root.hidden = true;
    root.innerHTML = "";
    state.confirmCallback = null;
  }

  function openConfirm({ title, message, confirmLabel, onConfirm }) {
    state.confirmCallback = onConfirm;
    openModal({
      title,
      kicker: "请确认",
      body: `<p class="empty-note" style="padding-top:4px">${escapeHtml(message)}</p>`,
      footer: `
        <button class="btn btn-ghost" type="button" data-close-modal>取消</button>
        <button class="btn btn-signal" type="button" data-confirm-generic>${escapeHtml(confirmLabel)}</button>
      `,
    });
  }

  function openNewTicketModal() {
    const categories = (state.meta && state.meta.categories) || ["信息技术", "财务", "人力资源", "行政", "采购", "其他"];
    openModal({
      title: "新建工单",
      kicker: "人工提报",
      body: `
        <form class="modal-form" id="new-ticket-form">
          <label>标题<input name="title" required maxlength="80" placeholder="一句话说明问题，例如：财务部打印机无法连接"></label>
          <label>描述<textarea name="description" rows="4" required minlength="5" maxlength="2000" placeholder="补充影响范围、发生时间和已尝试的处理方式"></textarea></label>
          <div class="form-row">
            <label>类别
              <select name="category">
                ${categories.map((item) => `<option value="${escapeAttr(item)}">${escapeHtml(item)}</option>`).join("")}
              </select>
            </label>
            <label>优先级
              <select name="priority">
                <option value="medium">中</option>
                <option value="high">高</option>
                <option value="low">低</option>
              </select>
            </label>
          </div>
          <p class="empty-note" style="padding:0">提交后进入待审批状态，由审批人处理。</p>
        </form>
      `,
      footer: `
        <button class="btn btn-ghost" type="button" data-close-modal>取消</button>
        <button class="btn btn-primary" type="submit" form="new-ticket-form">提交工单</button>
      `,
    });
  }

  async function submitNewTicket(event) {
    event.preventDefault();
    const form = event.target;
    const payload = {
      title: fieldValue(form, "title").trim(),
      description: fieldValue(form, "description").trim(),
      category: fieldValue(form, "category"),
      priority: fieldValue(form, "priority"),
      requester: USER_ID,
    };
    if (!payload.title || payload.description.length < 5) {
      toast("请填写标题与至少 5 个字符的描述");
      return;
    }
    const submit = $(`button[form="new-ticket-form"]`);
    if (submit) submit.disabled = true;
    try {
      const ticket = await api("/tickets", { method: "POST", body: JSON.stringify(payload) });
      closeModal();
      toast(`工单 ${ticket.code} 已创建，等待审批`, "success");
      await loadTickets();
      loadDashboard().catch(() => {});
    } catch (error) {
      toast(error.message, "error");
      if (submit) submit.disabled = false;
    }
  }

  async function openTicketDetail(code) {
    try {
      const ticket = await api(`/tickets/${encodeURIComponent(code)}`);
      const commentBox =
        ticket.status === "pending_approval"
          ? `<div class="comment-box"><label for="ticket-comment">审批意见（可选）</label><input id="ticket-comment" maxlength="500" placeholder="例如：审批通过，请按 SLA 处理"></div>`
          : "";
      const events = (ticket.events || [])
        .map(
          (event) => `
        <li>
          <span>${formatTime(event.created_at)} · ${escapeHtml(event.actor || "系统")}</span>
          <strong>${escapeHtml(EVENT_LABEL[event.event] || event.event || "状态更新")}</strong>
          ${event.comment ? `<p>${escapeHtml(event.comment)}</p>` : ""}
        </li>
      `,
        )
        .join("");
      openModal({
        title: ticket.title,
        kicker: `${ticket.code} · ${ticket.category}`,
        wide: true,
        body: `
          <div class="ticket-detail-meta">
            <div><span>状态</span><strong>${escapeHtml(ticket.status_label || STATUS_LABEL[ticket.status] || ticket.status)}</strong></div>
            <div><span>优先级</span><strong>${escapeHtml(ticket.priority_label || PRIORITY_LABEL[ticket.priority] || "中")}</strong></div>
            <div><span>提交人</span><strong>${escapeHtml(ticket.requester || "—")}</strong></div>
            <div><span>创建时间</span><strong>${formatTime(ticket.created_at)}</strong></div>
            <div><span>审批人</span><strong>${escapeHtml(ticket.approver || "—")}</strong></div>
            <div><span>更新时间</span><strong>${formatTime(ticket.updated_at)}</strong></div>
          </div>
          <p class="ticket-description">${escapeHtml(ticket.description || "")}</p>
          ${commentBox}
          ${events ? `<ol class="event-list">${events}</ol>` : ""}
        `,
        footer: ticketFooter(ticket),
      });
    } catch (error) {
      toast(error.message, "error");
    }
  }

  function ticketFooter(ticket) {
    const code = escapeAttr(ticket.code);
    if (ticket.status === "pending_approval") {
      return `
        <button class="btn btn-ghost" type="button" data-close-modal>关闭</button>
        <button class="btn btn-ghost" type="button" data-ticket-action="reject" data-code="${code}">驳回</button>
        <button class="btn btn-signal" type="button" data-ticket-action="approve" data-code="${code}">审批通过</button>
      `;
    }
    if (ticket.status === "approved") {
      return `<button class="btn btn-ghost" type="button" data-close-modal>关闭</button><button class="btn btn-primary" type="button" data-ticket-action="processing" data-code="${code}">标记处理中</button>`;
    }
    if (ticket.status === "processing") {
      return `<button class="btn btn-ghost" type="button" data-close-modal>关闭</button><button class="btn btn-primary" type="button" data-ticket-action="resolved" data-code="${code}">标记已解决</button>`;
    }
    if (ticket.status === "resolved") {
      return `<button class="btn btn-ghost" type="button" data-close-modal>关闭</button><button class="btn btn-primary" type="button" data-ticket-action="closed" data-code="${code}">关闭工单</button>`;
    }
    return `<button class="btn btn-ghost" type="button" data-close-modal>关闭</button>`;
  }

  async function handleTicketAction(button) {
    const code = button.dataset.code;
    const action = button.dataset.ticketAction;
    const commentInput = $("#ticket-comment");
    const comment = commentInput ? commentInput.value.trim() : "";
    let path;
    let payload;
    if (action === "approve" || action === "reject") {
      path = `/tickets/${encodeURIComponent(code)}/approve`;
      payload = {
        decision: action === "approve" ? "approve" : "reject",
        comment,
        approver: ACTOR,
      };
    } else {
      path = `/tickets/${encodeURIComponent(code)}/status`;
      payload = { status: action, actor: ACTOR, comment };
    }
    button.disabled = true;
    try {
      await api(path, {
        method: "POST",
        headers: { "X-User-Role": "approver" },
        body: JSON.stringify(payload),
      });
      closeModal();
      toast(action === "approve" ? "工单已审批通过" : action === "reject" ? "工单已驳回" : "工单状态已更新", "success");
      await loadTickets();
      loadDashboard().catch(() => {});
    } catch (error) {
      button.disabled = false;
      toast(error.message, "error");
    }
  }

  /* ---------- 看板 ---------- */

  async function loadDashboard() {
    try {
      const data = await api("/dashboard");
      state.dashboard = data;
      renderDashboard(data);
    } catch (error) {
      toast(error.message, "error");
    }
  }

  function renderDashboard(data) {
    const queries = data.queries || {};
    const tickets = data.tickets || {};
    const metrics = [
      ["累计提问", queries.total || 0, "条", "用户消息"],
      ["知识回答", queries.knowledge || 0, "条", "意图为制度问答"],
      ["引用覆盖率", Math.round((queries.citation_rate || 0) * 100), "%", "含原文引用的回答"],
      ["低置信度", queries.low_confidence || 0, "条", "触发重试或拒答"],
      ["平均响应", queries.avg_latency_ms || 0, "ms", "整条工作流耗时"],
      ["反馈满意率", Math.round((queries.positive_rate || 0) * 100), "%", `${queries.feedback_total || 0} 条反馈`],
      ["工单待审批", tickets.pending_approval || 0, "张", "需要人工处理"],
      ["工单总量", tickets.total || 0, "张", "含全部状态"],
    ];
    $("#ledger").innerHTML = metrics
      .map(
        ([label, value, unit, note]) => `
        <div class="ledger-item">
          <div class="ledger-label">${escapeHtml(label)}</div>
          <div class="metric-value">${escapeHtml(value)}<small>${escapeHtml(unit)}</small></div>
          <div class="ledger-note">${escapeHtml(note)}</div>
        </div>
      `,
      )
      .join("");

    renderBars($("#intent-chart"), data.intents || [], "count", "label");
    renderBars($("#ticket-chart"), (tickets.by_status || []).filter((item) => item.cnt > 0), "cnt", "label");
    renderSplitBars($("#category-chart"), tickets.by_category || [], "工单类别");

    const lowRows = data.recent_low_confidence || [];
    $("#lowconf-list").innerHTML = lowRows.length
      ? lowRows
          .map(
            (row) => `
        <div class="compact-row">
          <div class="compact-main">
            <strong>${escapeHtml(truncate(row.content, 44))}<span class="confidence-tag">${Number(row.confidence || 0).toFixed(2)}</span></strong>
            <p>${formatTime(row.created_at)} · 建议换一种问法或转人工</p>
          </div>
          <button class="mini-btn" type="button" data-rerun="${escapeAttr(row.content)}">重问</button>
        </div>
      `,
          )
          .join("")
      : emptyNote("暂无低置信度提问。");

    const pending = data.pending_approvals || [];
    $("#pending-list").innerHTML = pending.length
      ? pending
          .map(
            (ticket) => `
        <div class="compact-row">
          <div class="compact-main">
            <strong>${escapeHtml(ticket.code)} · ${escapeHtml(truncate(ticket.title, 28))}</strong>
            <p>${escapeHtml(ticket.category)} · ${formatTime(ticket.created_at)} · ${escapeHtml(ticket.requester)}</p>
          </div>
          <button class="mini-btn" type="button" data-open-ticket="${escapeAttr(ticket.code)}">去审批</button>
        </div>
      `,
          )
          .join("")
      : emptyNote("当前没有待审批工单。");
  }

  function renderBars(container, rows, countKey, labelKey) {
    if (!rows.length) {
      container.innerHTML = emptyNote("暂无数据");
      return;
    }
    const max = Math.max(...rows.map((row) => Number(row[countKey]) || 0), 1);
    container.innerHTML = rows
      .map(
        (row) => `
      <div class="bar-row">
        <span class="bar-label">${escapeHtml(row[labelKey] || "—")}</span>
        <span class="bar-track"><span class="bar-fill" style="width:${Math.max(2, ((Number(row[countKey]) || 0) / max) * 100)}%"></span></span>
        <span class="bar-value">${row[countKey] || 0}</span>
      </div>
    `,
      )
      .join("");
  }

  function renderSplitBars(container, rows, title) {
    if (!rows.length) {
      container.innerHTML = `<h3>${escapeHtml(title)}</h3>${emptyNote("暂无数据")}`;
      return;
    }
    const max = Math.max(...rows.map((row) => Number(row.cnt) || 0), 1);
    container.innerHTML = `
      <h3>${escapeHtml(title)}</h3>
      <div class="split-bars">
        ${rows
          .slice(0, 6)
          .map(
            (row) => `
          <div class="split-bar">
            <span>${escapeHtml(row.category || "其他")}</span>
            <span class="bar-track"><span class="bar-fill" style="width:${Math.max(2, ((Number(row.cnt) || 0) / max) * 100)}%"></span></span>
            <span>${row.cnt || 0}</span>
          </div>
        `,
          )
          .join("")}
      </div>
    `;
  }

  /* ---------- 事件绑定 ---------- */

  function bindEvents() {
    $$(".nav-item").forEach((button) => {
      button.addEventListener("click", () => setView(button.dataset.view));
    });

    $("#chat-form").addEventListener("submit", (event) => {
      event.preventDefault();
      sendMessage($("#chat-input").value);
    });

    $("#chat-input").addEventListener("input", autoResize);
    $("#chat-input").addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendMessage($("#chat-input").value);
      }
    });

    $("#quick-row").addEventListener("click", (event) => {
      const chip = event.target.closest("[data-prompt]");
      if (chip) sendMessage(chip.dataset.prompt);
    });

    $("#messages").addEventListener("click", (event) => {
      const cite = event.target.closest("[data-cite]");
      if (cite) {
        const message = cite.closest(".message");
        if (message) setEvidence(message.dataset.messageId, Number(cite.dataset.cite), true);
        return;
      }
      const evidence = event.target.closest("[data-evidence]");
      if (evidence) {
        const index = evidence.dataset.citeIndex ? Number(evidence.dataset.citeIndex) : null;
        setEvidence(evidence.dataset.evidence, index, true);
        return;
      }
      const confirm = event.target.closest("[data-confirm]");
      if (confirm) {
        handleConfirm(confirm);
        return;
      }
      const feedback = event.target.closest("[data-feedback]");
      if (feedback) {
        sendFeedback(feedback.dataset.message, Number(feedback.dataset.feedback));
        return;
      }
      const copy = event.target.closest("[data-copy]");
      if (copy) {
        copyAnswer(copy.dataset.copy);
      }
    });

    $("#evidence-toggle").addEventListener("click", () => openEvidenceDrawer());
    $("#evidence-close").addEventListener("click", closeEvidenceDrawer);
    $("#drawer-backdrop").addEventListener("click", closeEvidenceDrawer);

    $("#file-input").addEventListener("change", (event) => {
      const file = event.target.files && event.target.files[0];
      uploadFile(file);
      event.target.value = "";
    });

    const dropzone = $("#dropzone");
    ["dragenter", "dragover"].forEach((type) => {
      dropzone.addEventListener(type, (event) => {
        event.preventDefault();
        dropzone.classList.add("is-dragging");
      });
    });
    ["dragleave", "drop"].forEach((type) => {
      dropzone.addEventListener(type, (event) => {
        event.preventDefault();
        dropzone.classList.remove("is-dragging");
      });
    });
    dropzone.addEventListener("drop", (event) => {
      const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
      uploadFile(file);
    });

    $("#kb-search-form").addEventListener("submit", searchKnowledge);
    $("#kb-search-close").addEventListener("click", () => {
      $("#kb-search-panel").hidden = true;
    });
    $("#reindex-btn").addEventListener("click", reindexDocs);
    $("#toggle-text-form").addEventListener("click", () => {
      const panel = $("#text-form");
      panel.hidden = !panel.hidden;
      if (!panel.hidden) {
        panel.scrollIntoView({ block: "nearest", behavior: "smooth" });
        panel.querySelector('input[name="title"]').focus();
      }
    });
    $("#text-form-close").addEventListener("click", () => {
      $("#text-form").hidden = true;
    });
    $("#text-doc-form").addEventListener("submit", submitTextDoc);
    $("#doc-tbody").addEventListener("click", (event) => {
      const button = event.target.closest("[data-delete-doc]");
      if (button) deleteDoc(button.dataset.deleteDoc, button.dataset.docTitle);
    });

    $("#ticket-search").addEventListener(
      "input",
      debounce((event) => {
        state.ticketSearch = event.target.value.trim();
        loadTickets();
      }, 260),
    );
    $("#ticket-mine").addEventListener("change", (event) => {
      state.onlyMine = event.target.checked;
      loadTickets();
    });
    $("#new-ticket-btn").addEventListener("click", openNewTicketModal);
    $("#ticket-board").addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      const card = event.target.closest("[data-open-ticket]");
      if (card) {
        event.preventDefault();
        openTicketDetail(card.dataset.openTicket);
      }
    });

    $("#modal-root").addEventListener("click", (event) => {
      if (event.target === $("#modal-root") || event.target.closest("[data-close-modal]")) {
        closeModal();
        return;
      }
      const ticketAction = event.target.closest("[data-ticket-action]");
      if (ticketAction) {
        handleTicketAction(ticketAction);
        return;
      }
      if (event.target.closest("[data-confirm-generic]")) {
        const callback = state.confirmCallback;
        if (typeof callback === "function") {
          const button = event.target.closest("[data-confirm-generic]");
          button.disabled = true;
          Promise.resolve()
            .then(callback)
            .then(() => closeModal())
            .catch((error) => {
              button.disabled = false;
              toast(error.message || "操作失败", "error");
            });
        }
      }
    });

    $("#modal-root").addEventListener("submit", (event) => {
      if (event.target.id === "new-ticket-form") submitNewTicket(event);
    });

    document.addEventListener("click", (event) => {
      const action = event.target.closest("[data-action]");
      if (!action) return;
      const name = action.dataset.action;
      if (name === "new-session") newSession();
      if (name === "open-text-form") {
        $("#text-form").hidden = false;
        setView("knowledge");
        window.setTimeout(() => {
          $("#text-form").scrollIntoView({ block: "nearest", behavior: "smooth" });
          $("#text-form").querySelector('input[name="title"]').focus();
        }, 30);
      }
      if (name === "reindex") reindexDocs();
      if (name === "refresh-docs") loadDocs();
      if (name === "new-ticket") openNewTicketModal();
      if (name === "refresh-tickets") loadTickets();
      if (name === "refresh-dashboard") loadDashboard();
      if (name === "toggle-theme") toggleTheme();
    });

    document.addEventListener("click", (event) => {
      const rerun = event.target.closest("[data-rerun]");
      if (rerun) {
        setView("chat");
        sendMessage(rerun.dataset.rerun);
        return;
      }
      const openTicket = event.target.closest("[data-open-ticket]");
      if (openTicket) openTicketDetail(openTicket.dataset.openTicket);
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        if (!$("#modal-root").hidden) closeModal();
        else closeEvidenceDrawer();
      }
    });
  }

  function newSession() {
    state.sessionId = null;
    state.sessionTitle = "";
    state.messages = [];
    state.activeMessageId = null;
    state.activeCiteIndex = null;
    state.typing = false;
    state.pendingUser = null;
    localStorage.removeItem("kb_session_id");
    updateSessionChip();
    renderMessages();
    renderEvidenceEmpty();
    setView("chat");
    $("#chat-input").focus();
  }

  async function init() {
    applyTheme(localStorage.getItem("kb_theme") || "dark");
    bindEvents();
    renderEvidenceEmpty();
    updateSessionChip();
    renderTopbarActions();
    try {
      const [health, meta] = await Promise.all([api("/health"), api("/meta")]);
      state.health = health;
      state.meta = meta;
      renderProvider(health);
      renderQuickPrompts(meta.quick_prompts || []);
      loadTickets().catch(() => {});
      loadDashboard().catch(() => {});
    } catch (error) {
      toast("无法连接后端服务，请确认服务已启动", "error");
    }
    await loadHistory();
    setView("chat");
    $("#chat-input").focus();
  }

  function renderQuickPrompts(prompts) {
    $("#quick-row").innerHTML = (prompts || [])
      .slice(0, 6)
      .map((prompt) => `<button type="button" class="quick-chip" data-prompt="${escapeAttr(prompt)}">${escapeHtml(prompt)}</button>`)
      .join("");
  }

  init();
})();
