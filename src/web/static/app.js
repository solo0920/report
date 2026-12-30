(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const PAGES = {
    overview: {
      title: "總覽",
      eyebrow: "QUANT INTELLIGENCE · OVERVIEW",
    },
    portfolio: {
      title: "作品集",
      eyebrow: "PORTFOLIO · AI ENGINEER / DATA ARCHITECT / FULL STACK",
    },
    platform: {
      title: "平台架構",
      eyebrow: "END-TO-END ARCHITECTURE · DATA → KNOWLEDGE → AI → BI",
    },
    "ai-lab": {
      title: "AI 實驗室",
      eyebrow: "GENAI · GRAPH RAG · AGENT · EVALUATION",
    },
    bi: {
      title: "資料與 BI",
      eyebrow: "DATA MART · POWER BI · METRIC LAYER",
    },
    research: {
      title: "研究報告",
      eyebrow: "PILOT RESULTS · 2013–2024",
    },
    stock: {
      title: "個股分析",
      eyebrow: "STOCK ANALYSIS · LOCAL TIER 0",
    },
    history: {
      title: "歷史資料",
      eyebrow: "DATA MAINTENANCE · COVERAGE & FRESHNESS",
    },
    indicators: {
      title: "技術指標",
      eyebrow: "INDICATOR CATALOG · TECHNICAL ANALYSIS",
    },
    code: {
      title: "程式碼",
      eyebrow: "CODE VIEWER · LOCAL DRAFT",
    },
    strategies: {
      title: "交易策略",
      eyebrow: "STRATEGY LIBRARY · REGIME GRADES",
    },
    pipeline: {
      title: "Pipeline",
      eyebrow: "DATA & MODEL PIPELINE · RUN LOG",
    },
    models: {
      title: "模型",
      eyebrow: "MODEL CATALOG · DESIGN & VALIDATION",
    },
    risk: {
      title: "風險模型",
      eyebrow: "BARRA-STYLE · FACTOR RISK",
    },
    universe: {
      title: "宇宙",
      eyebrow: "UNIVERSE / PILOT V0",
    },
    actions: {
      title: "操作台",
      eyebrow: "PIPELINE & EXECUTION",
    },
    config: {
      title: "參數",
      eyebrow: "CONFIG / MAIN.YAML",
    },
    decisions: {
      title: "決策",
      eyebrow: "OPEN QUESTIONS & PREREGISTRATION",
    },
    tasks: {
      title: "任務",
      eyebrow: "TASKS / PROGRESS",
    },
    docs: {
      title: "文件",
      eyebrow: "SPEC · TASKS · AGENTS",
    },
  };

  const CONFIG_LABELS = {
    project: "專案",
    paths: "路徑",
    sample: "樣本切分",
    data: "資料源",
    surp: "SURP 定義",
    events: "事件與進場",
    universe: "宇宙",
    liquidity: "流動性",
    costs: "交易成本",
    chips: "法人籌碼",
    backtest: "回測",
    research: "研究設定",
    inference: "統計檢定",
    data_quality: "資料品質",
    environments: "分環境",
    indicators: "技術指標",
    robustness: "穩健性 R1–R8",
    web: "控制台",
    auth: "管理者認證",
  };

  const STRATEGY_STATUS_LABELS = { active: "正式", draft: "草稿", archived: "封存" };

  const HISTORY_STATUS_LABELS = {
    latest: "最新",
    stale: "待更新",
    missing: "缺資料",
    pending_build: "待重建",
    unknown: "未檢查",
    delisted: "已下市",
    delisted_partial: "下市資料缺漏",
    delisted_missing: "下市無資料",
  };
  const HISTORY_GROUP_LABELS = { latest: "最新", stale: "待更新", missing: "缺資料", unknown: "未檢查" };
  const HOVER_DELAY_MS = 100;

  const state = {
    page: "overview",
    overview: null,
    portfolio: null,
    platform: null,
    aiLab: null,
    aiLabResult: null,
    aiLabResultMode: null,
    bi: null,
    research: null,
    researchVersion: null,
    reportOptions: null,
    reportSections: null,
    reportFormat: "pdf",
    reportStock: null,
    reportBusy: false,
    reportSearchTimer: null,
    reportTitle: "",
    reportBundles: null,
    reportDiff: null,
    stockCode: "2330",
    stockProfile: null,
    stockQuote: null,
    stockSearch: null,
    history: null,
    historyQuery: "",
    historyMarket: "all",
    historyGroup: "all",
    historyStatus: "all",
    historyPreset: "all",
    historyDay: "",
    historyCoverage: "all",
    historySort: "priority",
    historyOffset: 0,
    historyLimit: 100,
    historyBatch: 55,
    historyChecking: false,
    historyCheckResult: null,
    historyRun: null,
    historyTimer: null,
    indicators: null,
    strategies: null,
    pipeline: null,
    pipelineTimer: null,
    pipelinePinned: null,
    pipelineHover: null,
    models: null,
    modelTab: null,
    modelWorked: {},
    modelWorkedErrors: {},
    risk: null,
    strategyKey: null,
    strategyRegime: null,
    strategyQuery: "",
    strategyStatus: "all",
    strategyCategory: "all",
    universe: null,
    universeVersion: null,
    universeQuery: "",
    universeGroup: "ALL",
    universeReason: "ALL",
    universeIndustry: "ALL",
    universeSort: { key: "stock_id", dir: 1 },
    actions: null,
    config: null,
    questions: null,
    tasks: null,
    docsIndex: null,
    docKey: "spec",
    doc: null,
    runs: null,
    activeRun: null,
    pollTimer: null,
    decisionFilter: "ALL",
    decisionQuery: "",
    loading: false,
  };

  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[char]));

  const rich = (value) =>
    esc(value).replace(/`([^`]+)`/g, "<code>$1</code>");

  const renderMath = (root = document) => {
    if (!window.katex) return;
    $$("[data-katex]", root).forEach((element) => {
      if (element.dataset.katexRendered === "1") return;
      const tex = element.getAttribute("data-katex") || "";
      if (!tex) return;
      try {
        window.katex.render(tex, element, {
          throwOnError: false,
          displayMode: element.dataset.katexDisplay === "true",
          strict: "ignore",
        });
        element.dataset.katexRendered = "1";
        element.classList.add("katex-ready");
      } catch (_) {
        element.textContent = tex;
      }
    });
  };

  const num = (value, digits = 2, signed = false) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    const text = Number(value).toFixed(digits);
    return signed && Number(value) >= 0 ? `+${text}` : text;
  };

  const pct = (value, digits = 1, signed = false) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    const text = `${(Number(value) * 100).toFixed(digits)}%`;
    return signed && Number(value) >= 0 ? `+${text}` : text;
  };

  const fmtSmall = (value, digits = 6) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    const number = Number(value);
    if (number === 0) return "0";
    if (Math.abs(number) < 0.001) return number.toExponential(2).replace("e-", "e−");
    return number.toFixed(digits);
  };

  const fmtBytes = (bytes) => {
    const value = Number(bytes || 0);
    if (value >= 1e9) return `${(value / 1e9).toFixed(1)} GB`;
    if (value >= 1e6) return `${(value / 1e6).toFixed(1)} MB`;
    if (value >= 1e3) return `${(value / 1e3).toFixed(1)} KB`;
    return `${value} B`;
  };

  const fmtDate = (value, withTime = false) => {
    if (!value) return "—";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return new Intl.DateTimeFormat("zh-TW", withTime ? {
      month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    } : {
      year: "numeric", month: "2-digit", day: "2-digit",
    }).format(date);
  };

  const fmtMonth = (value) => {
    if (!value) return "—";
    return String(value).replace("-", "/");
  };

  const fmtDuration = (seconds) => {
    if (seconds === null || seconds === undefined || Number.isNaN(Number(seconds))) return "—";
    const total = Math.max(0, Math.round(Number(seconds)));
    if (total < 60) return `${total}s`;
    const minutes = Math.floor(total / 60);
    const rest = total % 60;
    return `${minutes}m ${String(rest).padStart(2, "0")}s`;
  };

  const durationOf = (run) => {
    if (!run || !run.started_at) return null;
    const end = run.finished_at ? new Date(run.finished_at) : new Date();
    const start = new Date(run.started_at);
    return (end - start) / 1000;
  };

  const statusClass = (status) => {
    const value = String(status || "").toLowerCase();
    if (["open", "default", "resolved", "ok", "succeeded", "running", "queued", "failed", "blocked", "same", "skipped", "done", "doing", "winner", "loser"].includes(value)) {
      return value;
    }
    return "";
  };

  const badge = (status, label) => {
    const value = String(status || "");
    return `<span class="pill ${statusClass(value)}">${esc(label || value)}</span>`;
  };

  const api = async (path, options = {}) => {
    const response = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    let payload = null;
    try { payload = await response.json(); } catch (_) { /* ignore */ }
    if (response.status === 401) {
      const next = `${window.location.pathname}${window.location.hash || ""}`;
      window.location.href = `/login?next=${encodeURIComponent(next)}`;
      throw new Error("需要管理者登入");
    }
    if (!response.ok) {
      throw new Error(payload?.detail || payload?.message || `HTTP ${response.status}`);
    }
    return payload;
  };

  const timeAgo = (value) => {
    if (!value) return "—";
    const diff = (Date.now() - new Date(value).getTime()) / 1000;
    if (diff < 60) return "剛剛";
    if (diff < 3600) return `${Math.floor(diff / 60)} 分鐘前`;
    if (diff < 86400) return `${Math.floor(diff / 3600)} 小時前`;
    return `${Math.floor(diff / 86400)} 天前`;
  };

  const showToast = (message, isError = false) => {
    const toast = $("#toast");
    toast.textContent = message;
    toast.classList.toggle("error", isError);
    toast.classList.add("show");
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => toast.classList.remove("show"), 3600);
  };

  const pageRoot = (page) => $(`#page-${page}`);

  const setLoading = (loading) => {
    state.loading = loading;
    $("#page-loading").hidden = !loading;
    $("#refresh-btn").classList.toggle("spinning", loading);
  };

  const currentPage = () => {
    const key = location.hash.replace(/^#\//, "").split("?")[0];
    return PAGES[key] ? key : "overview";
  };

  const hashQuery = () => new URLSearchParams(location.hash.split("?")[1] || "");

  const setHeader = (page) => {
    const meta = PAGES[page];
    $("#page-title").textContent = meta.title;
    $("#page-eyebrow").textContent = meta.eyebrow;
    $$(".nav a").forEach((link) => link.classList.toggle("active", link.dataset.nav === page));
  };

  const showOnly = (page) => {
    $$(".page").forEach((section) => section.classList.toggle("active", section.dataset.page === page));
  };

  const renderError = (root, error) => {
    root.innerHTML = `
      <div class="panel error-panel">
        <div class="panel-head"><h3>載入失敗</h3></div>
        <p class="muted">${esc(error.message || error)}</p>
        <button class="btn ghost small" data-refresh-page>重試</button>
      </div>`;
  };

  async function showPage(page, force = false) {
    if (!PAGES[page]) page = "overview";
    if (state.pipelineTimer && page !== "pipeline") {
      clearInterval(state.pipelineTimer);
      state.pipelineTimer = null;
    }
    state.page = page;
    setHeader(page);
    showOnly(page);
    const root = pageRoot(page);
    setLoading(true);
    try {
      if (!state.overview || force) {
        state.overview = await api("/api/overview");
        paintShell();
      }
      if (page === "overview") {
        renderOverview();
      } else if (page === "portfolio") {
        if (!state.portfolio || force) state.portfolio = await api("/api/portfolio");
        renderPortfolio();
      } else if (page === "platform") {
        if (!state.platform || force) state.platform = await api("/api/platform");
        renderPlatform();
      } else if (page === "ai-lab") {
        if (!state.aiLab || force) state.aiLab = await api("/api/ai-lab");
        renderAiLab();
      } else if (page === "bi") {
        if (!state.bi || force) state.bi = await api("/api/bi");
        renderBi();
      } else if (page === "research") {
        if (!state.research || force) {
          const query = state.researchVersion ? `?version=${encodeURIComponent(state.researchVersion)}` : "";
          state.research = await api(`/api/research${query}`);
          state.researchVersion = state.research.version || state.researchVersion;
        }
        renderResearch();
      } else if (page === "stock") {
        await renderStock();
      } else if (page === "history") {
        await renderHistory();
      } else if (page === "indicators") {
        await renderIndicators();
      } else if (page === "code") {
        await renderCode();
      } else if (page === "strategies") {
        await renderStrategies();
      } else if (page === "pipeline") {
        await renderPipeline();
      } else if (page === "models") {
        await renderModels();
      } else if (page === "risk") {
        await renderRisk();
      } else if (page === "universe") {
        if (!state.universe || force) {
          const query = state.universeVersion ? `?version=${encodeURIComponent(state.universeVersion)}` : "";
          state.universe = await api(`/api/universe${query}`);
          state.universeVersion = state.universe.version || state.universeVersion;
        }
        renderUniverse();
      } else if (page === "actions") {
        if (!state.runs || force) state.runs = await api("/api/runs");
        paintShell();
        renderActions();
        if (state.runs?.active) startPolling(state.runs.active.id, false);
      } else if (page === "config") {
        if (!state.config || force) state.config = await api("/api/config");
        renderConfig();
      } else if (page === "decisions") {
        if (!state.questions || force) state.questions = await api("/api/questions");
        renderDecisions();
      } else if (page === "tasks") {
        if (!state.tasks || force) state.tasks = await api("/api/tasks");
        renderTasks();
      } else if (page === "docs") {
        if (!state.docsIndex || force) state.docsIndex = await api("/api/docs");
        renderDocs();
      }
      setLoading(false);
    } catch (error) {
      setLoading(false);
      renderError(root, error);
    }
  }

  function paintShell() {
    const overview = state.overview;
    if (!overview) return;
    $("#side-stage").textContent = overview.stage?.code || "—";
    $("#side-commit").textContent = overview.git?.commit || "—";
    $("#side-seed").textContent = overview.project?.seed ?? "—";
    $("#side-commit").title = overview.git?.committed_at || "";
    $("#nav-open-count").textContent = overview.decisions?.open ?? 0;
    $("#nav-open-count").style.display = (overview.decisions?.open ?? 0) > 0 ? "" : "none";
    $("#nav-report-dot").classList.toggle("on", Boolean(overview.research?.available));
    $("#asof").textContent = `更新 ${timeAgo(overview.generated_at)}`;
    $("#footer-status").textContent = overview.stage?.label || "";
    $("#quick-test").disabled = Boolean(state.runs?.active);
  }

  const FEATURE_ICONS = {
    research: '<path d="M4 19V5"/><path d="M4 19h16"/><path d="M7 15l4-4 3 2 5-7"/>',
    stock: '<path d="M5 4v16"/><path d="M5 19h15"/><path d="M8 15l3-4 3 2 5-6"/><circle cx="8" cy="15" r="1"/><circle cx="11" cy="11" r="1"/><circle cx="14" cy="13" r="1"/><circle cx="19" cy="7" r="1"/>',
    history: '<ellipse cx="12" cy="5.5" rx="7" ry="3"/><path d="M5 5.5v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/><path d="M5 11.5v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/><path d="M9 17.5h.01M12 18h.01"/>',
    indicators: '<path d="M4 19V5"/><path d="M4 19h16"/><path d="M7 16l3-5 3 2 4-7"/><path d="M17 6h3v3"/>',
    strategies: '<path d="M4 6h16"/><path d="M4 12h16"/><path d="M4 18h10"/><circle cx="19" cy="18" r="2"/>',
    pipeline: '<path d="M4 6h6v4H4z"/><path d="M14 6h6v4h-6z"/><path d="M4 16h6v4H4z"/><path d="M14 16h6v4h-6z"/><path d="M10 8h4"/><path d="M7 10v6"/><path d="M17 10v6"/>',
    models: '<path d="M12 3l8 4-8 4-8-4 8-4z"/><path d="M4 12l8 4 8-4"/><path d="M4 17l8 4 8-4"/>',
    risk: '<path d="M4 19V5"/><path d="M4 19h16"/><path d="M7 15l3-3 3 2 4-6"/><path d="M17 8h3v3"/>',
    universe: '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
    actions: '<circle cx="12" cy="12" r="8.5"/><path d="M10 8.7l5.2 3.3-5.2 3.3z"/>',
    config: '<path d="M4 7h9"/><path d="M17 7h3"/><circle cx="15" cy="7" r="2"/><path d="M4 17h3"/><path d="M11 17h9"/><circle cx="9" cy="17" r="2"/>',
    decisions: '<circle cx="12" cy="12" r="8.5"/><path d="M9.8 9.3a2.3 2.3 0 1 1 3.5 2c-.8.5-1.3.9-1.3 1.9"/><circle cx="12" cy="16.8" r=".7" fill="currentColor" stroke="none"/>',
    tasks: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 12.5l2.5 2.5L16 9"/>',
    docs: '<path d="M7 3.5h7l4 4V20a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1z"/><path d="M14 3.5V8h4"/><path d="M9 12h6"/><path d="M9 15.5h6"/><path d="M9 19h4"/>',
  };

  const runStatusLabel = (status) =>
    ({ succeeded: "成功", failed: "失敗", running: "執行中", queued: "排隊中", cancelled: "已取消" }[status] || status || "未知");

  function featureCard({
    key,
    title,
    eyebrow,
    status,
    statusClass = "",
    tone = "",
    metric,
    metricSub,
    desc,
    facts = [],
    chips = [],
    progress = null,
    actions = "",
  }) {
    const pctValue = progress === null ? null : Math.max(0, Math.min(100, Number(progress) || 0));
    return `
      <article class="feature-card ${tone ? `tone-${tone}` : ""}" data-feature="${esc(key)}">
        <div class="feature-card-head">
          <span class="feature-icon"><svg viewBox="0 0 24 24" aria-hidden="true">${FEATURE_ICONS[key] || ""}</svg></span>
          <div class="feature-title">
            <strong>${esc(title)}</strong>
            <span>${esc(eyebrow)}</span>
          </div>
          <span class="pill ${esc(statusClass)}">${esc(status)}</span>
        </div>
        ${metric !== undefined ? `<div class="feature-metric">${esc(metric)}${metricSub ? `<small>${esc(metricSub)}</small>` : ""}</div>` : ""}
        ${desc ? `<p class="feature-desc">${esc(desc)}</p>` : ""}
        ${facts.length ? `<dl class="feature-facts">${facts.map(([label, value]) => `<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`).join("")}</dl>` : ""}
        ${chips.length ? `<div class="feature-chips">${chips.map((chip) => `<span>${esc(chip)}</span>`).join("")}</div>` : ""}
        ${pctValue !== null ? `<div class="feature-progress" role="progressbar" aria-valuenow="${pctValue}" aria-valuemin="0" aria-valuemax="100"><span style="width:${pctValue}%"></span></div>` : ""}
        <div class="feature-foot">${actions}</div>
      </article>`;
  }

  function renderOverview() {
    const overview = state.overview;
    if (!overview) return;
    const root = pageRoot("overview");
    const features = overview.features || {};
    const research = overview.research || {};
    const reportReady = Boolean(research.available);
    const headline = research.headline || {};
    const pilot = research.pilot || {};
    const decisions = overview.decisions || {};
    const tasks = overview.tasks || {};
    const data = overview.data || [];
    const clean = data.filter((item) => item.stage === "clean");
    const cleanReady = clean.filter((item) => item.exists).length;
    const testRun = overview.last_runs?.tests;
    const ingest = overview.ingest_progress;
    const openBlocking = (overview.open_questions || []).filter((q) => ["OPEN", "DEFAULT"].includes(q.status));
    const stageDone = ["REPORT", "FEATURES", "CLEAN"].includes(overview.stage?.code);
    const researchBase = reportReady ? `/reports/${encodeURIComponent(research.version)}` : "";

    const researchCard = featureCard({
      key: "research",
      title: "研究報告",
      eyebrow: "PILOT RESULTS · 2013–2024",
      status: reportReady ? "已產生" : "待執行",
      statusClass: reportReady ? "ok" : "open",
      tone: reportReady ? ((headline.long_short_net_ann || 0) >= 0 ? "teal" : "red") : "amber",
      metric: reportReady ? pct(headline.long_short_net_ann, 1, true) : "—",
      metricSub: "多空淨年化 · 扣成本",
      desc: reportReady
        ? `${research.version} · ${headline.n_months ?? "—"} 個月 · ${pilot.universe ?? "—"} 檔 Pilot`
        : "尚未產生研究報告與 summary",
      facts: reportReady ? [
        ["多空 Sharpe", num(headline.long_short_sharpe, 2, true)],
        ["樣本外 Sharpe", num(headline.out_sample_sharpe, 2, true)],
        ["IC 均值／ICIR", `${num(headline.ic_mean, 3, true)}／${num(headline.icir, 2, true)}`],
      ] : [],
      actions: `<span class="feature-links">${reportReady ? `<a class="link-btn" href="${esc(research.report_url || "#/research")}" target="_blank" rel="noreferrer">報告原文 ↗</a>` : ""}<button class="link-btn" data-goto="research">開啟研究報告 →</button></span>`,
    });

    const stock = features.stock || {};
    const latestStock = stock.latest;
    const stockCard = featureCard({
      key: "stock",
      title: "個股分析",
      eyebrow: "STOCK ANALYSIS · TIER 0",
      status: "可查詢",
      statusClass: "ok",
      tone: "teal",
      metric: String(stock.bundles ?? 0),
      metricSub: "份凍結個股報告",
      desc: latestStock
        ? `最新：${latestStock.stock_id} ${latestStock.name} · ${latestStock.version} · 資料日 ${latestStock.data_as_of || "—"}`
        : "查詢個股技術分析、基本資料、財務與研究脈絡",
      facts: [
        ["分析模組", "技術分析・基本資料・財務"],
        ["報告產生器", "7 種格式・預覽・diff"],
      ],
      actions: `<span class="feature-links">${latestStock?.stock_id ? `<a class="link-btn" href="/stocks/${encodeURIComponent(latestStock.stock_id)}" target="_blank" rel="noreferrer">最新個股頁 ↗</a>` : ""}<button class="link-btn" data-goto="stock">開啟個股分析 →</button></span>`,
    });

    const models = features.models || {};
    const modelsReady = Boolean(models.model_ready);
    const modelsCard = featureCard({
      key: "models",
      title: "模型",
      eyebrow: "MODEL CATALOG · DESIGN & VALIDATION",
      status: modelsReady ? "已驗收" : "未通過",
      statusClass: modelsReady ? "ok" : "failed",
      tone: modelsReady ? "teal" : "amber",
      metric: String(models.count ?? 0),
      metricSub: "個模型（風險模型＋基準）",
      desc: `snapshot ${models.snapshot_status || "—"} · ${models.clean_stocks ?? "—"}／${models.universe_total ?? "—"} 檔`,
      facts: [
        ["model_ready", modelsReady ? "true" : "false"],
        ["gap flags open", num(models.open_flags, 0)],
      ],
      actions: `<button class="link-btn" data-goto="models">開啟模型目錄 →</button>`,
    });

    const risk = features.risk || {};
    const riskPassed = Boolean(risk.passed);
    const riskCard = featureCard({
      key: "risk",
      title: "風險模型",
      eyebrow: "BARRA-STYLE · FACTOR RISK",
      status: riskPassed ? "已通過" : "未通過",
      statusClass: riskPassed ? "ok" : "failed",
      tone: riskPassed ? "teal" : "amber",
      metric: String(risk.factors ?? 0),
      metricSub: "個因子 · Barra-style",
      desc: `${risk.start || "—"}–${risk.end || "—"} · ${risk.months ?? "—"} 月 · 平均 ${num(risk.mean_obs, 0)} 檔`,
      facts: [
        ["Barra bias", num(risk.bias, 3)],
        ["驗收區間", `${num(risk.lower, 3)}–${num(risk.upper, 3)}`],
        ["平均 R²", num(risk.mean_r2, 3)],
      ],
      actions: `<button class="link-btn" data-goto="risk">開啟風險模型 →</button>`,
    });

    const universe = features.universe || {};
    const universeCard = featureCard({
      key: "universe",
      title: "宇宙",
      eyebrow: "UNIVERSE / PILOT",
      status: universe.universe ? `${universe.universe} 檔` : "待建立",
      statusClass: universe.universe ? "ok" : "open",
      tone: "teal",
      metric: String(universe.universe ?? "—"),
      metricSub: "檔 Pilot 宇宙",
      desc: `${universe.current ?? "—"} 現行 · ${universe.delisted ?? "—"} 下市 · ${universe.industries ?? "—"} 產業`,
      facts: [
        ["版本", universe.version || "—"],
        ["基準日", universe.selected_as_of || "—"],
        ["全市場候選", num(universe.candidates, 0)],
      ],
      actions: `<button class="link-btn" data-goto="universe">開啟宇宙 →</button>`,
    });

    const history = features.history || {};
    const historyStale = Boolean(history.local_latest && history.twse_price_date && history.local_latest < history.twse_price_date);
    const historyCard = featureCard({
      key: "history",
      title: "歷史資料",
      eyebrow: "DATA MAINTENANCE · FRESHNESS",
      status: history.checked_at ? (historyStale ? "待更新" : "最新") : "未檢查",
      statusClass: history.checked_at ? (historyStale ? "open" : "ok") : "",
      tone: history.checked_at ? (historyStale ? "amber" : "teal") : "blue",
      metric: history.local_latest || "—",
      metricSub: "本地行情最新日",
      desc: `${num(history.candidates, 0)} 檔候選 · 官方 TWSE ${history.twse_price_date || "—"}／TPEx ${history.tpex_price_date || "—"}`,
      facts: [
        ["官方月營收", history.twse_revenue_month || "—"],
        ["上次檢查", history.checked_at ? fmtDate(history.checked_at, true) : "—"],
        ["檢查錯誤", String(history.errors ?? 0)],
      ],
      actions: `<button class="link-btn" data-goto="history">開啟歷史資料 →</button>`,
    });

    const pipe = features.pipeline || {};
    const pipeHealthy = pipe.snapshot_status === "complete" && !pipe.current_run;
    const pipeShort = pipe.snapshot_id ? String(pipe.snapshot_id).split("-").pop() : "";
    const pipelineCard = featureCard({
      key: "pipeline",
      title: "Pipeline",
      eyebrow: "DATA & MODEL PIPELINE · RUN LOG",
      status: pipe.current_run ? "執行中" : pipeHealthy ? "正常" : pipe.snapshot_id ? "需注意" : "未建立",
      statusClass: pipe.current_run ? "running" : pipeHealthy ? "ok" : pipe.snapshot_id ? "open" : "",
      tone: pipeHealthy ? "teal" : "amber",
      metric: pipe.clean_stocks != null ? `${num(pipe.clean_stocks, 0)}／${num(pipe.universe_total, 0)}` : "—",
      metricSub: "clean 檔數／候選宇宙",
      desc: pipe.snapshot_id ? `snapshot ${pipeShort} · ${pipe.snapshot_status || "—"}` : "尚未建立 snapshot",
      facts: [
        ["節點", `${pipe.nodes_ok ?? 0}／${pipe.nodes_total ?? 0} 正常`],
        ["目前執行", pipe.current_run ? `${pipe.current_run.pipeline || "—"} · ${pipe.current_run.step || "—"}` : "閒置"],
        ["最近執行", pipe.latest_run_at ? timeAgo(pipe.latest_run_at) : "—"],
      ],
      actions: `<button class="link-btn" data-goto="pipeline">查看 Pipeline →</button>`,
    });

    const indicators = features.indicators || {};
    const indicatorsCard = featureCard({
      key: "indicators",
      title: "技術指標",
      eyebrow: "INDICATOR CATALOG",
      status: "描述用",
      statusClass: "",
      tone: "teal",
      metric: String(indicators.count ?? 0),
      metricSub: "種技術指標",
      desc: "僅作描述，不產生交易訊號。",
      chips: indicators.labels || [],
      actions: `<button class="link-btn" data-goto="indicators">查看指標目錄 →</button>`,
    });

    const strategies = features.strategies || {};
    const strategiesCard = featureCard({
      key: "strategies",
      title: "交易策略",
      eyebrow: "STRATEGY LIBRARY · REGIME GRADES",
      status: strategies.enabled ? `${strategies.enabled} 已啟用` : "未啟用",
      statusClass: strategies.enabled ? "ok" : "",
      tone: "teal",
      metric: String(strategies.total ?? 0),
      metricSub: "個內建策略",
      desc: `正式 ${strategies.active ?? 0} 個 · 分類：${(strategies.categories || []).join("、") || "—"}`,
      actions: `<button class="link-btn" data-goto="strategies">管理策略 →</button>`,
    });

    const actionsFeature = features.actions || {};
    const latestRun = Object.values(overview.last_runs || {})
      .filter(Boolean)
      .sort((a, b) => new Date(b.finished_at || b.started_at || 0) - new Date(a.finished_at || a.started_at || 0))[0];
    const actionsCard = featureCard({
      key: "actions",
      title: "操作台",
      eyebrow: "PIPELINE & EXECUTION",
      status: testRun ? `測試${runStatusLabel(testRun.status)}` : "待執行",
      statusClass: testRun ? (testRun.status === "succeeded" ? "ok" : testRun.status === "failed" ? "failed" : "running") : "",
      tone: testRun?.status === "failed" ? "red" : "blue",
      metric: `${actionsFeature.available ?? 0}／${actionsFeature.total ?? 0}`,
      metricSub: "個可執行動作",
      desc: "pytest、lint、資料抓取、特徵建表、主版本與穩健性檢定。",
      facts: [
        ["最近測試", testRun ? `${runStatusLabel(testRun.status)} · ${timeAgo(testRun.finished_at || testRun.started_at)}` : "尚未執行"],
        ["最近動作", latestRun ? `${latestRun.label || latestRun.action || "—"} · ${timeAgo(latestRun.finished_at || latestRun.started_at)}` : "—"],
        ["資料檔就位", `${actionsFeature.data_files ?? 0}／${actionsFeature.data_total ?? 0}`],
      ],
      actions: `<button class="link-btn" data-goto="actions">前往操作台 →</button>`,
    });

    const configFeature = features.config || {};
    const pendingCount = Number(configFeature.pending ?? 0);
    const configCard = featureCard({
      key: "config",
      title: "參數",
      eyebrow: "CONFIG / MAIN.YAML",
      status: pendingCount ? `${pendingCount} 待決` : "已定案",
      statusClass: pendingCount ? "open" : "ok",
      tone: pendingCount ? "amber" : "teal",
      metric: String(pendingCount),
      metricSub: "項待決參數",
      desc: pendingCount ? `待決：${(configFeature.pending_paths || []).join("、")}` : "config/main.yaml 無 null 待決參數。",
      facts: [
        ["設定檔", configFeature.path || "config/main.yaml"],
        ["主版本", "單一主版本＋R1–R8"],
        ["種子", String(overview.project?.seed ?? "—")],
      ],
      actions: `<button class="link-btn" data-goto="config">檢視參數 →</button>`,
    });

    const decisionsCard = featureCard({
      key: "decisions",
      title: "決策",
      eyebrow: "OPEN QUESTIONS & PREREGISTRATION",
      status: decisions.open ? `${decisions.open} OPEN` : "無 OPEN",
      statusClass: decisions.open ? "open" : "ok",
      tone: decisions.open ? "amber" : "teal",
      metric: String(decisions.total ?? 0),
      metricSub: "項登錄決策",
      desc: decisions.open ? `另有 ${decisions.default ?? 0} 項暫採預設，需在正式結果前確認。` : `全部結案或暫採預設（${decisions.default ?? 0} 項）。`,
      facts: [
        ["OPEN", String(decisions.open ?? 0)],
        ["DEFAULT", String(decisions.default ?? 0)],
        ["RESOLVED", String(decisions.resolved ?? 0)],
      ],
      actions: `<button class="link-btn" data-goto="decisions">檢視決策登錄 →</button>`,
    });

    const tasksCard = featureCard({
      key: "tasks",
      title: "任務",
      eyebrow: "TASKS / PROGRESS",
      status: `${num(tasks.percent, 1)}% 完成`,
      statusClass: (tasks.percent ?? 0) >= 100 ? "ok" : "",
      tone: "blue",
      metric: `${tasks.done ?? 0}／${tasks.total ?? 0}`,
      metricSub: "項任務完成",
      progress: tasks.percent ?? 0,
      facts: [["剩餘", String(Math.max(0, (tasks.total ?? 0) - (tasks.done ?? 0)))]],
      actions: `<button class="link-btn" data-goto="tasks">查看任務清單 →</button>`,
    });

    const docs = features.docs || {};
    const docsCard = featureCard({
      key: "docs",
      title: "文件",
      eyebrow: "SPEC · TASKS · AGENTS",
      status: `${docs.count ?? 0} 份`,
      statusClass: "ok",
      tone: "blue",
      metric: String(docs.count ?? 0),
      metricSub: "份規格與治理文件",
      desc: "SPEC、TASKS、AGENTS、待決問題、資料條款、Holdout 協定與資料檢查點。",
      actions: `<button class="link-btn" data-goto="docs">開啟文件 →</button>`,
    });

    const featureGroups = [
      {
        id: "research",
        eyebrow: "RESEARCH & ANALYSIS",
        title: "研究與分析",
        description: "研究結論、個股工作台、模型與宇宙",
        cards: [researchCard, stockCard, modelsCard, riskCard, universeCard],
      },
      {
        id: "data",
        eyebrow: "DATA & STRATEGY",
        title: "資料與策略",
        description: "資料維護、Pipeline、技術指標與交易策略",
        cards: [historyCard, pipelineCard, indicatorsCard, strategiesCard],
      },
      {
        id: "governance",
        eyebrow: "GOVERNANCE & OPERATIONS",
        title: "治理與操作",
        description: "可執行指令、參數、決策、任務與文件",
        cards: [actionsCard, configCard, decisionsCard, tasksCard, docsCard],
      },
    ];

    const quickFigures = reportReady ? `
      <section class="panel overview-figures">
        <div class="panel-head">
          <div><h3>最新研究快照</h3><p>Pilot 結果，非最終完整宇宙結論</p></div>
          <button class="link-btn" data-goto="research">完整報告 →</button>
        </div>
        <div class="grid two">
          <figure class="figure-card">
            <img src="${researchBase}/figures/performance.png" alt="累積報酬" loading="lazy" />
            <figcaption>累積報酬：多空、Q5、TAIEX 與樣本等權</figcaption>
          </figure>
          <figure class="figure-card">
            <img src="${researchBase}/figures/ic.png" alt="SURP IC" loading="lazy" />
            <figcaption>月頻 IC 與 12 個月滾動平均</figcaption>
          </figure>
        </div>
      </section>` : "";

    const brand = overview.brand || {};
    const portfolioSummary = overview.portfolio_summary || {};
    const tracks = portfolioSummary.tracks || [];
    const featuredProjects = portfolioSummary.projects || [];

    root.innerHTML = `
      <section class="brand-hero">
        <div class="brand-hero-copy">
          <span class="eyebrow">${esc(brand.english || "Quant Intelligence")} · ${esc(brand.subtitle || "")}</span>
          <h2>${esc(brand.name || "量化智研")} <span>${esc(brand.english || "Quant Intelligence")}</span></h2>
          <p class="brand-headline">${esc(brand.headline || "")}</p>
          <p class="brand-summary">${esc(brand.summary || "")}</p>
          <div class="brand-tags">${(brand.tags || []).map((tag) => `<span>${esc(tag)}</span>`).join("")}</div>
          <div class="hero-actions">
            <button class="btn primary" data-goto="portfolio">查看作品集</button>
            <button class="btn ghost" data-goto="platform">平台架構</button>
            <button class="btn ghost" data-goto="ai-lab">Graph RAG 實驗室</button>
            <button class="btn ghost" data-goto="bi">Power BI 資料層</button>
          </div>
        </div>
        <div class="brand-role-grid">
          ${tracks.map((track) => `
            <a class="role-tile tone-${esc(track.tone || "teal")}" href="${esc(track.href || "#/overview")}">
              <span>${esc(track.subtitle || "")}</span>
              <strong>${esc(track.title || "")}</strong>
              <small>查看對照 →</small>
            </a>`).join("")}
        </div>
      </section>

      <section class="overview-projects">
        <div class="feature-section-head">
          <div>
            <span class="eyebrow">FEATURED WORK</span>
            <h3>代表作品</h3>
          </div>
          <button class="link-btn" data-goto="portfolio">完整作品集與職能對照 →</button>
        </div>
        <div class="project-grid">
          ${featuredProjects.map((project) => `
            <a class="project-mini tone-${esc(project.tone || "teal")}" href="#/portfolio">
              <span class="project-kicker">${esc(project.kicker || "")}</span>
              <strong>${esc(project.name || "")}</strong>
              <small>${esc(project.role || "")}</small>
              <p>${esc(project.summary || "")}</p>
              <span class="project-more">案例詳情 →</span>
            </a>`).join("")}
        </div>
      </section>

      <section class="overview-hero">
        <div class="overview-pulse">
          ${[
            ["階段", overview.stage?.code || "—", overview.stage?.label || "", stageDone ? "teal" : "amber"],
            ["待決問題", String(decisions.open ?? 0), `${decisions.default ?? 0} 預設 · ${decisions.resolved ?? 0} 已結案`, decisions.open ? "amber" : "teal"],
            ["任務進度", `${num(tasks.percent, 1)}%`, `${tasks.done ?? 0}／${tasks.total ?? 0} 完成`, "blue"],
            ["清洗資料", `${cleanReady}／${clean.length}`, `pilot 已抓取 ${ingest ? `${ingest.completed}／${ingest.total}` : "—"} 檔`, cleanReady === clean.length ? "teal" : "amber"],
          ].map(([label, value, sub, tone]) => `
            <div class="pulse-tile ${tone}">
              <span>${esc(label)}</span>
              <strong>${esc(value)}</strong>
              <small>${esc(sub)}</small>
            </div>`).join("")}
        </div>
      </section>

      ${featureGroups.map((group) => `
        <section class="feature-section" data-feature-group="${esc(group.id)}">
          <div class="feature-section-head">
            <div>
              <span class="eyebrow">${esc(group.eyebrow)}</span>
              <h3>${esc(group.title)}</h3>
            </div>
            <p>${esc(group.description)} · ${group.cards.length} 個功能</p>
          </div>
          <div class="feature-grid">${group.cards.join("")}</div>
        </section>`).join("")}

      ${quickFigures}

      <div class="grid sidebar-main">
        <section class="panel">
          <div class="panel-head"><div><h3>研究管線</h3><p>目前階段與阻塞點</p></div><span class="mono">${esc(overview.stage?.code || "")}</span></div>
          <div class="pipeline">
            ${(overview.pipeline || []).map((step) => `
              <div class="pipeline-step ${esc(step.state)}">
                <span class="step-dot"></span>
                <div class="pipeline-body"><strong>${esc(step.label)}</strong><span>${esc(step.detail)}</span></div>
              </div>`).join("")}
          </div>
        </section>
        <section class="panel">
          <div class="panel-head"><div><h3>待決焦點</h3><p>未結案或暫採預設的問題</p></div><button class="link-btn" data-goto="decisions">全部 →</button></div>
          <div class="mini-list">
            ${openBlocking.length ? openBlocking.slice(0, 6).map((item) => `
              <div class="mini-item">
                <span class="qid">${esc(item.id)}</span>
                <span class="qtext"><strong>${rich(item.question)}</strong>${rich(item.handling || "")}</span>
                ${badge(item.status)}
              </div>`).join("") : '<div class="empty"><strong>沒有未結案問題</strong>目前設定已可執行主版本。</div>'}
          </div>
        </section>
      </div>
    `;
  }

  function renderPortfolio() {
    const payload = state.portfolio;
    if (!payload) return;
    const root = pageRoot("portfolio");
    const brand = payload.brand || {};
    const tracks = payload.tracks || [];
    const projects = payload.projects || [];
    const principles = payload.principles || [];
    const industries = payload.industry_cases || [];
    const workStyle = payload.work_style || [];
    root.innerHTML = `
      <section class="page-lead">
        <div class="page-lead-copy">
          <span class="eyebrow">${esc(brand.english || "Quant Intelligence")} · PORTFOLIO</span>
          <h2>${esc(brand.name || "量化智研")}：${esc(brand.headline || "")}</h2>
          <p>${esc(brand.summary || "")}</p>
          <p class="lead-note">${esc(payload.job_alignment_note || "")}</p>
        </div>
        <div class="lead-aside">
          <span class="pill ok">${esc(brand.focus || "")}</span>
          <div class="brand-tags">${(brand.tags || []).map((tag) => `<span>${esc(tag)}</span>`).join("")}</div>
          <button class="btn ghost small" data-goto="platform">查看平台架構 →</button>
        </div>
      </section>

      <section class="feature-section">
        <div class="feature-section-head">
          <div><span class="eyebrow">ROLE TRACKS</span><h3>四條職能主線</h3></div>
          <p>對照職缺能力，連到可操作的作品與證據</p>
        </div>
        <div class="track-grid">
          ${tracks.map((track) => `
            <article class="track-card tone-${esc(track.tone || "teal")}">
              <div class="track-head">
                <div><span class="eyebrow">${esc(track.subtitle || "")}</span><h4>${esc(track.title || "")}</h4></div>
                <a class="link-btn" href="${esc(track.href || "#/overview")}">${esc(track.href_label || "查看")} →</a>
              </div>
              <p>${esc(track.summary || "")}</p>
              <div class="feature-chips">${(track.skills || []).map((skill) => `<span>${esc(skill)}</span>`).join("")}</div>
              <dl class="track-facts">
                <div><dt>代表作品</dt><dd>${esc((track.projects || []).join("、"))}</dd></div>
                <div><dt>證據</dt><dd>${esc(track.proof || "")}</dd></div>
              </dl>
            </article>`).join("")}
        </div>
      </section>

      <section class="case-studies">
        <div class="feature-section-head">
          <div><span class="eyebrow">CASE STUDIES</span><h3>三個真實專案</h3></div>
          <p>問題 → 做法 → 可驗證的工程亮點</p>
        </div>
        ${projects.map((project) => `
          <article class="panel case-study tone-${esc(project.tone || "teal")}">
            <div class="case-head">
              <div>
                <span class="eyebrow">${esc(project.kicker || "")}</span>
                <h3>${esc(project.name || "")}</h3>
                <p class="case-role">${esc(project.role || "")}</p>
              </div>
              <span class="pill ok">${esc(project.domain || "")}</span>
            </div>
            <p class="case-summary">${esc(project.summary || "")}</p>
            <div class="case-body">
              <div class="case-column">
                <h4>問題與限制</h4>
                <p>${esc(project.problem || "")}</p>
                <h4>做法</h4>
                <ul class="case-list">${(project.approach || []).map((item) => `<li>${esc(item)}</li>`).join("")}</ul>
              </div>
              <div class="case-column">
                <h4>工程亮點</h4>
                <dl class="case-highlights">
                  ${(project.highlights || []).map((item) => `
                    <div><dt>${esc(item.label || "")}</dt><dd><strong>${esc(item.value || "")}</strong><small>${esc(item.note || "")}</small></dd></div>`).join("")}
                </dl>
              </div>
            </div>
            <div class="case-foot">
              <div class="feature-chips">${(project.stack || []).map((item) => `<span>${esc(item)}</span>`).join("")}</div>
              <div class="case-links">${(project.links || []).map((link) => `<a class="link-btn" href="${esc(link.href || "#/overview")}">${esc(link.label || "查看")} →</a>`).join("")}</div>
            </div>
          </article>`).join("")}
      </section>

      <div class="grid sidebar-main">
        <section class="panel">
          <div class="panel-head"><div><h3>跨越不同產業</h3><p>快速理解陌生領域的方法</p></div><span class="pill">3 個領域</span></div>
          <div class="mini-list">
            ${industries.map((item) => `<div class="mini-item"><span class="qid">${esc(item.domain || "")}</span><span class="qtext"><strong>${esc(item.project || "")}</strong>${esc(item.takeaway || "")}</span></div>`).join("")}
          </div>
        </section>
        <section class="panel">
          <div class="panel-head"><div><h3>工程原則</h3><p>可重現、可驗證、可觀測、可交付</p></div></div>
          <div class="principle-grid">
            ${principles.map((item) => `<div class="principle-item"><strong>${esc(item.title || "")}</strong><p>${esc(item.detail || "")}</p></div>`).join("")}
          </div>
        </section>
      </div>

      <section class="panel panel-spaced">
        <div class="panel-head"><div><h3>工作方式</h3><p>責任、溝通、學習與獨立作業</p></div></div>
        <div class="work-grid">
          ${workStyle.map((item) => `<div class="work-item"><strong>${esc(item.title || "")}</strong><p>${esc(item.detail || "")}</p></div>`).join("")}
        </div>
      </section>`;
  }

  function renderPlatform() {
    const payload = state.platform;
    if (!payload) return;
    const root = pageRoot("platform");
    const brand = payload.brand || {};
    const layers = payload.layers || [];
    const flow = payload.flow || [];
    const bi = payload.bi || {};
    const ai = payload.ai || {};
    const aiMetrics = ai.metrics || {};
    const baseline = aiMetrics.baseline || {};
    const graph = aiMetrics.graph || {};
    const principles = payload.principles || [];
    root.innerHTML = `
      <section class="page-lead">
        <div class="page-lead-copy">
          <span class="eyebrow">${esc(brand.english || "Quant Intelligence")} · PLATFORM</span>
          <h2>從資料源到 Power BI 的端到端平台</h2>
          <p>${esc(brand.summary || "")}</p>
          <p class="lead-note">${esc(payload.note || "")}</p>
        </div>
        <div class="lead-aside">
          <span class="pill ok">6 層架構</span>
          <div class="brand-tags">${(brand.tags || []).map((tag) => `<span>${esc(tag)}</span>`).join("")}</div>
          <button class="btn ghost small" data-goto="portfolio">回到作品集 →</button>
        </div>
      </section>

      <section class="flow-chain" aria-label="端到端資料流">
        ${flow.map((node, index) => `
          ${index ? '<span class="flow-arrow" aria-hidden="true">→</span>' : ""}
          <div class="flow-node tone-${esc(node.tone || "teal")}">
            <strong>${esc(node.label || "")}</strong>
            <small>${esc(node.detail || "")}</small>
          </div>`).join("")}
      </section>

      <div class="grid two platform-summary">
        <a class="panel summary-link" href="${esc(bi.href || "#/bi")}">
          <div class="panel-head"><div><h3>Power BI／BI 交付</h3><p>Star schema · manifest · DAX</p></div><span class="pill ${bi.all_checks_passed ? "ok" : "open"}">${bi.all_checks_passed ? "檢查通過" : "待檢查"}</span></div>
          <div class="summary-metrics">
            <div><span>資料表</span><strong>${esc(bi.tables ?? "—")}</strong><small>${esc(bi.dimensions ?? 0)} 維度＋${esc(bi.facts ?? 0)} 事實</small></div>
            <div><span>總列數</span><strong>${esc(bi.rows != null ? Number(bi.rows).toLocaleString("en-US") : "—")}</strong><small>研究期間 ${esc((bi.period || {}).start || "—")}–${esc((bi.period || {}).end || "—")}</small></div>
            <div><span>契約版本</span><strong>${esc(bi.contract_version || "—")}</strong><small>manifest 可追溯</small></div>
          </div>
          <span class="project-more">查看資料模型與下載 →</span>
        </a>
        <a class="panel summary-link" href="${esc(ai.href || "#/ai-lab")}">
          <div class="panel-head"><div><h3>Graph RAG 評測</h3><p>可重算 baseline vs graph</p></div><span class="pill ok">${esc(ai.queries ?? 0)} 題題庫</span></div>
          <div class="summary-metrics">
            <div><span>Recall@3</span><strong>${num(graph.recall_at_3, 3)}</strong><small>baseline ${num(baseline.recall_at_3, 3)}</small></div>
            <div><span>MRR</span><strong>${num(graph.mrr, 3)}</strong><small>baseline ${num(baseline.mrr, 3)}</small></div>
            <div><span>nDCG@3</span><strong>${num(graph.ndcg_at_3, 3)}</strong><small>baseline ${num(baseline.ndcg_at_3, 3)}</small></div>
          </div>
          <span class="project-more">打開 AI 實驗室 →</span>
        </a>
      </div>

      <section class="feature-section">
        <div class="feature-section-head">
          <div><span class="eyebrow">ARCHITECTURE LAYERS</span><h3>六層架構</h3></div>
          <p>每個元件都連到程式、資料契約或可重算報表</p>
        </div>
        <div class="layer-grid">
          ${layers.map((layer) => `
            <article class="panel layer-card tone-${esc(layer.tone || "teal")}">
              <div class="layer-head">
                <span class="layer-index">${esc(layer.index || "")}</span>
                <div>
                  <span class="eyebrow">${esc(layer.eyebrow || "")}</span>
                  <h3>${esc(layer.title || "")}</h3>
                </div>
              </div>
              <p>${esc(layer.summary || "")}</p>
              <ul class="layer-components">
                ${(layer.components || []).map((component) => `
                  <li>
                    <div><strong>${esc(component.name || "")}</strong><span>${esc(component.detail || "")}</span></div>
                    <span class="pill">${esc(component.tag || "")}</span>
                  </li>`).join("")}
              </ul>
            </article>`).join("")}
        </div>
      </section>

      <section class="panel panel-spaced">
        <div class="panel-head"><div><h3>工程原則</h3><p>架構不是概念圖，而是每天維護的約束</p></div></div>
        <div class="principle-grid">
          ${principles.map((item) => `<div class="principle-item"><strong>${esc(item.title || "")}</strong><p>${esc(item.detail || "")}</p></div>`).join("")}
        </div>
      </section>`;
  }

  function aiSearchResultHtml(result) {
    if (!result) {
      return '<div class="empty"><strong>尚未查詢</strong>選一個範例或輸入問題，看 baseline 與 graph 模式如何排出文件。</div>';
    }
    const matched = (result.matched_entities || []).map((item) => item.name).join("、") || "—";
    const expanded = (result.expanded_entities || []).map((item) => item.name).join("、") || "—";
    return `
      <div class="ai-result-head">
        <span class="pill ${result.mode === "graph" ? "ok" : ""}">${esc(result.mode === "graph" ? "Graph RAG" : "Baseline")}</span>
        <strong>${esc(result.query || "")}</strong>
      </div>
      <div class="ai-result-meta">
        <span>命中實體：${esc(matched)}</span>
        <span>圖形擴展：${esc(expanded)}</span>
      </div>
      <ol class="ai-result-list">
        ${(result.results || []).map((item) => `
          <li>
            <div><strong>${esc(item.title || "")}</strong><span class="mono">${num(item.score, 4)}</span></div>
            <p>${esc(item.excerpt || "")}</p>
          </li>`).join("")}
      </ol>`;
  }

  async function runAiSearch(query, mode) {
    const trimmed = String(query || "").trim();
    if (!trimmed) {
      showToast("請輸入查詢字串", true);
      return;
    }
    const container = $("#ai-search-results");
    if (container) container.innerHTML = '<div class="empty">檢索中…</div>';
    try {
      const result = await api(
        `/api/ai-lab/search?q=${encodeURIComponent(trimmed)}&mode=${encodeURIComponent(mode || "graph")}&k=3`,
      );
      state.aiLabResult = result;
      state.aiLabResultMode = mode || "graph";
      if (container) container.innerHTML = aiSearchResultHtml(result);
    } catch (error) {
      if (container) container.innerHTML = `<div class="empty">檢索失敗：${esc(error.message || error)}</div>`;
      showToast(`檢索失敗：${error.message}`, true);
    }
  }

  function renderAiLab() {
    const payload = state.aiLab;
    if (!payload) return;
    const root = pageRoot("ai-lab");
    const corpus = payload.corpus || {};
    const metrics = payload.metrics || {};
    const baseline = metrics.baseline || {};
    const graph = metrics.graph || {};
    const cases = payload.cases || [];
    const schema = (payload.graph || {}).schema || {};
    const edges = ((payload.graph || {}).edges || []).slice(0, 12);
    const nodes = (payload.graph || {}).nodes || [];
    const mode = state.aiLabResultMode || "graph";
    root.innerHTML = `
      <section class="page-lead">
        <div class="page-lead-copy">
          <span class="eyebrow">GENAI · GRAPH RAG · AGENT</span>
          <h2>可重算的 Graph RAG 沙盒</h2>
          <p>${esc(payload.mode_note || "")}</p>
          <p class="lead-note">把檢索、圖形擴展、grounding 與評測拆開來看：同一份語料、同一組題目，baseline 與 graph 的差異直接由程式算出。</p>
        </div>
        <div class="lead-aside">
          <a class="btn primary small" href="${esc(payload.cypher_download_url || "/api/ai-lab/graph.cypher")}" download>下載 Neo4j Cypher</a>
          <span class="pill">${esc(corpus.nodes ?? 0)} 實體 · ${esc(corpus.chunks ?? 0)} chunks · ${esc(corpus.edges ?? 0)} 關係 · ${esc(corpus.mentions ?? 0)} MENTIONS</span>
          <button class="btn ghost small" data-goto="platform">查看平台架構 →</button>
        </div>
      </section>

      <div class="stat-grid ai-stat-grid">
        <div class="stat-card teal"><div class="stat-label">Recall@3</div><div class="stat-value">${num(graph.recall_at_3, 3)}</div><div class="stat-sub">baseline ${num(baseline.recall_at_3, 3)}</div></div>
        <div class="stat-card blue"><div class="stat-label">MRR</div><div class="stat-value">${num(graph.mrr, 3)}</div><div class="stat-sub">baseline ${num(baseline.mrr, 3)}</div></div>
        <div class="stat-card amber"><div class="stat-label">nDCG@3</div><div class="stat-value">${num(graph.ndcg_at_3, 3)}</div><div class="stat-sub">baseline ${num(baseline.ndcg_at_3, 3)}</div></div>
        <div class="stat-card"><div class="stat-label">示範規模</div><div class="stat-value">${esc(corpus.chunks ?? 0)}<small> chunks</small></div><div class="stat-sub">${esc(corpus.queries ?? 0)} 題 · ${esc((corpus.domains || []).join("／"))}</div></div>
      </div>

      <div class="grid sidebar-main">
        <section class="panel">
          <div class="panel-head"><div><h3>互動檢索</h3><p>輸入問題，比較 baseline 與 graph 模式</p></div><span class="pill">k = 3</span></div>
          <form id="ai-search-form" class="ai-search-form">
            <input id="ai-search-input" type="search" placeholder="例如：Power BI 星型模型有哪些表？" value="${esc(state.aiLabResult?.query || "")}" autocomplete="off" />
            <select id="ai-search-mode" aria-label="檢索模式">
              <option value="graph" ${mode !== "baseline" ? "selected" : ""}>Graph RAG（baseline + 1-hop 擴展）</option>
              <option value="baseline" ${mode === "baseline" ? "selected" : ""}>Baseline（TF-IDF）</option>
            </select>
            <button class="btn primary small" type="submit">檢索</button>
          </form>
          <div class="sample-queries">
            ${(payload.sample_queries || []).map((query) => `<button class="chip-btn" type="button" data-ai-sample="${esc(query)}">${esc(query)}</button>`).join("")}
          </div>
          <div id="ai-search-results" class="ai-search-results">${aiSearchResultHtml(state.aiLabResult)}</div>
        </section>

        <section class="panel">
          <div class="panel-head"><div><h3>Agent 流程與治理</h3><p>工具白名單、人工確認、評測回歸</p></div></div>
          <div class="agent-steps">
            ${(payload.agent_workflow || []).map((item) => `<div class="agent-step"><span class="mono">${esc(item.step || "")}</span><div><strong>${esc(item.title || "")}</strong><p>${esc(item.detail || "")}</p></div></div>`).join("")}
          </div>
          <ul class="governance-list">
            ${(payload.governance || []).map((item) => `<li>${esc(item)}</li>`).join("")}
          </ul>
        </section>
      </div>

      <section class="panel panel-spaced">
        <div class="panel-head"><div><h3>固定題庫與逐題結果</h3><p>相關文件為人工標註；分數由程式計算</p></div><span class="pill">${esc(corpus.queries ?? 0)} 題</span></div>
        <div class="data-table-wrap">
          <table class="data-table">
            <thead><tr><th>題目</th><th>相關文件</th><th>Baseline top-3</th><th>Graph top-3</th><th>R@3 B→G</th></tr></thead>
            <tbody>
              ${cases.map((item) => {
                const b = item.baseline || {};
                const g = item.graph || {};
                return `<tr>
                  <td>${esc(item.query || "")}</td>
                  <td class="mono-cell">${esc((item.expected || []).join(", "))}</td>
                  <td class="mono-cell">${esc((b.top_3 || []).join(" → "))}</td>
                  <td class="mono-cell">${esc((g.top_3 || []).join(" → "))}</td>
                  <td class="mono-cell">${num(b.recall_at_3, 2)} → ${num(g.recall_at_3, 2)}</td>
                </tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>
      </section>

      <div class="grid sidebar-main">
        <section class="panel">
          <div class="panel-head"><div><h3>知識圖譜 schema</h3><p>Neo4j-ready 實體、chunks 與關係</p></div><span class="pill">${nodes.length} 實體 · ${esc(corpus.chunks ?? 0)} chunks</span></div>
          <div class="chip-row">
            <span class="chip-label">Node labels</span>
            ${(schema.node_labels || []).map((label) => `<span class="pill">${esc(label)}</span>`).join("")}
            ${schema.chunk_label ? `<span class="pill">${esc(schema.chunk_label)}</span>` : ""}
          </div>
          <div class="chip-row">
            <span class="chip-label">Relation types</span>
            ${(schema.relation_types || []).map((label) => `<span class="pill">${esc(label)}</span>`).join("")}
            ${schema.chunk_relation ? `<span class="pill">${esc(schema.chunk_relation)}</span>` : ""}
          </div>
          <div class="data-table-wrap">
            <table class="data-table compact">
              <thead><tr><th>來源</th><th>關係</th><th>目標</th></tr></thead>
              <tbody>
                ${edges.map((edge) => `<tr><td>${esc(edge.source_name || "")}</td><td class="mono-cell">${esc(edge.relation || "")}</td><td>${esc(edge.target_name || "")}</td></tr>`).join("")}
              </tbody>
            </table>
          </div>
        </section>
        <section class="panel">
          <div class="panel-head"><div><h3>Cypher 匯出預覽</h3><p>含 Chunk、MENTIONS 與唯一性約束；下載後可在 Neo4j Browser／cypher-shell 執行</p></div><a class="link-btn" href="${esc(payload.cypher_download_url || "/api/ai-lab/graph.cypher")}" download>下載 .cypher →</a></div>
          <pre class="code-block">${esc(payload.cypher_preview || "")}</pre>
        </section>
      </div>`;
  }

  function renderBi() {
    const payload = state.bi;
    if (!payload) return;
    const root = pageRoot("bi");
    const totals = payload.totals || {};
    const tables = payload.tables || [];
    const checks = payload.checks || [];
    const period = payload.period || {};
    const schema = payload.star_schema || {};
    root.innerHTML = `
      <section class="page-lead">
        <div class="page-lead-copy">
          <span class="eyebrow">DATA MART · POWER BI · METRIC LAYER</span>
          <h2>Power BI-ready 星型模型與資料契約</h2>
          <p>把研究資料整理成維度表與事實表，同步產生 manifest（schema、主鍵、列數、checksum 與品質檢查）。Power BI 可用 CSV 直接載入，也可用同一契約透過 PostgreSQL 連接器交付。</p>
          <p class="lead-note">研究期間 ${esc(period.start || "—")}–${esc(period.end || "—")} · 契約 v${esc(payload.contract_version || "—")} · 匯出時間 ${fmtDate(payload.generated_at, true)}</p>
        </div>
        <div class="lead-aside">
          <span class="pill ${payload.all_checks_passed ? "ok" : "failed"}">${payload.all_checks_passed ? "品質檢查通過" : "品質檢查待處理"}</span>
          <button class="btn ghost small" data-goto="platform">查看平台架構 →</button>
        </div>
      </section>

      <div class="stat-grid">
        <div class="stat-card teal"><div class="stat-label">資料表</div><div class="stat-value">${esc(totals.tables ?? "—")}</div><div class="stat-sub">${esc(totals.dimensions ?? 0)} 維度＋${esc(totals.facts ?? 0)} 事實</div></div>
        <div class="stat-card blue"><div class="stat-label">總列數</div><div class="stat-value">${totals.rows != null ? Number(totals.rows).toLocaleString("en-US") : "—"}</div><div class="stat-sub">研究期間 ${esc(period.start || "—")}–${esc(period.end || "—")}</div></div>
        <div class="stat-card amber"><div class="stat-label">品質檢查</div><div class="stat-value">${esc(totals.checks_passed ?? 0)}<small>／${esc(totals.checks ?? 0)}</small></div><div class="stat-sub">主鍵、關聯與日期覆蓋</div></div>
        <div class="stat-card"><div class="stat-label">契約版本</div><div class="stat-value">v${esc(payload.contract_version || "—")}</div><div class="stat-sub">manifest.json 可追溯</div></div>
      </div>

      <div class="grid sidebar-main">
        <section class="panel">
          <div class="panel-head"><div><h3>Power BI 載入步驟</h3><p>從 CSV 到關聯與 DAX</p></div><span class="pill">5 steps</span></div>
          <div class="agent-steps">
            ${(payload.load_steps || []).map((item) => `<div class="agent-step"><span class="mono">${esc(item.step || "")}</span><div><strong>${esc(item.title || "")}</strong><p>${esc(item.detail || "")}</p></div></div>`).join("")}
          </div>
          <div class="relationship-box">
            <span class="chip-label">Relationships</span>
            ${(schema.relationships || []).map((item) => `<code>${esc(item.from || "")} → ${esc(item.to || "")}</code>`).join("")}
          </div>
        </section>
        <section class="panel">
          <div class="panel-head"><div><h3>連接方式</h3><p>依場景選擇 CSV／PostgreSQL／Parquet</p></div></div>
          <ul class="connection-list">
            ${(payload.connection_options || []).map((item) => `<li><div><strong>${esc(item.name || "")}</strong><p>${esc(item.detail || "")}</p></div><span class="pill">${esc(item.tag || "")}</span></li>`).join("")}
          </ul>
          <ul class="governance-list">${(payload.notes || []).map((note) => `<li>${esc(note)}</li>`).join("")}</ul>
        </section>
      </div>

      <section class="feature-section">
        <div class="feature-section-head"><div><span class="eyebrow">STAR SCHEMA</span><h3>資料表與預覽</h3></div><p>點「下載 CSV」取得完整表；預覽為前 5 列</p></div>
        <div class="bi-table-grid">
          ${tables.map((table) => `
            <article class="panel bi-table-card">
              <div class="panel-head">
                <div>
                  <span class="eyebrow">${esc(table.kind === "dimension" ? "DIMENSION" : "FACT")} · ${Number(table.row_count || 0).toLocaleString("en-US")} rows</span>
                  <h3>${esc(table.name || "")}</h3>
                  <p>${esc(table.description || "")}</p>
                </div>
                <a class="btn ghost small" href="${esc(table.download_url || "#")}" download>下載 CSV</a>
              </div>
              <dl class="bi-meta">
                <div><dt>Grain</dt><dd>${esc(table.grain || "—")}</dd></div>
                <div><dt>Primary key</dt><dd>${esc(table.primary_key || "—")}</dd></div>
                <div><dt>Source</dt><dd>${esc(table.source || "—")}</dd></div>
                <div><dt>Checksum</dt><dd class="mono">${esc((table.checksum_sha256 || "").slice(0, 16))}…</dd></div>
              </dl>
              <div class="data-table-wrap">
                <table class="data-table compact">
                  <thead><tr>${(table.columns || []).map((column) => `<th>${esc(column.name || "")}</th>`).join("")}</tr></thead>
                  <tbody>
                    ${(table.preview || []).map((row) => `<tr>${(table.columns || []).map((column) => `<td>${row[column.name] === null || row[column.name] === undefined ? "—" : esc(row[column.name])}</td>`).join("")}</tr>`).join("")}
                  </tbody>
                </table>
              </div>
            </article>`).join("")}
        </div>
      </section>

      <div class="grid sidebar-main">
        <section class="panel">
          <div class="panel-head"><div><h3>DAX 範例量值</h3><p>可在 Power BI Desktop 直接建立</p></div></div>
          <div class="dax-list">
            ${(payload.dax_measures || []).map((item) => `
              <div class="dax-item">
                <div><strong>${esc(item.name || "")}</strong><span>${esc(item.description || "")}</span></div>
                <pre class="code-block">${esc(item.expression || "")}</pre>
              </div>`).join("")}
          </div>
        </section>
        <section class="panel">
          <div class="panel-head"><div><h3>品質檢查</h3><p>manifest 內的 checks</p></div><span class="pill ${payload.all_checks_passed ? "ok" : "failed"}">${esc(totals.checks_passed ?? 0)}／${esc(totals.checks ?? 0)}</span></div>
          <div class="mini-list">
            ${checks.map((check) => `
              <div class="mini-item">
                <span class="qid">${check.passed ? "PASS" : "FAIL"}</span>
                <span class="qtext"><strong>${esc(check.table || "")} · ${esc(check.check || "")}</strong>${esc(check.detail || "")}</span>
                ${badge(check.passed ? "ok" : "failed", check.passed ? "通過" : "未通過")}
              </div>`).join("")}
          </div>
        </section>
      </div>`;
  }

  function metricCard(label, value, sub, tone = "") {
    return `<div class="metric-card ${tone}"><span>${esc(label)}</span><strong>${value}</strong><small>${esc(sub)}</small></div>`;
  }

  function renderResearch() {
    const root = pageRoot("research");
    const payload = state.research;
    if (!payload) return;
    if (!payload.available) {
      root.innerHTML = `
        <section class="research-hero">
          <span class="stage-badge">REPORT PENDING</span>
          <h2>研究報告尚未產生</h2>
          <p>${esc(payload.message || "請先執行資料管線與主版本檢定。")}</p>
          <div class="hero-actions">
            <button class="btn primary" data-goto="actions">前往操作台</button>
            <button class="btn ghost" data-goto="docs">查看 SPEC</button>
          </div>
        </section>`;
      return;
    }
    const summary = payload.summary;
    const h = summary.headline || {};
    const pilot = summary.pilot || {};
    const version = payload.version || state.researchVersion || "pilot_v0";
    const base = `/reports/${encodeURIComponent(version)}`;
    const versions = payload.versions || [];
    const figures = summary.figures || [];
    const caseFigures = (summary.cases || []).map((item) => ({
      key: item.label,
      title: `${item.winner ? "勝" : "敗"}：${item.stock_id} ${item.name}`,
      path: item.chart,
    }));
    const allFigures = [...figures, ...caseFigures];
    const tableNames = [
      "performance",
      "quintiles",
      "ic",
      "fama_macbeth",
      "environments",
      "robustness",
      "capacity",
      "monthly_portfolios",
    ];
    if (summary.multiple_testing) tableNames.push("multiple_testing");
    if (summary.concentration) {
      tableNames.push("concentration_stocks", "concentration_industries");
    }
    const reportHtml = String(payload.report_html || "").replace(/<img[^>]*>/g, "");
    const qualityHtml = payload.data_quality_html || "";

    root.innerHTML = `
      ${payload.frozen ? `<div class="config-banner"><span style="font-size:16px">◈</span><div><strong>此版本已凍結（${esc(version)}）。</strong> 報告忠實保留產生時的內容；${version === "pilot_v0" ? "pilot_v0 仍是固定 20 日持有與樣本等權基準。" : "請以版本選擇器比較其他方法版本。"}</div></div>` : ""}
      <section class="research-hero">
        <span class="stage-badge done">PILOT REPORT · ${esc(pilot.universe)} STOCKS · ${esc(version)}</span>
        <h2>營收驚喜 × 法人籌碼：<br>扣成本後還剩下什麼？</h2>
        <p>這是可重現的 pilot：固定 ${esc(pilot.universe)} 檔樣本（含歷史下市股）、2013–2024、保守公告日、ADV 分級成本。
        結果用來驗證研究管線與揭露限制，不取代完整上市櫃宇宙的最終結論。</p>
        <div class="research-meta">
          <span class="pill">${esc(pilot.data_source || "FinMind")}</span>
          <span class="pill">${esc(pilot.entry_rule || "conservative")}</span>
          <span class="pill">AUM ${num((pilot.portfolio_value_twd || 0) / 1e6, 0)}M</span>
          <span class="pill">${esc(pilot.current)} 現行 + ${esc(pilot.delisted)} 下市</span>
          <span class="pill default">selected sample · 非全市場</span>
          <span class="pill default">${esc(fmtDate(summary.generated_at, true))}</span>
          <label class="version-select">結果版本
            <select id="research-version">
              ${versions.map((item) => `<option value="${esc(item.version)}" ${item.version === version ? "selected" : ""}>${esc(item.version)}${item.frozen ? " · frozen" : ""}</option>`).join("")}
            </select>
          </label>
        </div>
        <div class="highlight-row">
          <div class="highlight"><span>Q5 純多淨年化</span><strong class="${(h.q5_net_ann || 0) >= 0 ? "pos" : "neg"}">${pct(h.q5_net_ann, 1, true)}</strong></div>
          <div class="highlight"><span>Q5 alpha vs TAIEX（t）</span><strong class="amber">${pct(h.q5_alpha_ann, 1, true)} <small style="font-size:10px;color:var(--muted)">(${num(h.q5_alpha_t, 2, true)})</small></strong></div>
          <div class="highlight"><span>多空 50/50 淨年化</span><strong class="${(h.long_short_net_ann || 0) >= 0 ? "pos" : "neg"}">${pct(h.long_short_net_ann, 1, true)}</strong></div>
        </div>
        <div class="hero-actions">
          <a class="btn primary" href="${base}/research_report.md" target="_blank" rel="noreferrer">下載 Markdown</a>
          <a class="btn ghost" href="${base}/research_summary.json" target="_blank" rel="noreferrer">下載 Summary JSON</a>
        </div>
        <div class="research-meta" style="margin-top:12px">
          ${tableNames.map((name) => `<a class="pill" href="${base}/tables/${name}.csv" target="_blank" rel="noreferrer">${name}.csv ↗</a>`).join("")}
        </div>
      </section>

      <section class="panel report-builder" id="report-builder" style="margin-top:14px">
        <div class="panel-head">
          <div><h3>個股研究報告產生器</h3><p>選擇標的與章節，匯出 PDF／Markdown／Excel／Word／HTML／PowerPoint／JSON；免責聲明固定附上。</p></div>
          <span class="mono">CUSTOM STOCK REPORT</span>
        </div>
        <div class="report-builder-grid">
          <div class="report-builder-main">
            <div class="report-field">
              <label class="report-label" for="report-stock-search">標的</label>
              <div class="report-stock-picker">
                <input id="report-stock-search" type="search" autocomplete="off" placeholder="輸入代號、名稱或產業，例如 2330、台積電" />
                <div id="report-stock-results" class="stock-tv-results" hidden></div>
              </div>
              <div id="report-stock-selected" class="report-stock-selected"><span class="faint">載入中…</span></div>
            </div>
            <div class="report-field">
              <label class="report-label" for="report-title">報告標題（選填）</label>
              <input id="report-title" type="text" maxlength="120" placeholder="留空則使用「代號 名稱 個股研究報告」" />
            </div>
            <div class="report-field">
              <div class="report-field-head">
                <span class="report-label">章節</span>
                <span class="faint" id="report-section-count"></span>
              </div>
              <div class="report-preset-row" id="report-presets"></div>
              <div class="report-section-groups" id="report-sections"><div class="empty">載入章節清單…</div></div>
            </div>
          </div>
          <aside class="report-builder-side">
            <div class="report-side-block">
              <span class="report-label">匯出格式</span>
              <div class="report-format-row" id="report-formats"></div>
              <button class="btn ghost" id="report-preview" type="button" disabled>預覽報告</button>
              <button class="btn primary" id="report-generate" type="button" disabled>產生報告</button>
              <p class="faint report-status" id="report-status">選擇標的與章節後，可先預覽 HTML 或直接匯出。</p>
            </div>
            <div class="report-side-note">
              <strong>使用限制</strong>
              <ul>
                <li>不含單檔 Sharpe、單檔策略年化或回測曲線。</li>
                <li>策略章節為 pilot 宇宙等權組合排名，不是本檔績效。</li>
                <li>2025–2026 只作描述性顯示，不進入研究驗證。</li>
                <li>產業鏈位置無授權對照表，以同產業替代並標示。</li>
              </ul>
            </div>
          </aside>
        </div>
      </section>

      <section class="panel report-builder" id="report-diff-panel" style="margin-top:14px">
        <div class="panel-head">
          <div><h3>報告版本比較</h3><p>選擇兩個已凍結的報告 bundle，比較方法、資料與指標變化；只比 JSON，不比 PDF 排版。</p></div>
          <span class="mono">REPORT DIFF</span>
        </div>
        <div class="report-builder-grid">
          <div class="report-builder-main">
            <div class="report-diff-grid">
              <div class="report-field">
                <label class="report-label" for="report-diff-old">舊版本</label>
                <select id="report-diff-old"><option value="">載入中…</option></select>
              </div>
              <div class="report-field">
                <label class="report-label" for="report-diff-new">新版本</label>
                <select id="report-diff-new"><option value="">載入中…</option></select>
              </div>
              <button class="btn primary" id="report-diff-run" type="button">比較</button>
            </div>
            <div id="report-diff-result" class="report-diff-result faint">選擇兩個版本後按比較。</div>
          </div>
        </div>
      </section>

      <div class="metric-grid">
        ${metricCard("多空淨年化", pct(h.long_short_net_ann, 1, true), "50/50，扣成本", (h.long_short_net_ann || 0) >= 0 ? "pos" : "neg")}
        ${metricCard("多空 Sharpe", num(h.long_short_sharpe, 2, true), `${h.n_months || 0} 個月`, (h.long_short_sharpe || 0) >= 0 ? "pos" : "neg")}
        ${metricCard("最大回撤", pct(h.long_short_max_dd, 1), "多空淨 50/50", "neg")}
        ${metricCard("Q5 超額年化", pct(h.q5_excess_taiex_ann, 1, true), "相對 TAIEX；樣本等權另計", (h.q5_excess_taiex_ann || 0) >= 0 ? "pos" : "neg")}
        ${metricCard("IC / ICIR", `${num(h.ic_mean, 3, true)}`, `ICIR ${num(h.icir, 2, true)}`, (h.ic_mean || 0) >= 0 ? "pos" : "neg")}
        ${metricCard("樣本外 Sharpe", num(h.out_sample_sharpe, 2, true), "2020–2024", (h.out_sample_sharpe || 0) >= 0 ? "pos" : "neg")}
      </div>

      ${figureGrid(allFigures, base)}

      <section class="panel" style="margin-top:14px">
        <div class="panel-head">
          <div><h3>完整報告</h3><p>方法、表格、穩健性、限制與個股覆盤</p></div>
          <button class="btn ghost small" data-toggle-report>展開 / 收起</button>
        </div>
        <div class="prose" id="report-prose">${reportHtml}</div>
      </section>

      <details class="raw-block">
        <summary>資料品質報告</summary>
        <div class="prose" style="padding:0 16px 18px">${qualityHtml}</div>
      </details>
    `;
    loadReportBuilder();
    loadReportDiff();
  }

  function figureGrid(figures, base) {
    if (!figures.length) return "";
    return `<div class="report-figures">
      ${figures.map((figure, index) => `
        <figure class="figure-card ${["performance", "double_sort"].includes(figure.key) ? "wide" : ""}">
          <img src="${base}/${esc(figure.path)}" alt="${esc(figure.title)}" loading="lazy" />
          <figcaption>${esc(figure.title)}</figcaption>
        </figure>`).join("")}
    </div>`;
  }

  const REASON_LABELS = {
    industry_top2: "產業市值前二",
    mktcap_top30: "市值前 30",
    random_mid: "中型股隨機",
    delisted: "下市樣本",
  };

  const REPORT_MARKET_LABELS = { twse: "上市", tpex: "上櫃", rotc: "興櫃" };
  const REPORT_CATEGORY_ORDER = ["摘要與公司", "市場與量化", "財務與基本面", "籌碼", "事件與展望", "附錄"];
  let reportSearchSequence = 0;

  async function loadReportDiff() {
    const oldSelect = $("#report-diff-old");
    const newSelect = $("#report-diff-new");
    const result = $("#report-diff-result");
    const button = $("#report-diff-run");
    if (!oldSelect || !newSelect || !result) return;
    try {
      if (!state.reportBundles) {
        state.reportBundles = await api("/api/stocks/reports/bundles");
      }
      const items = [...(state.reportBundles.items || [])].sort((a, b) =>
        String(a.generated_at || "").localeCompare(String(b.generated_at || ""))
      );
      const options = items.map((item) =>
        `<option value="${esc(item.id)}">${esc(item.stock_id)} ${esc(item.name || "")} · ${esc(item.generated_at || "")} · ${esc(item.version || "")}</option>`
      ).join("");
      oldSelect.innerHTML = options || '<option value="">尚無凍結報告</option>';
      newSelect.innerHTML = options || '<option value="">尚無凍結報告</option>';
      if (items.length) {
        oldSelect.value = items[0].id;
        newSelect.value = items[items.length - 1].id;
      }
      if (button && button.dataset.bound !== "1") {
        button.dataset.bound = "1";
        button.addEventListener("click", runReportDiff);
      }
    } catch (error) {
      result.textContent = error.message;
    }
  }

  async function runReportDiff() {
    const oldId = $("#report-diff-old")?.value;
    const newId = $("#report-diff-new")?.value;
    const result = $("#report-diff-result");
    if (!result || !oldId || !newId) return;
    result.classList.remove("faint");
    result.textContent = "比較中…";
    try {
      const payload = await api(
        `/api/stocks/reports/diff?old=${encodeURIComponent(oldId)}&new=${encodeURIComponent(newId)}`
      );
      renderReportDiff(payload);
    } catch (error) {
      result.textContent = error.message;
    }
  }

  function renderReportDiff(payload) {
    const result = $("#report-diff-result");
    if (!result) return;
    const changes = (payload.diff || {}).changes || [];
    if (!changes.length) {
      result.innerHTML = "<p>沒有語意差異。</p>";
      return;
    }
    const formatValue = (value) => {
      const text = value && typeof value === "object" ? JSON.stringify(value) : String(value ?? "—");
      return text.length > 160 ? `${text.slice(0, 157)}…` : text;
    };
    const kinds = { method: "方法", data: "資料", metric: "指標" };
    const rows = changes.map((item) => `
      <tr>
        <td><span class="report-diff-kind ${esc(item.kind)}">${esc(kinds[item.kind] || item.kind)}</span></td>
        <td>${esc(item.label || "—")}</td>
        <td>${esc(formatValue(item.old))}</td>
        <td>${esc(formatValue(item.new))}</td>
      </tr>`).join("");
    result.innerHTML = `
      <p>舊 <code>${esc(payload.old)}</code> → 新 <code>${esc(payload.new)}</code>；共 ${changes.length} 項。</p>
      <table><thead><tr><th>類型</th><th>項目</th><th>舊</th><th>新</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  async function loadReportBuilder() {
    const sectionRoot = $("#report-sections");
    if (!sectionRoot) return;
    try {
      if (!state.reportOptions) {
        state.reportOptions = await api("/api/stocks/report/options");
      }
      if (!state.reportSections) {
        state.reportSections = [...(state.reportOptions.defaults || [])];
      }
      paintReportOptions();
      if (sectionRoot.dataset.bound !== "1") {
        bindReportBuilder();
        sectionRoot.dataset.bound = "1";
      }
      if (state.reportStock) {
        paintReportStock();
      } else {
        await selectReportStock(state.stockCode || "2330");
      }
      updateReportButton();
    } catch (error) {
      if ($("#report-sections")) {
        $("#report-sections").innerHTML = `<div class="empty">${esc(error.message)}</div>`;
      }
    }
  }

  function paintReportOptions() {
    const options = state.reportOptions;
    if (!options) return;
    const selected = new Set(state.reportSections || []);
    const presets = [
      `<button type="button" class="report-preset" data-report-preset="all">全部章節</button>`,
      ...(options.presets || []).map((item) => `<button type="button" class="report-preset" data-report-preset="${esc(item.key)}">${esc(item.label)}</button>`),
      `<button type="button" class="report-preset" data-report-preset="minimal">僅必要</button>`,
    ];
    const presetRoot = $("#report-presets");
    if (presetRoot) presetRoot.innerHTML = presets.join("");

    const groups = new Map();
    (options.sections || []).forEach((item) => {
      const category = String(item.category || "其他");
      if (!groups.has(category)) groups.set(category, []);
      groups.get(category).push(item);
    });
    const ordered = [...groups.entries()].sort((left, right) => {
      const leftIndex = REPORT_CATEGORY_ORDER.indexOf(left[0]);
      const rightIndex = REPORT_CATEGORY_ORDER.indexOf(right[0]);
      return (leftIndex < 0 ? 99 : leftIndex) - (rightIndex < 0 ? 99 : rightIndex);
    });
    const sectionRoot = $("#report-sections");
    if (sectionRoot) {
      sectionRoot.innerHTML = ordered.map(([category, items]) => `
        <div class="report-section-group">
          <div class="report-section-group-head"><span>${esc(category)}</span><small>${items.length} 章</small></div>
          <div class="report-section-list">
            ${items.map((item) => {
              const checked = item.required || selected.has(item.id);
              return `<label class="report-section-item ${item.required ? "required" : ""}" title="${esc(item.description || "")}">
                <input type="checkbox" value="${esc(item.id)}" ${checked ? "checked" : ""} ${item.required ? "disabled" : ""} />
                <span><strong>${esc(item.title)}</strong><small>${esc(item.description || "")}</small></span>
              </label>`;
            }).join("")}
          </div>
        </div>`).join("");
    }

    const formatRoot = $("#report-formats");
    if (formatRoot) {
      formatRoot.innerHTML = (options.formats || []).map((item) => `
        <label class="report-format ${state.reportFormat === item.key ? "active" : ""}">
          <input type="radio" name="report-format" value="${esc(item.key)}" ${state.reportFormat === item.key ? "checked" : ""} />
          <span>${esc(item.label)}</span>
          <small>.${esc(item.extension)}</small>
        </label>`).join("");
    }
    const titleInput = $("#report-title");
    if (titleInput && state.reportTitle) titleInput.value = state.reportTitle;
    updateReportSectionCount();
  }

  function updateReportSectionCount() {
    const options = state.reportOptions;
    if (!options) return;
    const selected = new Set(state.reportSections || []);
    const count = (options.sections || []).filter((item) => item.required || selected.has(item.id)).length;
    const label = $("#report-section-count");
    if (label) label.textContent = `${count} / ${(options.sections || []).length} 章`;
  }

  function bindReportBuilder() {
    const sectionRoot = $("#report-sections");
    if (sectionRoot) {
      sectionRoot.addEventListener("change", (event) => {
        if (!event.target.matches("input[type='checkbox']")) return;
        state.reportSections = $$("#report-sections input[type='checkbox']:checked").map((item) => item.value);
        updateReportSectionCount();
        updateReportButton();
      });
    }
    const presetRoot = $("#report-presets");
    if (presetRoot) {
      presetRoot.addEventListener("click", (event) => {
        const button = event.target.closest("[data-report-preset]");
        if (!button) return;
        applyReportPreset(button.dataset.reportPreset);
      });
    }
    const formatRoot = $("#report-formats");
    if (formatRoot) {
      formatRoot.addEventListener("change", (event) => {
        if (event.target.name !== "report-format") return;
        state.reportFormat = event.target.value;
        $$("#report-formats .report-format").forEach((label) => {
          label.classList.toggle("active", label.querySelector("input").checked);
        });
      });
    }
    const titleInput = $("#report-title");
    if (titleInput) {
      titleInput.addEventListener("input", (event) => {
        state.reportTitle = event.target.value;
      });
    }
    const preview = $("#report-preview");
    if (preview) preview.addEventListener("click", previewStockReport);
    const generate = $("#report-generate");
    if (generate) generate.addEventListener("click", downloadStockReport);
    bindReportStockSearch();
  }

  function applyReportPreset(key) {
    const options = state.reportOptions;
    if (!options) return;
    let ids = [];
    if (key === "all") {
      ids = (options.sections || []).map((item) => item.id);
    } else if (key === "minimal") {
      ids = (options.sections || []).filter((item) => item.required).map((item) => item.id);
    } else {
      const preset = (options.presets || []).find((item) => item.key === key);
      ids = preset ? [...preset.sections] : [];
    }
    const required = (options.sections || []).filter((item) => item.required).map((item) => item.id);
    state.reportSections = [...new Set([...ids, ...required])];
    paintReportOptions();
    updateReportButton();
  }

  function bindReportStockSearch() {
    const input = $("#report-stock-search");
    const results = $("#report-stock-results");
    if (!input || !results) return;
    input.addEventListener("input", () => {
      const query = input.value.trim();
      clearTimeout(state.reportSearchTimer);
      if (!query) {
        results.hidden = true;
        return;
      }
      state.reportSearchTimer = setTimeout(async () => {
        const sequence = ++reportSearchSequence;
        try {
          const payload = await api(`/api/stocks/search?q=${encodeURIComponent(query)}&limit=8`);
          if (sequence !== reportSearchSequence) return;
          results.innerHTML = (payload.items || []).map((item) => `
            <button type="button" data-report-stock="${esc(item.stock_id)}">
              <strong>${esc(item.stock_id)} ${esc(item.name || "")}</strong>
              <span>${esc(item.industry || "未分類")} · ${item.group === "delisted" ? "下市" : "現行"}</span>
            </button>`).join("") || '<div class="empty">沒有符合的股票</div>';
          results.hidden = false;
        } catch (error) {
          if (sequence !== reportSearchSequence) return;
          results.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
          results.hidden = false;
        }
      }, 220);
    });
    results.addEventListener("click", (event) => {
      const button = event.target.closest("[data-report-stock]");
      if (!button) return;
      results.hidden = true;
      input.value = "";
      selectReportStock(button.dataset.reportStock);
    });
  }

  async function selectReportStock(code) {
    const root = $("#report-stock-selected");
    if (root) root.innerHTML = '<span class="faint">載入標的資料…</span>';
    try {
      const profile = await api(`/api/stocks/${encodeURIComponent(code)}/profile`);
      state.reportStock = {
        stock_id: profile.stock_id,
        name: profile.name,
        industry: profile.industry,
        market: profile.market,
        group: profile.group,
      };
    } catch (error) {
      if (root) root.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
      showToast(`無法載入標的：${error.message}`, true);
      state.reportStock = null;
      updateReportButton();
      return;
    }
    paintReportStock();
    updateReportButton();
  }

  function paintReportStock() {
    const root = $("#report-stock-selected");
    if (!root) return;
    const stock = state.reportStock;
    if (!stock) {
      root.innerHTML = '<span class="faint">尚未選擇標的</span>';
      return;
    }
    const market = REPORT_MARKET_LABELS[String(stock.market || "").toLowerCase()] || stock.market || "—";
    root.innerHTML = `
      <div class="report-stock-card">
        <div><strong>${esc(stock.stock_id)} ${esc(stock.name || "")}</strong><span>${esc(stock.industry || "未分類")} · ${esc(market)} · ${stock.group === "delisted" ? "下市" : "現行"}</span></div>
        <span class="pill ok">已選擇</span>
      </div>`;
  }

  function updateReportButton() {
    const buttons = [$("#report-preview"), $("#report-generate")].filter(Boolean);
    if (!buttons.length || state.reportBusy) return;
    const disabled = !state.reportStock || !(state.reportSections || []).length;
    buttons.forEach((button) => {
      button.disabled = disabled;
    });
  }

  function reportFilenameFromDisposition(disposition, code, format) {
    const encoded = /filename\*=UTF-8''([^;]+)/i.exec(disposition || "");
    if (encoded) {
      try {
        return decodeURIComponent(encoded[1]);
      } catch (_) {
        /* fall through */
      }
    }
    const plain = /filename="?([^";]+)"?/i.exec(disposition || "");
    if (plain) return plain[1];
    return `stock_${code}_report.${format}`;
  }

  async function previewStockReport() {
    if (state.reportBusy || !state.reportStock) return;
    const sections = $$("#report-sections input[type='checkbox']:checked").map((item) => item.value);
    if (!sections.length) {
      showToast("請至少選擇一個章節", true);
      return;
    }
    const previewWindow = window.open("", "_blank");
    if (!previewWindow) {
      showToast("瀏覽器阻擋了預覽視窗，請允許彈出視窗後再試", true);
      return;
    }
    previewWindow.document.write('<p style="font-family:sans-serif;padding:24px;color:#475569">正在產生 HTML 預覽…</p>');
    const code = state.reportStock.stock_id;
    const title = ($("#report-title")?.value || "").trim();
    const previewButton = $("#report-preview");
    const generateButton = $("#report-generate");
    const status = $("#report-status");
    state.reportBusy = true;
    if (previewButton) {
      previewButton.disabled = true;
      previewButton.textContent = "預覽中…";
    }
    if (generateButton) generateButton.disabled = true;
    if (status) status.textContent = "正在組裝 HTML 預覽與圖表；不會建立下載檔案。";
    try {
      const response = await fetch(`/api/stocks/${encodeURIComponent(code)}/report/preview`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sections, title: title || null }),
      });
      if (response.status === 401) {
        previewWindow.close();
        const next = `${window.location.pathname}${window.location.hash || ""}`;
        window.location.href = `/login?next=${encodeURIComponent(next)}`;
        throw new Error("需要管理者登入");
      }
      if (!response.ok) {
        let detail = `HTTP ${response.status}`;
        try {
          const payload = await response.json();
          if (payload?.detail) detail = payload.detail;
        } catch (_) {
          /* keep status text */
        }
        throw new Error(detail);
      }
      const html = await response.text();
      if (previewWindow.closed) {
        if (status) status.textContent = "預覽已產生，但預覽視窗已關閉。";
        showToast("預覽視窗已關閉");
        return;
      }
      const blob = new Blob([html], { type: "text/html;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      previewWindow.location.replace(url);
      setTimeout(() => URL.revokeObjectURL(url), 120000);
      previewWindow.focus();
      if (status) status.textContent = "已在新的分頁開啟 HTML 預覽；可列印或另存 PDF。";
      showToast("HTML 預覽已開啟");
    } catch (error) {
      if (!previewWindow.closed) previewWindow.close();
      if (status) status.textContent = `預覽失敗：${error.message}`;
      showToast(`預覽失敗：${error.message}`, true);
    } finally {
      state.reportBusy = false;
      if (previewButton) previewButton.textContent = "預覽報告";
      updateReportButton();
    }
  }

  async function downloadStockReport() {
    if (state.reportBusy || !state.reportStock) return;
    const sections = $$("#report-sections input[type='checkbox']:checked").map((item) => item.value);
    if (!sections.length) {
      showToast("請至少選擇一個章節", true);
      return;
    }
    const code = state.reportStock.stock_id;
    const format = state.reportFormat || "pdf";
    const title = ($("#report-title")?.value || "").trim();
    const button = $("#report-generate");
    const previewButton = $("#report-preview");
    const status = $("#report-status");
    state.reportBusy = true;
    if (button) {
      button.disabled = true;
      button.textContent = "產生中…";
    }
    if (previewButton) previewButton.disabled = true;
    if (status) status.textContent = "正在組裝資料與圖表；含圖表時第一次約需 5–10 秒。";
    try {
      const response = await fetch(`/api/stocks/${encodeURIComponent(code)}/report`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sections, format, title: title || null }),
      });
      if (response.status === 401) {
        const next = `${window.location.pathname}${window.location.hash || ""}`;
        window.location.href = `/login?next=${encodeURIComponent(next)}`;
        throw new Error("需要管理者登入");
      }
      if (!response.ok) {
        let detail = `HTTP ${response.status}`;
        try {
          const payload = await response.json();
          if (payload?.detail) detail = payload.detail;
        } catch (_) {
          /* keep status text */
        }
        throw new Error(detail);
      }
      const blob = await response.blob();
      const filename = reportFilenameFromDisposition(response.headers.get("Content-Disposition"), code, format);
      const link = document.createElement("a");
      const url = URL.createObjectURL(blob);
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      if (status) status.textContent = `已產生 ${filename}（${fmtBytes(blob.size)}）`;
      showToast("報告已產生，開始下載");
    } catch (error) {
      if (status) status.textContent = `產生失敗：${error.message}`;
      showToast(`報告產生失敗：${error.message}`, true);
    } finally {
      state.reportBusy = false;
      if (button) button.textContent = "產生報告";
      updateReportButton();
    }
  }

  async function renderStock() {
    const root = pageRoot("stock");
    root.innerHTML = `
      <section class="stock-tv-shell">
        <div class="stock-tv-searchbar">
          <div class="stock-tv-search">
            <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>
            <input id="stock-tv-search" type="search" autocomplete="off" placeholder="搜尋代號、名稱、產業…" />
            <div id="stock-tv-results" class="stock-tv-results" hidden></div>
          </div>
          <div class="stock-tv-chips">
            <button type="button" data-stock-pick="2330">2330 台積電</button>
            <button type="button" data-stock-pick="2615">2615 萬海</button>
            <button type="button" data-stock-pick="3443">3443 創意</button>
          </div>
        </div>
        <div id="stock-tv-summary" class="stock-tv-summary"></div>
        <div class="stock-tv-frame-wrap">
          <iframe id="stock-tv-frame" class="stock-tv-frame" title="個股分析" loading="lazy"></iframe>
        </div>
        <p class="faint stock-tv-note">本頁為描述性分析，不構成投資建議；價格為歷史還原價，非即時行情。</p>
      </section>`;

    const search = $("#stock-tv-search");
    search.addEventListener("input", async () => {
      const query = search.value.trim();
      if (!query) {
        $("#stock-tv-results").hidden = true;
        return;
      }
      try {
        const payload = await api(`/api/stocks/search?q=${encodeURIComponent(query)}&limit=8`);
        const results = $("#stock-tv-results");
        results.innerHTML = (payload.items || []).map((item) => `
          <button type="button" data-stock-pick="${esc(item.stock_id)}">
            <strong>${esc(item.stock_id)} ${esc(item.name || "")}</strong>
            <span>${esc(item.industry || "")} · ${item.group === "delisted" ? "下市" : "現行"}</span>
          </button>`).join("") || '<div class="empty">沒有符合的股票</div>';
        results.hidden = false;
      } catch (error) {
        $("#stock-tv-results").innerHTML = `<div class="empty">${esc(error.message)}</div>`;
        $("#stock-tv-results").hidden = false;
      }
    });
    root.addEventListener("click", (event) => {
      const pick = event.target.closest("[data-stock-pick]");
      if (!pick) return;
      state.stockCode = pick.dataset.stockPick;
      $("#stock-tv-results").hidden = true;
      $("#stock-tv-search").value = "";
      loadStockPage(state.stockCode);
    });
    await loadStockPage(state.stockCode);
  }

  async function loadStockPage(code) {
    const summary = $("#stock-tv-summary");
    summary.innerHTML = '<div class="empty">載入中…</div>';
    try {
      const [profile, prices] = await Promise.all([
        api(`/api/stocks/${encodeURIComponent(code)}/profile`),
        api(`/api/stocks/${encodeURIComponent(code)}/ohlcv?limit=2`),
      ]);
      state.stockProfile = profile;
      state.stockQuote = prices.rows?.at(-1) || null;
      const rows = prices.rows || [];
      const last = rows.at(-1);
      const prev = rows.at(-2);
      const change = last && prev ? Number(last.close) - Number(prev.close) : null;
      const changePct = last && prev && Number(prev.close) ? change / Number(prev.close) : null;
      const positive = change !== null && change >= 0;
      summary.innerHTML = `
        <div class="stock-tv-id">
          <div class="stock-tv-badge">${esc(profile.stock_id)}</div>
          <div>
            <h2>${esc(profile.name || profile.stock_id)}</h2>
            <p>${esc(profile.industry || "—")} · ${profile.group === "delisted" ? "下市" : "現行"} ·
              上市 ${esc(profile.official_listing_date || "未知（待官方來源）")}
              ${profile.delisting_date ? ` · 下市 ${esc(profile.delisting_date)}` : ""}</p>
          </div>
        </div>
        <div class="stock-tv-quote">
          <strong>${last ? num(last.close, 2) : "—"}</strong>
          <span class="${positive ? "pos" : "neg"}">${change === null ? "—" : `${num(change, 2, true)}（${pct(changePct, 2, true)}）`}</span>
          <small>資料至 ${esc(profile.coverage.price_end || "—")} · 還原價 · 非即時</small>
        </div>
        <a class="btn ghost small" href="/stocks/${encodeURIComponent(profile.stock_id)}" target="_blank" rel="noreferrer">開啟完整頁面 ↗</a>`;
      const frame = $("#stock-tv-frame");
      frame.src = `/stocks/${encodeURIComponent(profile.stock_id)}?embed=1`;
    } catch (error) {
      summary.innerHTML = `<div class="empty">載入失敗：${esc(error.message)}</div>`;
    }
  }

  async function renderHistory() {
    const root = pageRoot("history");
    if (!state.history) {
      root.innerHTML = '<div class="empty">載入歷史資料狀態…</div>';
      await loadHistory();
      return;
    }
    paintHistory(root);
  }

  async function loadHistory() {
    const params = new URLSearchParams({
      query: state.historyQuery,
      market: state.historyMarket,
      group: state.historyGroup,
      status: state.historyStatus,
      preset: state.historyPreset,
      sort: state.historySort,
      offset: String(state.historyOffset),
      limit: String(state.historyLimit),
    });
    if (state.historyDay) {
      params.set("day", state.historyDay);
      params.set("coverage", state.historyCoverage);
    }
    const payload = await api(`/api/history/status?${params.toString()}`);
    state.history = payload;
    paintHistory(pageRoot("history"));
  }

  function historyStatusPill(row) {
    const group = row.status_group || "unknown";
    const reason = {
      missing: "尚未抓取，或資料源沒有這檔資料。可按上方「回補缺資料」再試；若是下市股，可能永遠沒有 FinMind 資料。",
      delisted_missing: "下市股可能沒有 FinMind 歷史資料；不一定是程式錯誤，需另找官方或授權來源。",
      stale: `本地資料落後官方日期（本地 ${row.last_price_date || "—"}，官方 ${row.expected_price_date || "—"}）。按上方「更新資料」下載。`,
      pending_build: "原始快取已下載，但 clean table 尚未重建。",
      delisted_partial: "下市股只有部分資料；缺的日期可能不存在於資料源。",
      unknown: "尚未檢查官方日期，先按「檢查更新」。",
      latest: "本地資料已達官方最新日期。",
      delisted: "下市股資料已完整。",
    }[group] || row.status || "未知狀態";
    return `<span class="history-status ${esc(group)}" title="${esc(reason)}">${esc(HISTORY_STATUS_LABELS[row.status] || row.status_label || row.status)}</span>`;
  }

  function historyMissingRange(row) {
    if (!row.missing_start || !row.missing_end) return "";
    const start = String(row.missing_start).replaceAll("-", "/");
    const end = String(row.missing_end).replaceAll("-", "/");
    return `<div class="history-missing-range" title="依日行情、法人、估值、月營收各自最後日期與官方期望日期計算">缺少範圍:${esc(start)} ~ ${esc(end)}</div>`;
  }

  function historyDateCell(value, expected, kind = "date") {
    if (!value) return '<span class="data-missing">—</span>';
    const stale = Boolean(expected && value < expected);
    const text = kind === "month" ? fmtMonth(value) : fmtDate(value);
    return `<span class="data-chip ${stale ? "stale" : "ok"}">${esc(text)}</span>`;
  }

  function historyCoverageCell(flag, label) {
    return flag
      ? `<span class="data-chip ok" title="${esc(label)}">✓</span>`
      : '<span class="data-missing" title="無資料">—</span>';
  }

  function historyRunHtml(run) {
    if (!run) return "";
    const output = run.output || "";
    const progress = [...output.matchAll(/\[(\d+)\/(\d+)\]/g)].at(-1);
    const current = progress ? Number(progress[1]) : 0;
    const total = progress ? Number(progress[2]) : 0;
    const percent = total ? Math.min(100, current ? Math.max(1, Math.round((current / total) * 100)) : 0) : 0;
    const status = run.status || "queued";
    const rateLimited = /RATE LIMITED|免費額度|HTTP 402/i.test(output);
    const displayStatus = rateLimited && status === "succeeded" ? "incomplete" : status;
    const statusLabel = displayStatus === "incomplete" ? "配額中斷" : displayStatus;
    const errors = output.split("\n").filter((line) => /RATE LIMITED|FAILED|ERROR|錯誤|失敗|額度/i.test(line)).slice(-4);
    const lines = output.trim().split("\n").filter(Boolean);
    const lastLine = [...lines].reverse().find((line) => /RATE LIMITED|FAILED|\[\d+\/\d+\]|wrote |完成|沒有需要/.test(line)) || lines.at(-1) || "等待輸出…";
    return `
      <section class="history-run-panel ${esc(displayStatus)}">
        <div class="history-run-head">
          <div><span class="stage-badge ${displayStatus === "succeeded" ? "done" : displayStatus === "failed" ? "blocked" : "doing"}">UPDATE</span><strong>${esc(run.label || "更新資料")}</strong></div>
          <span class="pill ${displayStatus === "succeeded" ? "ok" : displayStatus === "failed" ? "failed" : "warn"}">${esc(statusLabel)}</span>
        </div>
        <div class="history-run-progress"><span style="width:${percent}%"></span></div>
        <div class="history-run-meta">
          <span>${current.toLocaleString()} / ${total.toLocaleString()} 檔</span>
          <span>${fmtDuration(durationOf(run))}</span>
          <span class="mono">${esc(run.action || "")}</span>
        </div>
        <p class="history-run-step">${esc(lastLine)}</p>
        ${rateLimited ? '<div class="history-run-warning"><strong>額度中斷：</strong>已保留目前進度與 raw cache；稍後再按「更新資料」會續傳，不會重抓已完成股票。</div>' : ""}
        ${errors.length ? `<div class="history-run-errors">${errors.map((line) => `<div>${esc(line)}</div>`).join("")}</div>` : ""}
        <div class="history-run-actions">
          <button type="button" class="btn ghost small" data-history-log>查看完整輸出</button>
          ${rateLimited ? '<button type="button" class="btn ghost small" data-history-retry>再次更新（續傳）</button>' : ""}
        </div>
      </section>`;
  }

  function renderHistoryRun(run) {
    state.historyRun = run;
    const root = $("#history-run-panel");
    if (root) root.innerHTML = historyRunHtml(run);
    if (["succeeded", "failed", "cancelled"].includes(run?.status)) {
      const button = $("#history-update");
      if (button) button.disabled = false;
    }
  }

  function paintHistory(root) {
    const payload = state.history;
    if (!payload) {
      root.innerHTML = '<div class="empty">載入歷史資料狀態…</div>';
      return;
    }
    const summary = payload.summary || {};
    const sources = payload.sources || {};
    const errors = payload.errors || [];
    const rows = payload.rows || [];
    const total = payload.filtered_total || 0;
    const day = payload.day || "";
    const checked = payload.checked_at;
    const priorityGroups = payload.priority_groups || {};
    const presetGroups = Object.values(priorityGroups);
    const activePreset = state.historyPreset !== "all" ? priorityGroups[state.historyPreset] : null;
    const batchAll = state.historyBatch === "all";
    const batch = batchAll ? 100000 : Number(state.historyBatch || 55);
    const batchLabel = batchAll ? "全部待更新" : `${batch} 檔`;
    const sourceCard = (label, value, note, tone = "") => `
      <div class="history-source ${tone}" title="${esc(note || "")}">
        <span class="source-dot"></span>
        <div><strong>${esc(label)}</strong><small>${esc(note || "")}</small></div>
        <b>${esc(value || "—")}</b>
      </div>`;

    const checkResult = state.historyCheckResult;
    const checkSources = checkResult?.sources || checkResult || {};
    const checkPanel = checkResult ? `
      <section class="history-check-result">
        <div class="history-check-result-head">
          <div><span class="stage-badge done">CHECK COMPLETE</span><strong>官方來源已檢查</strong></div>
          <span class="faint">${checked ? esc(fmtDate(checked, true)) : ""}</span>
        </div>
        <div class="history-check-result-grid">
          <div><span>TWSE 行情</span><b>${esc(checkSources.twse_price_date || "未取得")}</b></div>
          <div><span>TPEx 行情</span><b>${esc(checkSources.tpex_price_date || "未取得")}</b></div>
          <div><span>月營收</span><b>${esc(checkSources.twse_revenue_month || "未取得")}</b></div>
          <div><span>待更新</span><b class="warn">${Number(summary.stale || 0).toLocaleString()}</b></div>
          <div><span>缺資料</span><b class="warn">${Number(summary.missing || 0).toLocaleString()}</b></div>
          <div><span>未檢查</span><b>${Number(summary.unknown || 0).toLocaleString()}</b></div>
        </div>
        <p class="history-check-next"><strong>下一步：</strong>${summary.missing ? "先查看缺資料原因，需要時按「回補缺資料」。" : summary.stale ? "按「更新資料」下載落後區間。" : "目前沒有需要更新的標的。"}</p>
        <div class="history-check-actions">
          <button type="button" class="btn ghost small" data-history-focus="stale">看待更新</button>
          <button type="button" class="btn ghost small" data-history-focus="missing">看缺資料</button>
          <button type="button" class="btn primary small" id="history-backfill" title="依官方日期抓取 stale／缺資料；${batchAll ? "全部待更新" : `每批 ${batch} 檔`}，額度中斷會從快取續傳" ${summary.stale || summary.missing ? "" : "disabled"}>回補缺資料</button>
        </div>
      </section>` : "";
    const sourceLimitNote = `
      <div class="history-source-note" title="TWSE／TPEx OpenAPI 多為最新快照；FinMind 免費層有請求上限；MOPS 網站不得自動化 bulk 抓取。">
        <span>i</span>
        <p><strong>資料源限制：</strong>TWSE／TPEx OpenAPI 多為最新快照；FinMind 免費層有請求上限；MOPS 網站不得自動化 bulk 抓取，缺資料不一定能自動補齊。</p>
      </div>`;
    const tabs = [
      ["all", "全部", summary.total],
      ["stale", "待更新", summary.stale],
      ["missing", "缺資料", summary.missing],
      ["latest", "最新", summary.latest],
      ["unknown", "未檢查", summary.unknown],
      ["delisted", "下市", summary.delisted],
    ];
    const activeTab = state.historyPreset !== "all"
      ? `preset:${state.historyPreset}`
      : state.historyGroup === "delisted"
        ? "delisted"
        : state.historyStatus === "all" && state.historyGroup === "all"
          ? "all"
          : state.historyStatus;
    const sourceHelp = `
      <details class="history-source-help">
        <summary>資料來源與限制</summary>
        <p><strong>官方：</strong>TWSE ${esc(sources.twse_price_date || "未取得")} · TPEx ${esc(sources.tpex_price_date || "未取得")} · 月營收 ${esc(sources.twse_revenue_month || "未取得")}。</p>
        <p><strong>本地：</strong>clean_full＋holdout 最新日行情 ${esc(sources.finmind_local_latest || "未取得")}；FinMind 遠端未檢查，避免消耗額度。</p>
        <p>OpenAPI 多為最新快照；FinMind 免費層有請求上限；MOPS 網站不得自動化 bulk 抓取，缺資料不一定能自動補齊。</p>
      </details>`;
    root.innerHTML = `
      <div class="history-shell">
        <section class="history-hero">
          <div>
            <span class="stage-badge">HISTORY DATA · ${esc(summary.total ?? 0)} SYMBOLS</span>
            <h2>資料有沒有跟上？</h2>
            <p>全市場標的的日行情、法人、估值、月營收與財報快取狀態。先按「檢查更新」取得官方 OpenAPI 最新日期，再決定要更新哪一批。</p>
          </div>
          <div class="history-actions">
            <span class="history-check-time">${checked ? `上次檢查 ${esc(fmtDate(checked, true))}` : "尚未檢查資料來源"}</span>
            <button type="button" class="btn ghost" id="history-check" title="只查 TWSE／TPEx OpenAPI 最新日期，不消耗 FinMind 額度" ${state.historyChecking ? "disabled" : ""}>${state.historyChecking ? "檢查中…" : "檢查更新"}</button>
            <label class="history-batch">批次
              <select id="history-batch">
                ${[["25", "25 檔"], ["55", "55 檔"], ["100", "100 檔"], ["all", "全部待更新"]].map(([value, label]) => `<option value="${value}" ${String(state.historyBatch) === value ? "selected" : ""}>${label}</option>`).join("")}
              </select>
            </label>
            <button type="button" class="btn primary" id="history-update" title="優先更新台灣50群組 → Barra-style 投組 → 其他 stale／缺資料；${batchAll ? "全部待更新" : `每批 ${batch} 檔`}，額度中斷會從快取續傳" ${checked ? "" : "disabled"}>更新資料</button>
          </div>
        </section>

        ${checked ? "" : '<div class="config-banner history-banner"><span>◷</span><div><strong>尚未檢查官方來源。</strong>目前只依本地快取顯示；按「檢查更新」後才會出現最新／待更新的判定。</div></div>'}
        ${checkPanel}
        <div id="history-run-panel">${historyRunHtml(state.historyRun)}</div>
        ${errors.length ? `<div class="config-banner history-banner warn"><span>!</span><div><strong>部分來源檢查失敗：</strong>${errors.map((item) => esc(item)).join(" · ")}</div></div>` : ""}

        <section class="panel history-panel">
          <div class="panel-head">
            <div><h3>標的資料狀態</h3><p>${day ? `指定日 ${esc(day)} 的覆蓋；勾選代表該資料集在該日有資料。` : "預設把台灣50群組與 Barra-style 投組排在更新順位前面；可依市場、狀態、日期篩選。"}</p></div>
            <span class="mono">${total.toLocaleString()} / ${Number(summary.total || 0).toLocaleString()}</span>
          </div>

          <div class="history-tabs" role="tablist" aria-label="資料狀態">
            ${tabs.map(([key, label, value]) => `<button type="button" role="tab" aria-selected="${activeTab === key}" class="history-tab ${activeTab === key ? "active" : ""}" data-history-tab="${key}">${esc(label)}<span class="history-tab-count">${Number(value || 0).toLocaleString()}</span></button>`).join("")}
            ${presetGroups.length ? '<span class="history-tab-divider" aria-hidden="true"></span>' : ""}
            ${presetGroups.map((group) => {
              const tabKey = `preset:${group.key}`;
              return `<button type="button" role="tab" aria-selected="${activeTab === tabKey}" class="history-tab group-tab ${activeTab === tabKey ? "active" : ""}" data-history-tab="${tabKey}" data-history-preset-tip="${esc(group.key)}" aria-describedby="history-preset-tip">${esc(group.label)}<span class="history-tab-count">${Number(group.count || 0).toLocaleString()}</span></button>`;
            }).join("")}
          </div>
          ${activePreset ? `<div class="history-preset-note"><span>優先群組：<strong>${esc(activePreset.label)}</strong> · ${esc(activePreset.description || "")}${activePreset.as_of ? ` · as of ${esc(activePreset.as_of)}` : ""}</span>${activePreset.caveat ? `<small>${esc(activePreset.caveat)}</small>` : ""}</div>` : ""}

          <div class="history-filters">
            <label class="search">
              <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4.2-4.2"/></svg>
              <input id="history-search" type="search" placeholder="搜尋代號、名稱…" value="${esc(state.historyQuery)}" />
            </label>
            <select id="history-market" class="filter-select">
              <option value="all" ${state.historyMarket === "all" ? "selected" : ""}>全部市場</option>
              <option value="twse" ${state.historyMarket === "twse" ? "selected" : ""}>TWSE</option>
              <option value="tpex" ${state.historyMarket === "tpex" ? "selected" : ""}>TPEx</option>
            </select>
            <select id="history-group" class="filter-select">
              <option value="all" ${state.historyGroup === "all" ? "selected" : ""}>全部股票</option>
              <option value="current" ${state.historyGroup === "current" ? "selected" : ""}>現行</option>
              <option value="delisted" ${state.historyGroup === "delisted" ? "selected" : ""}>下市</option>
            </select>
            <input id="history-day" class="filter-select history-day" type="date" value="${esc(state.historyDay)}" title="查詢特定日期的資料覆蓋" />
            <select id="history-coverage" class="filter-select ${day ? "" : "hidden"}" ${day ? "" : "hidden"}>
              <option value="all" ${state.historyCoverage === "all" ? "selected" : ""}>該日全部</option>
              <option value="complete" ${state.historyCoverage === "complete" ? "selected" : ""}>該日完整</option>
              <option value="partial" ${state.historyCoverage === "partial" ? "selected" : ""}>該日部分</option>
              <option value="none" ${state.historyCoverage === "none" ? "selected" : ""}>該日無資料</option>
            </select>
            <select id="history-sort" class="filter-select">
              <option value="priority" ${state.historySort === "priority" ? "selected" : ""}>待更新優先</option>
              <option value="code" ${state.historySort === "code" ? "selected" : ""}>代號</option>
              <option value="name" ${state.historySort === "name" ? "selected" : ""}>名稱</option>
            </select>
            <button type="button" class="btn ghost small" id="history-reset">清除</button>
          </div>

          <div class="table-wrap history-table-wrap">
            <table class="history-table">
              <thead><tr>
                <th>代號 / 名稱</th>
                <th>市場</th>
                <th>狀態</th>
                <th>日行情</th>
                <th>法人</th>
                <th>估值</th>
                <th>月營收</th>
                <th>財報</th>
                ${day ? "<th>指定日</th>" : ""}
                <th>最後資料</th>
              </tr></thead>
              <tbody>
                ${rows.length ? rows.map((row) => `
                  <tr>
                    <td><a class="stock-link" href="/stocks/${encodeURIComponent(row.stock_id)}" target="_blank" rel="noreferrer"><strong>${esc(row.stock_id)}</strong><div class="muted">${esc(row.name)}</div></a></td>
                    <td><span class="history-market ${esc(row.market)}">${row.market === "twse" ? "TWSE" : row.market === "tpex" ? "TPEx" : "—"}</span></td>
                    <td>${historyStatusPill(row)}${historyMissingRange(row)}</td>
                    <td>${day ? historyCoverageCell(row.coverage?.price, "日行情") : historyDateCell(row.last_price_date, row.expected_price_date)}</td>
                    <td>${day ? historyCoverageCell(row.coverage?.institutional, "法人") : historyDateCell(row.last_institutional_date, row.expected_price_date)}</td>
                    <td>${day ? historyCoverageCell(row.coverage?.valuation, "估值") : historyDateCell(row.last_valuation_date, row.expected_price_date)}</td>
                    <td>${day ? historyCoverageCell(row.coverage?.revenue, "月營收") : historyDateCell(row.last_revenue_month, row.expected_revenue_month, "month")}</td>
                    <td>${row.financial_cache ? '<span class="data-chip ok">有</span>' : '<span class="data-missing">—</span>'}</td>
                    ${day ? `<td><span class="coverage-pill ${esc(row.coverage_status || "none")}">${esc(row.coverage_label || "—")}</span></td>` : ""}
                    <td class="mono-cell">${esc(row.last_price_date || "—")}</td>
                  </tr>`).join("") : `<tr><td colspan="${day ? 10 : 9}"><div class="empty"><strong>沒有符合條件的標的</strong>${esc(payload.message || "試試其他搜尋、狀態或日期。")}</div></td></tr>`}
              </tbody>
            </table>
          </div>

          <div class="history-pagination">
            <span>顯示 ${total ? (payload.offset + 1).toLocaleString() : 0}–${(payload.offset + rows.length).toLocaleString()} / ${total.toLocaleString()}</span>
            <div>
              <button type="button" class="btn ghost small" data-history-page="prev" ${payload.offset <= 0 ? "disabled" : ""}>← 上一頁</button>
              <button type="button" class="btn ghost small" data-history-page="next" ${payload.offset + rows.length >= total ? "disabled" : ""}>下一頁 →</button>
            </div>
          </div>
          <p class="faint history-note">「最新」以官方 OpenAPI 最新交易日／最新月營收為基準；更新會先抓官方快照補最新價／估值／月營收，再用 FinMind 補歷史與法人（免費層有限額）。更新順位：台灣50群組 → Barra-style 投組 → 其他待更新；${batchAll ? "全部待更新" : `每批 ${batch} 檔`}，完成後會重建清洗表。個股頁不顯示單檔績效。</p>
          ${sourceHelp}
        </section>
      </div>`;
  }

  function resetHistoryFilters() {
    state.historyQuery = "";
    state.historyMarket = "all";
    state.historyGroup = "all";
    state.historyStatus = "all";
    state.historyPreset = "all";
    state.historyDay = "";
    state.historyCoverage = "all";
    state.historySort = "priority";
    state.historyOffset = 0;
    state.history = null;
    loadHistory();
  }

  async function checkHistory() {
    if (state.historyChecking) return;
    state.historyChecking = true;
    const button = $("#history-check");
    if (button) {
      button.disabled = true;
      button.textContent = "檢查中…";
    }
    try {
      const result = await api("/api/history/check", { method: "POST" });
      state.historyCheckResult = result;
      state.history = null;
      await loadHistory();
      const summary = state.history?.summary || {};
      showToast(`檢查完成：待更新 ${summary.stale ?? 0}、缺資料 ${summary.missing ?? 0}`);
    } catch (error) {
      showToast(`檢查失敗：${error.message}`, true);
    } finally {
      state.historyChecking = false;
      if (state.history) paintHistory(pageRoot("history"));
    }
  }

  async function startHistoryUpdate() {
    const all = state.historyBatch === "all";
    const limit = all ? 100000 : Number(state.historyBatch || 55);
    try {
      const run = await api(`/api/history/update?limit=${encodeURIComponent(limit)}`, { method: "POST" });
      showToast(all ? "已開始更新全部待更新標的" : `已開始更新 ${limit} 檔`);
      state.historyRun = run;
      state.activeRun = run;
      renderHistoryRun(run);
      const button = $("#history-update");
      if (button) button.disabled = true;
      startPolling(run.id, false);
    } catch (error) {
      showToast(error.message, true);
    }
  }

  function historyPage(direction) {
    const payload = state.history;
    if (!payload) return;
    const next = direction === "next"
      ? payload.offset + state.historyLimit
      : Math.max(0, payload.offset - state.historyLimit);
    if (next === payload.offset) return;
    state.historyOffset = next;
    loadHistory();
  }

  async function renderCode() {
    const root = pageRoot("code");
    const params = hashQuery();
    const kind = params.get("kind") || "indicator";
    const key = params.get("key") || "sma";
    const language = params.get("language") || "python";
    root.innerHTML = '<div class="empty">載入程式碼中…</div>';
    try {
      const payload = await api(`/api/code/${encodeURIComponent(kind)}/${encodeURIComponent(key)}?language=${encodeURIComponent(language)}`);
      const source = payload.draft ?? payload.source;
      root.innerHTML = `
        <section class="code-shell">
          <div class="code-head">
            <div>
              <a class="back-link" href="#/${kind === "indicator" ? "indicators" : "strategies"}">← 回${kind === "indicator" ? "技術指標" : "交易策略"}</a>
              <h2>${esc(payload.title)} <span class="pill default">${esc(kind)}</span> <span class="pill default">${esc(payload.language_label)}</span></h2>
              <p><code>${esc(payload.path)}</code> · ${payload.draft ? "正在編輯本機草稿" : "內建原始碼（唯讀）"}</p>
            </div>
            <div class="code-actions">
              <button type="button" class="btn primary small" id="code-save">儲存草稿</button>
              <button type="button" class="btn ghost small" id="code-reset">還原內建</button>
              <button type="button" class="btn ghost small" id="code-copy">複製</button>
            </div>
          </div>
          <div class="code-langs">
            ${(payload.supported_languages || []).map((item) => `<button type="button" class="${item.key === payload.language ? "active" : ""}" data-code-language="${esc(item.key)}">${esc(item.label)}</button>`).join("")}
          </div>
          <div class="code-banner ${payload.executable ? "" : "warn"}">${payload.executable ? "Python 版本是本機回測引擎。" : `${esc(payload.language_label)} 只供檢視／編輯／保存，本機不執行；回測請使用 Python 版本。`} 草稿只儲存在本機 <code>config/code_drafts/</code>，不會自動執行或影響回測。</div>
          <textarea id="code-editor" class="code-editor" spellcheck="false" wrap="off">${esc(source)}</textarea>
          <div class="code-foot">
            <span id="code-status" class="faint">${payload.draft ? "草稿已載入" : "內建原始碼"}</span>
            <span class="faint">${esc(payload.note || "")}</span>
          </div>
        </section>`;
      document.querySelectorAll("[data-code-language]").forEach((button) => {
        button.addEventListener("click", () => {
          location.hash = `#/code?kind=${encodeURIComponent(kind)}&key=${encodeURIComponent(key)}&language=${encodeURIComponent(button.dataset.codeLanguage)}`;
          renderCode();
        });
      });
      $("#code-save").addEventListener("click", async () => {
        const status = $("#code-status");
        if (status) status.textContent = "儲存中…";
        try {
          await api(`/api/code/${encodeURIComponent(kind)}/${encodeURIComponent(key)}/draft?language=${encodeURIComponent(language)}`, {
            method: "POST",
            body: JSON.stringify({ source: $("#code-editor").value }),
          });
          if (status) status.textContent = "草稿已儲存（未執行）";
          showToast("草稿已儲存，尚未執行");
        } catch (error) {
          if (status) status.textContent = `儲存失敗：${error.message}`;
        }
      });
      $("#code-reset").addEventListener("click", async () => {
        const status = $("#code-status");
        try {
          await api(`/api/code/${encodeURIComponent(kind)}/${encodeURIComponent(key)}/draft?language=${encodeURIComponent(language)}`, { method: "DELETE" });
          $("#code-editor").value = payload.source;
          if (status) status.textContent = "已還原內建原始碼";
        } catch (error) {
          if (status) status.textContent = `還原失敗：${error.message}`;
        }
      });
      $("#code-copy").addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText($("#code-editor").value);
          showToast("程式碼已複製");
        } catch (error) {
          showToast(`複製失敗：${error.message}`, true);
        }
      });
    } catch (error) {
      root.innerHTML = `<div class="panel error-panel"><p>${esc(error.message)}</p></div>`;
    }
  }

  async function renderIndicators() {
    const root = pageRoot("indicators");
    root.innerHTML = `
      <section class="indicator-shell">
        <div class="strategy-intro">
          <div>
            <h2>技術指標目錄</h2>
            <p>以下指標可在「個股分析 → 技術分析」使用；參數可在該頁的「指標參數」面板調整。
               所有指標只作描述，不產生交易建議。</p>
          </div>
          <a class="btn ghost small" href="/stocks/2330" target="_blank" rel="noreferrer">到個股技術分析 ↗</a>
        </div>
        <div id="indicator-list" class="indicator-list"><div class="empty">載入指標中…</div></div>
      </section>`;
    try {
      if (!state.indicators) state.indicators = await api("/api/indicators/catalog");
      const items = state.indicators.items || [];
      $("#indicator-list").innerHTML = items.map((item) => `
        <article class="indicator-card">
          <div class="indicator-card-head">
            <strong>${esc(item.label)}</strong>
            <span class="pill default">${esc(item.type)}</span>
          </div>
          <p>${esc(item.description)}</p>
          <div class="indicator-params">${Object.entries(item.params || {}).map(([key, value]) => `<span>${esc(key)} = ${esc(value)}</span>`).join("")}</div>
          <small>${esc(item.usage || "")}</small>
          <a class="indicator-code-link" href="#/code?kind=indicator&key=${encodeURIComponent(item.key)}">程式碼 →</a>
        </article>`).join("") || '<div class="empty">尚無指標</div>';
    } catch (error) {
      $("#indicator-list").innerHTML = `<div class="panel error-panel"><p>${esc(error.message)}</p></div>`;
    }
  }

  async function renderStrategies() {
    const root = pageRoot("strategies");
    root.innerHTML = `
      <section class="strategy-shell">
        <div class="strategy-intro">
          <div>
            <h2>交易策略管理</h2>
            <p>策略目錄 → 參數／狀態管理 → 市場型態績效 → 個股訊號。
               參考 QuantConnect／TradingView／MetaTrader 常見的管理流程；
               目前為內建策略，不執行使用者上傳的程式碼。</p>
          </div>
          <a class="btn ghost small" href="#/stock">到個股分析看訊號 →</a>
        </div>
        <div class="strategy-toolbar">
          <input id="strategy-search" type="search" placeholder="搜尋策略、標籤…" />
          <select id="strategy-status">
            <option value="all">全部狀態</option>
            <option value="enabled">已啟用</option>
            <option value="disabled">已停用</option>
            <option value="active">正式</option>
            <option value="draft">草稿</option>
            <option value="archived">封存</option>
          </select>
          <select id="strategy-category"><option value="all">全部分類</option></select>
          <span id="strategy-count" class="faint"></span>
        </div>
        <div id="strategy-list" class="strategy-list"><div class="empty">載入策略中…</div></div>
        <div id="strategy-detail"></div>
      </section>`;

    try {
      state.strategies = await api("/api/strategies");
      const items = state.strategies.items || [];
      if (!items.length) throw new Error("沒有可用策略");
      const categories = [...new Set(items.map((item) => item.category).filter(Boolean))];
      $("#strategy-category").innerHTML = '<option value="all">全部分類</option>' +
        categories.map((category) => `<option value="${esc(category)}">${esc(category)}</option>`).join("");
      if (!state.strategyKey || !items.some((item) => item.key === state.strategyKey)) {
        state.strategyKey = items[0].key;
      }
      renderStrategyList();
      $("#strategy-search").addEventListener("input", (event) => {
        state.strategyQuery = event.target.value;
        renderStrategyList();
      });
      $("#strategy-status").addEventListener("change", (event) => {
        state.strategyStatus = event.target.value;
        renderStrategyList();
      });
      $("#strategy-category").addEventListener("change", (event) => {
        state.strategyCategory = event.target.value;
        renderStrategyList();
      });
      $("#strategy-list").addEventListener("click", (event) => {
        const button = event.target.closest("[data-strategy]");
        if (!button) return;
        state.strategyKey = button.dataset.strategy;
        renderStrategyList();
        loadStrategyDetail(state.strategyKey);
      });
      await loadStrategyDetail(state.strategyKey);
    } catch (error) {
      $("#strategy-detail").innerHTML = `<div class="panel error-panel"><p>${esc(error.message)}</p></div>`;
    }
  }

  function renderStrategyList() {
    const items = (state.strategies?.items || []).filter((item) => {
      const query = state.strategyQuery.trim().toLowerCase();
      if (query && !`${item.key} ${item.label} ${item.description} ${item.category} ${(item.tags || []).join(" ")}`.toLowerCase().includes(query)) return false;
      if (state.strategyStatus === "enabled" && !item.enabled) return false;
      if (state.strategyStatus === "disabled" && item.enabled) return false;
      if (["active", "draft", "archived"].includes(state.strategyStatus) && item.status !== state.strategyStatus) return false;
      if (state.strategyCategory !== "all" && item.category !== state.strategyCategory) return false;
      return true;
    });
    const root = $("#strategy-list");
    if (!root) return;
    $("#strategy-count").textContent = `${items.length} / ${(state.strategies?.items || []).length} 個策略`;
    root.innerHTML = items.map((item) => `
      <button type="button" class="strategy-card ${item.key === state.strategyKey ? "active" : ""}" data-strategy="${esc(item.key)}">
        <div class="strategy-card-head">
          <strong>${esc(item.label)}</strong>
          <span class="status-dot ${item.enabled ? "on" : "off"}"></span>
        </div>
        <span>${esc(item.description)}</span>
        <small>${esc(item.category)} · ${esc(STRATEGY_STATUS_LABELS[item.status] || item.status)} · ${(item.tags || []).map(esc).join(" / ")}</small>
        <small>${Object.entries(item.params || {}).map(([key, value]) => `${esc(key)}=${esc(value)}`).join(" · ")}</small>
      </button>`).join("") || '<div class="empty">沒有符合條件的策略</div>';
  }

  async function loadStrategyDetail(key) {
    const root = $("#strategy-detail");
    root.innerHTML = '<div class="empty">載入策略設定與 regime 績效中…</div>';
    try {
      const [detail, regimes] = await Promise.all([
        api(`/api/strategies/${encodeURIComponent(key)}`),
        api(`/api/strategies/${encodeURIComponent(key)}/regimes`),
      ]);
      state.strategyRegime = regimes;
      const overall = regimes.overall || {};
      const rows = regimes.regimes || [];
      const paramsHtml = Object.entries(detail.params || {}).map(([name, value]) => `
        <label>${esc(name)} <input type="number" step="any" min="1" max="500" data-strategy-param="${esc(name)}" value="${esc(value)}" /></label>`).join("");
      root.innerHTML = `
        <div class="panel strategy-manage">
          <div class="panel-head"><div><h3>${esc(detail.label)} · 管理</h3><p>${esc(detail.description)}</p></div>
            <div class="strategy-head-actions">
              <a class="btn ghost small" href="#/code?kind=strategy&key=${encodeURIComponent(key)}">程式碼</a>
              <a class="btn ghost small" href="/stocks/2330?strategy=${encodeURIComponent(key)}" target="_blank" rel="noreferrer">個股圖表看訊號 ↗</a>
            </div></div>
          <div class="strategy-form">
            <label>狀態 <select id="strategy-edit-status">
              ${["active", "draft", "archived"].map((value) => `<option value="${value}" ${detail.status === value ? "selected" : ""}>${STRATEGY_STATUS_LABELS[value]}</option>`).join("")}
            </select></label>
            <label class="strategy-check"><input id="strategy-edit-enabled" type="checkbox" ${detail.enabled ? "checked" : ""} /> 啟用</label>
            <label>分類 <input id="strategy-edit-category" value="${esc(detail.category)}" /></label>
            <label>標籤（逗號分隔） <input id="strategy-edit-tags" value="${esc((detail.tags || []).join(", "))}" /></label>
            <label>更新時間 <strong>${esc(detail.updated_at || "預設值")}</strong></label>
            ${paramsHtml}
            <label class="strategy-notes">備註 <textarea id="strategy-edit-notes" rows="2">${esc(detail.notes)}</textarea></label>
          </div>
          <div class="param-actions">
            <button type="button" id="strategy-save" class="primary">儲存設定</button>
            <button type="button" id="strategy-reset">回復預設</button>
            <span id="strategy-save-status" class="faint"></span>
          </div>
        </div>
        <div class="metric-grid strategy-metrics">
          ${metricCard("策略年化", pct(overall.annualized_return, 1, true), "等權 long/flat，含成本", (overall.annualized_return || 0) >= 0 ? "pos" : "neg")}
          ${metricCard("Sharpe", num(overall.sharpe, 2, true), `${Math.round(overall.n_days || 0)} 個交易日`, (overall.sharpe || 0) >= 0 ? "pos" : "neg")}
          ${metricCard("最大回撤", pct(overall.max_drawdown, 1), "組合層級", "neg")}
          ${metricCard("勝率", pct(overall.hit_rate, 1), "日報酬 > 0", (overall.hit_rate || 0) >= 0.5 ? "pos" : "neg")}
        </div>
        <div class="panel">
          <div class="panel-head"><div><h3>市場型態表現</h3><p>A–E 依 Sharpe 分級；利率資料未接入，標 N/A。</p></div></div>
          <div class="table-wrap">
            <table class="universe-table strategy-table">
              <thead><tr><th>維度</th><th>情境</th><th class="num">天數</th><th class="num">年化</th><th class="num">Sharpe</th><th class="num">最大回撤</th><th>等級</th></tr></thead>
              <tbody>${rows.map((row) => `<tr>
                <td>${esc(row.dimension)}</td>
                <td>${esc(row.bucket)}</td>
                <td class="num">${row.n_days}</td>
                <td class="num ${Number(row.annualized_return) >= 0 ? "pos-text" : "neg-text"}">${pct(row.annualized_return, 1, true)}</td>
                <td class="num">${num(row.sharpe, 2, true)}</td>
                <td class="num">${pct(row.max_drawdown, 1)}</td>
                <td><span class="grade grade-${esc(String(row.grade).toLowerCase())}">${esc(row.grade)}</span></td>
              </tr>`).join("")}</tbody>
            </table>
          </div>
          <p class="faint" style="margin:10px 2px 0">${esc(regimes.interest_rate_note || "")}</p>
        </div>`;
      $("#strategy-save").addEventListener("click", () => saveStrategy(detail.key));
      $("#strategy-reset").addEventListener("click", () => resetStrategy(detail.key));
    } catch (error) {
      root.innerHTML = `<div class="panel error-panel"><p>${esc(error.message)}</p></div>`;
    }
  }

  async function saveStrategy(key) {
    const status = $("#strategy-save-status");
    if (status) status.textContent = "儲存中…";
    const params = {};
    document.querySelectorAll("[data-strategy-param]").forEach((input) => {
      params[input.dataset.strategyParam] = Number(input.value);
    });
    try {
      await api(`/api/strategies/${encodeURIComponent(key)}`, {
        method: "POST",
        body: JSON.stringify({
          params,
          status: $("#strategy-edit-status").value,
          enabled: $("#strategy-edit-enabled").checked,
          tags: $("#strategy-edit-tags").value.split(",").map((value) => value.trim()).filter(Boolean),
          notes: $("#strategy-edit-notes").value,
        }),
      });
      state.strategies = await api("/api/strategies");
      renderStrategyList();
      showToast("策略設定已儲存");
      await loadStrategyDetail(key);
    } catch (error) {
      if (status) status.textContent = `儲存失敗：${error.message}`;
    }
  }

  async function resetStrategy(key) {
    const status = $("#strategy-save-status");
    if (status) status.textContent = "回復預設中…";
    try {
      await api(`/api/strategies/${encodeURIComponent(key)}/reset`, { method: "POST" });
      state.strategies = await api("/api/strategies");
      renderStrategyList();
      showToast("已回復預設策略");
      await loadStrategyDetail(key);
    } catch (error) {
      if (status) status.textContent = `回復失敗：${error.message}`;
    }
  }

  const PIPELINE_STATUS_LABELS = {
    ok: "正常",
    warn: "需注意",
    processing: "處理中",
    failed: "失敗",
    unprocessed: "未處理",
  };
  const PIPELINE_LABELS = {
    fetch_full: "全市場抓取",
    full_ingest: "完整抓取",
    rebuild: "重建 clean",
    governance_actions: "公司行動",
    governance_shares: "發行股數",
    gap_classifier: "跳空分類",
    risk: "風險模型",
    action_quality: "還原對帳",
  };
  const PIPELINE_UNITS = { 股票: "股票", 事件: "事件", 執行: "執行" };
  const COVERAGE_LABELS = {
    daily_prices: "日行情",
    monthly_revenue: "月營收",
    institutional_flows: "法人",
    daily_valuation: "估值",
    shares: "發行股數",
    actions: "公司行動",
  };

  const fmtMs = (value) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "未知";
    const ms = Math.max(0, Number(value));
    if (ms < 1000) return `${Math.round(ms)}ms`;
    return fmtDuration(ms / 1000);
  };

  const pipelineTiming = (run) => {
    if (!run) return "未知";
    if (run.metadata && run.metadata.backfill) return "無 API（coverage backfill）";
    const api = Number(run.api_calls || 0);
    const cache = Number(run.cache_hits || 0);
    if (api > 0) return `已計時（API ${api} 次）`;
    if (cache > 0) return `全部快取（${cache} 次）`;
    if (["risk", "gap_classifier", "action_quality"].includes(run.pipeline)) {
      return "無 API（模型／本地）";
    }
    return "未知（未記錄）";
  };

  const flowNode = (node) => {
    if (!node) return "";
    const counts = node.counts || {};
    const failed = Number(counts.failed || 0);
    const status = node.status || "unprocessed";
    return `
      <button type="button" class="flow-node ${status}" data-node-id="${esc(node.id)}" aria-describedby="pipeline-tooltip">
        <span class="flow-node-top">
          <span class="flow-node-name">${esc(node.name)}</span>
          <span class="flow-node-unit">${esc(PIPELINE_UNITS[node.unit] || node.unit || "")}</span>
        </span>
        <span class="flow-node-status"><i class="flow-dot"></i>${esc(node.status_label || PIPELINE_STATUS_LABELS[status] || status)}</span>
        <span class="flow-node-counts">
          <span><b>${Number(counts.done || 0).toLocaleString()}</b><small>已處理</small></span>
          <span><b>${Number(counts.processing || 0).toLocaleString()}</b><small>處理中</small></span>
          <span><b>${Number(counts.unprocessed || 0).toLocaleString()}</b><small>未處理</small></span>
        </span>
        ${failed > 0 ? `<span class="flow-node-failed">失敗 ${failed.toLocaleString()}</span>` : ""}
      </button>`;
  };

  const nodeTooltipHtml = (node) => {
    if (!node) return "";
    const counts = node.counts || {};
    const last = node.last_run;
    const lastText = last
      ? `${PIPELINE_LABELS[last.pipeline] || last.pipeline || "run"} · ${last.run_id || "—"} · ${last.status || "—"}${last.duration_ms !== undefined && last.duration_ms !== null ? ` · ${fmtMs(last.duration_ms)}` : ""}`
      : "尚無執行紀錄";
    const timingText = last
      ? last.pipeline
        ? pipelineTiming(last)
        : "無 API（模型／本地）"
      : "未知";
    return `
      <div class="pipeline-tt-head">
        <i class="flow-dot ${node.status || ""}"></i>
        <strong>${esc(node.name)}</strong>
        <span class="pipeline-tt-status ${node.status || ""}">${esc(node.status_label || "")}</span>
      </div>
      <p class="pipeline-tt-reason">${esc(node.reason || "未知")}</p>
      <div class="pipeline-tt-grid">
        <div><span>任務單位</span><b>${esc(PIPELINE_UNITS[node.unit] || node.unit || "未知")}</b></div>
        <div><span>資料範圍</span><b>${node.scope === "snapshot" ? "snapshot" : "live"}</b></div>
        <div><span>已處理</span><b>${Number(counts.done || 0).toLocaleString()}</b></div>
        <div><span>處理中</span><b>${Number(counts.processing || 0).toLocaleString()}</b></div>
        <div><span>未處理</span><b>${Number(counts.unprocessed || 0).toLocaleString()}</b></div>
        <div><span>失敗</span><b>${Number(counts.failed || 0) > 0 ? Number(counts.failed).toLocaleString() : "0"}</b></div>
      </div>
      <div class="pipeline-tt-section"><span>目的</span><p>${esc(node.purpose || "未知")}</p></div>
      <div class="pipeline-tt-section"><span>主要功能</span><p>${esc(node.how || "未知")}</p></div>
      <div class="pipeline-tt-section"><span>執行狀態</span><p>${esc(node.execution_status || "未知")} · ${esc(lastText)}</p><p>${esc(timingText)}</p></div>
      <div class="pipeline-tt-section"><span>結果品質</span><p>${esc(node.result_quality || "未知")}</p></div>
      <div class="pipeline-tt-section"><span>資料版本</span><p>${esc(node.snapshot_id || "無 snapshot")} · ${esc(node.age_label || "未知")}</p></div>
      <div class="pipeline-tt-section"><span>細項</span><ul>${(node.details || []).map((item) => `<li>${esc(item)}</li>`).join("") || "<li>未知</li>"}</ul></div>
      <div class="pipeline-tt-hint">點擊固定 · Esc 關閉</div>`;
  };

  let pipelineTooltip = null;
  let pipelineDocBound = false;
  let pipelineHideTimer = null;
  let pipelineShowTimer = null;
  let pipelineShowTarget = null;
  const pipelineNodeMap = new Map();

  const ensurePipelineTooltip = () => {
    if (pipelineTooltip) return pipelineTooltip;
    pipelineTooltip = document.createElement("div");
    pipelineTooltip.id = "pipeline-tooltip";
    pipelineTooltip.className = "pipeline-tooltip";
    pipelineTooltip.setAttribute("role", "tooltip");
    pipelineTooltip.hidden = true;
    document.body.appendChild(pipelineTooltip);
    return pipelineTooltip;
  };

  const placePipelineTooltip = (anchor) => {
    const tooltip = ensurePipelineTooltip();
    const rect = anchor.getBoundingClientRect();
    tooltip.style.left = "0px";
    tooltip.style.top = "0px";
    tooltip.hidden = false;
    const width = tooltip.offsetWidth;
    const height = tooltip.offsetHeight;
    let left = rect.left + rect.width / 2 - width / 2;
    left = Math.max(12, Math.min(left, window.innerWidth - width - 12));
    let top = rect.bottom + 8;
    if (top + height > window.innerHeight - 12) {
      top = rect.top - height - 8;
    }
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${Math.max(12, top)}px`;
  };

  const showPipelineTooltip = (node, anchor, pinned = false) => {
    if (!node) return;
    if (pipelineHideTimer) {
      clearTimeout(pipelineHideTimer);
      pipelineHideTimer = null;
    }
    state.pipelineHover = node.id;
    const tooltip = ensurePipelineTooltip();
    tooltip.innerHTML = nodeTooltipHtml(node);
    tooltip.classList.toggle("pinned", pinned);
    placePipelineTooltip(anchor);
  };

  const hidePipelineTooltip = (force = false) => {
    if (pipelineShowTimer) {
      clearTimeout(pipelineShowTimer);
      pipelineShowTimer = null;
      pipelineShowTarget = null;
    }
    if (!pipelineTooltip) return;
    if (!force && state.pipelinePinned) return;
    pipelineTooltip.hidden = true;
    pipelineTooltip.classList.remove("pinned");
    if (!state.pipelinePinned) state.pipelineHover = null;
  };

  const scheduleHidePipelineTooltip = () => {
    if (state.pipelinePinned) return;
    if (pipelineShowTimer) {
      clearTimeout(pipelineShowTimer);
      pipelineShowTimer = null;
      pipelineShowTarget = null;
    }
    if (pipelineHideTimer) clearTimeout(pipelineHideTimer);
    pipelineHideTimer = setTimeout(() => {
      pipelineHideTimer = null;
      hidePipelineTooltip();
    }, HOVER_DELAY_MS);
  };

  const scheduleShowPipelineTooltip = (node, anchor) => {
    if (pipelineHideTimer) {
      clearTimeout(pipelineHideTimer);
      pipelineHideTimer = null;
    }
    if (pipelineShowTimer) clearTimeout(pipelineShowTimer);
    pipelineShowTarget = node.id;
    pipelineShowTimer = setTimeout(() => {
      pipelineShowTimer = null;
      if (state.pipelinePinned) return;
      if (pipelineShowTarget !== node.id) return;
      showPipelineTooltip(node, anchor);
    }, HOVER_DELAY_MS);
  };

  const unpinPipeline = () => {
    state.pipelinePinned = null;
    state.pipelineHover = null;
    document.querySelectorAll(".flow-node.pinned").forEach((node) => node.classList.remove("pinned"));
    hidePipelineTooltip(true);
  };

  const bindPipelineDocument = () => {
    if (pipelineDocBound) return;
    pipelineDocBound = true;
    document.addEventListener("click", (event) => {
      if (!state.pipelinePinned) return;
      if (event.target.closest(".flow-node") || event.target.closest("#pipeline-tooltip")) return;
      unpinPipeline();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") unpinPipeline();
    });
  };

  const bindPipelineNodes = () => {
    const root = pageRoot("pipeline");
    pipelineNodeMap.clear();
    root.querySelectorAll(".flow-node").forEach((button) => {
      const node = (state.pipeline?.nodes || []).find((item) => item.id === button.dataset.nodeId);
      if (!node) return;
      pipelineNodeMap.set(node.id, { node, button });
      button.addEventListener("mouseenter", () => {
        if (state.pipelinePinned) return;
        scheduleShowPipelineTooltip(node, button);
      });
      button.addEventListener("mouseleave", () => {
        if (state.pipelinePinned) return;
        scheduleHidePipelineTooltip();
      });
      button.addEventListener("focus", () => {
        if (state.pipelinePinned) return;
        showPipelineTooltip(node, button);
      });
      button.addEventListener("blur", () => {
        if (state.pipelinePinned) return;
        scheduleHidePipelineTooltip();
      });
      button.addEventListener("click", (event) => {
        event.stopPropagation();
        if (state.pipelinePinned === node.id) {
          unpinPipeline();
          return;
        }
        unpinPipeline();
        state.pipelinePinned = node.id;
        button.classList.add("pinned");
        showPipelineTooltip(node, button, true);
      });
    });
    if (state.pipelinePinned) {
      const pinned = pipelineNodeMap.get(state.pipelinePinned);
      if (pinned) {
        pinned.button.classList.add("pinned");
        showPipelineTooltip(pinned.node, pinned.button, true);
      } else {
        state.pipelinePinned = null;
      }
    }
  };

  function paintPipeline(payload) {
    const root = pageRoot("pipeline");
    const coverage = payload.coverage || {};
    const snapshot = payload.snapshot;
    const current = payload.current_run;
    const eta = payload.eta || {};
    const runs = payload.recent_runs || [];
    const nodes = Object.fromEntries((payload.nodes || []).map((node) => [node.id, node]));
    const totalStocks = Number(coverage.universe_total || 0);
    const cleanStocks = Number(coverage.clean_full_stocks || 0);
    const coveragePct = totalStocks > 0 ? cleanStocks / totalStocks : 0;
    const snapshotStatus = snapshot ? snapshot.status : "none";
    const snapshotId = snapshot ? snapshot.snapshot_id : "尚未建立";
    const snapshotHash = snapshot ? String(snapshot.data_hash || "").slice(0, 8) : "未知";
    const currentText = current
      ? `${PIPELINE_LABELS[current.pipeline] || current.pipeline} · ${current.current_step || "準備中"}`
      : "閒置";
    const currentMeta = current
      ? `開始 ${fmtDate(current.started_at, true)}`
      : runs[0]
        ? `最近 ${PIPELINE_LABELS[runs[0].pipeline] || runs[0].pipeline} · ${timeAgo(runs[0].started_at)}`
        : "尚無執行紀錄";
    const etaText = eta.measured
      ? `${eta.eta_at ? fmtDate(eta.eta_at, true) : "—"} · ${num(eta.stocks_per_hour, 1)} 檔／小時`
      : "尚無新增檔數實測，下次抓取後更新";
    const totals = runs.reduce((acc, run) => {
      const duration = Number(run.duration_ms || 0);
      const api = Number(run.api_wait_ms || 0);
      const limit = Number(run.rate_limit_wait_ms || 0);
      const retry = Number(run.retry_wait_ms || 0);
      acc.compute += Math.max(0, duration - api - limit - retry);
      acc.api += api;
      acc.limit += limit;
      acc.retry += retry;
      return acc;
    }, { compute: 0, api: 0, limit: 0, retry: 0 });
    const totalTime = Math.max(1, totals.compute + totals.api + totals.limit + totals.retry);
    const bar = (value, color) => `<span style="width:${Math.max(1, (value / totalTime) * 100)}%;background:${color}"></span>`;
    const coverageRows = [
      ["daily_prices", coverage.datasets?.daily_prices, totalStocks],
      ["monthly_revenue", coverage.datasets?.monthly_revenue, totalStocks],
      ["institutional_flows", coverage.datasets?.institutional_flows, totalStocks],
      ["daily_valuation", coverage.datasets?.daily_valuation, totalStocks],
      ["shares", coverage.shares, cleanStocks],
      ["actions", coverage.actions, cleanStocks],
    ].map(([key, item, denominator]) => {
      if (!item) return "";
      const stocks = Number(item.stocks || 0);
      const missing = Number(item.missing || 0);
      const pctValue = denominator > 0 ? Math.min(1, stocks / denominator) : 0;
      const note = missing > 0 ? `缺 ${missing.toLocaleString()}` : "完整";
      const label = key === "actions"
        ? `已查 ${stocks.toLocaleString()}（事件 ${Number(item.event_stocks || 0).toLocaleString()} 檔）`
        : `${stocks.toLocaleString()} / ${denominator.toLocaleString()}`;
      return `<tr><td>${esc(COVERAGE_LABELS[key] || key)}</td><td class="num">${label}</td><td><div class="pipeline-bar"><span style="width:${Math.round(pctValue * 100)}%"></span></div></td><td class="num">${Number(item.rows || item.events || 0).toLocaleString()}</td><td class="mono-cell">${note}</td></tr>`;
    }).join("");
    const runRows = runs.slice(0, 10).map((run) => `
      <tr>
        <td>${esc(PIPELINE_LABELS[run.pipeline] || run.pipeline || "—")}</td>
        <td>${badge(run.status, run.status === "succeeded" ? "成功" : run.status === "failed" ? "失敗" : run.status || "未知")}</td>
        <td class="num">${fmtMs(run.duration_ms)}</td>
        <td>${esc(pipelineTiming(run))}</td>
        <td class="num">${fmtMs(run.api_wait_ms)}</td>
        <td class="num">${fmtMs(run.rate_limit_wait_ms)}</td>
        <td class="mono-cell">${esc(run.started_at ? timeAgo(run.started_at) : "—")}</td>
      </tr>`).join("") || '<tr><td colspan="7" class="empty">尚無執行紀錄</td></tr>';
    const bottleneckRows = (payload.bottlenecks || []).slice(0, 4).map((item) => `
      <div class="pipeline-bottleneck">
        <div><strong>${esc(item.step || "—")}</strong><span>${esc(item.stage || "")}</span></div>
        <div class="num">${fmtMs(item.duration_ms)}</div>
      </div>`).join("") || '<div class="empty">尚無 step 紀錄</div>';
    const fold = (title, meta, body, open = false) => `
      <details class="pipeline-fold" ${open ? "open" : ""}>
        <summary><span>${title}</span><small>${meta}</small></summary>
        <div class="pipeline-fold-body">${body}</div>
      </details>`;

    root.innerHTML = `
      <div class="pipeline-shell">
        <section class="pipeline-head">
          <div class="pipeline-head-main">
            <span class="stage-badge ${snapshotStatus === "complete" ? "done" : "doing"}">PIPELINE · READ ONLY</span>
            <h2>資料流程圖</h2>
            <p>燈號代表結果能不能用；節點只顯示任務單位與已處理／處理中／未處理。目的、執行狀態與細項在 hover／點擊 tooltip。</p>
          </div>
          <div class="pipeline-head-meta">
            <div class="pipeline-meta-card">
              <span>目前 snapshot</span>
              <strong>${esc(snapshotId)}</strong>
              <small>${esc(snapshotStatus)} · ${esc(snapshotHash)} · ${snapshot?.created_at ? fmtDate(snapshot.created_at, true) : "—"}</small>
            </div>
            <div class="pipeline-meta-card">
              <span>live 覆蓋</span>
              <strong>${cleanStocks.toLocaleString()} / ${totalStocks.toLocaleString()}</strong>
              <div class="pipeline-bar large"><span style="width:${Math.round(coveragePct * 100)}%"></span></div>
              <small>${pct(coveragePct, 1)} · 剩餘 ${Number(coverage.remaining || 0).toLocaleString()}</small>
            </div>
            <div class="pipeline-meta-card">
              <span>目前執行</span>
              <strong>${esc(currentText)}</strong>
              <small>${esc(currentMeta)}</small>
            </div>
            <div class="pipeline-meta-card">
              <span>預估完成</span>
              <strong>${eta.measured && eta.eta_at ? fmtDate(eta.eta_at, true) : "無法估計"}</strong>
              <small>${esc(etaText)}</small>
            </div>
          </div>
        </section>

        <section class="flow-canvas" aria-label="資料與模型流程">
          <div class="flow-center">${flowNode(nodes.universe)}</div>
          <div class="flow-split" aria-hidden="true"><i></i><i></i><i></i></div>
          <div class="flow-branches">
            ${flowNode(nodes.price)}
            ${flowNode(nodes.shares)}
            ${flowNode(nodes.actions)}
          </div>
          <div class="flow-merge" aria-hidden="true"><span></span><span></span><span></span><i></i></div>
          <div class="flow-center">${flowNode(nodes.clean)}</div>
          <div class="flow-arrow" aria-hidden="true"></div>
          <div class="flow-center">${flowNode(nodes.gap)}</div>
          <div class="flow-arrow" aria-hidden="true"></div>
          <div class="flow-center">${flowNode(nodes.snapshot)}</div>
          <div class="flow-arrow" aria-hidden="true"></div>
          <div class="flow-model-chain">
            ${flowNode(nodes.exposures)}
            <div class="flow-arrow" aria-hidden="true"></div>
            ${flowNode(nodes.regression)}
            <div class="flow-arrow" aria-hidden="true"></div>
            ${flowNode(nodes.risk)}
            <div class="flow-arrow" aria-hidden="true"></div>
            ${flowNode(nodes.validation)}
          </div>
        </section>

        <div class="pipeline-legend">
          <span><i class="flow-dot ok"></i>正常</span>
          <span><i class="flow-dot warn"></i>需注意</span>
          <span><i class="flow-dot processing"></i>處理中</span>
          <span><i class="flow-dot failed"></i>失敗／未通過</span>
          <span><i class="flow-dot unprocessed"></i>未處理</span>
          <span class="pipeline-legend-note">失敗數大於 0 才顯示；未知值顯示「未知」。</span>
        </div>

        ${fold("耗時拆解", `${fmtMs(totalTime)} · 最近 ${runs.length} 次`, `
          <div class="pipeline-stack">
            <div class="pipeline-stack-row"><span>運算</span><div>${bar(totals.compute, "var(--teal)")}</div><b>${fmtMs(totals.compute)}</b></div>
            <div class="pipeline-stack-row"><span>API 等待</span><div>${bar(totals.api, "var(--blue)")}</div><b>${fmtMs(totals.api)}</b></div>
            <div class="pipeline-stack-row"><span>限流等待</span><div>${bar(totals.limit, "var(--amber)")}</div><b>${fmtMs(totals.limit)}</b></div>
            <div class="pipeline-stack-row"><span>重試等待</span><div>${bar(totals.retry, "var(--red)")}</div><b>${fmtMs(totals.retry)}</b></div>
          </div>
          <p class="pipeline-footnote">${esc(eta.basis || "")}</p>`)}
        ${fold("覆蓋進度", `${cleanStocks.toLocaleString()} 檔 · ${coveragePct > 0 ? pct(coveragePct, 1) : "未知"}`, `
          <div class="table-wrap">
            <table class="risk-table pipeline-table">
              <thead><tr><th>資料</th><th class="num">股票</th><th>進度</th><th class="num">筆數</th><th>狀態</th></tr></thead>
              <tbody>${coverageRows || '<tr><td colspan="5" class="empty">未知</td></tr>'}</tbody>
            </table>
          </div>
          <p class="pipeline-footnote">資料集以候選宇宙為分母；股數／公司行動以 clean_full 股票為分母。${coverage.actions?.missing ? `公司行動未查 ${coverage.actions.missing} 檔。` : ""}</p>`)}
        ${fold("最近執行", `${runs.length} 次`, `
          <div class="table-wrap">
            <table class="risk-table pipeline-table">
              <thead><tr><th>Pipeline</th><th>執行</th><th class="num">耗時</th><th>API</th><th class="num">API 等待</th><th class="num">限流</th><th>開始</th></tr></thead>
              <tbody>${runRows}</tbody>
            </table>
          </div>`)}
        ${fold("瓶頸", "top 4", `<div class="pipeline-bottlenecks">${bottleneckRows}</div>`)}
      </div>`;
    bindPipelineDocument();
    bindPipelineNodes();
  }

  async function renderPipeline() {
    const root = pageRoot("pipeline");
    root.innerHTML = '<div class="empty">載入 Pipeline…</div>';
    try {
      const payload = await api("/api/pipeline");
      state.pipeline = payload;
      paintPipeline(payload);
      if (state.pipelineTimer) clearInterval(state.pipelineTimer);
      state.pipelineTimer = setInterval(async () => {
        if (state.page !== "pipeline") {
          clearInterval(state.pipelineTimer);
          state.pipelineTimer = null;
          return;
        }
        try {
          const next = await api("/api/pipeline");
          state.pipeline = next;
          const activeId = state.pipelinePinned || state.pipelineHover;
          if (activeId) {
            const active = pipelineNodeMap.get(activeId);
            const node = (next.nodes || []).find((item) => item.id === activeId);
            if (active && node) {
              showPipelineTooltip(node, active.button, Boolean(state.pipelinePinned));
            } else {
              unpinPipeline();
              paintPipeline(next);
            }
          } else {
            paintPipeline(next);
          }
        } catch (error) {
          // 保留上一次成功畫面。
        }
      }, 5000);
    } catch (error) {
      renderError(root, error);
    }
  }

  const MODEL_STATUS_LABELS = {
    ok: "通過",
    warn: "需注意",
    failed: "未通過",
    baseline: "基準",
    unprocessed: "未執行",
  };

  const modelStatusClass = (status) => {
    if (status === "failed") return "failed";
    if (status === "warn") return "warn";
    if (status === "baseline") return "baseline";
    if (status === "ok") return "ok";
    return "idle";
  };

  const modelMetric = (value, digits = 3) =>
    value === null || value === undefined || Number.isNaN(Number(value))
      ? "未知"
      : Number(value).toFixed(digits);

  const modelCaveat = (payload) => {
    const readiness = payload.readiness || {};
    const checks = readiness.model_checks || [];
    const bias = checks.find((item) => item.id === "validation_bias") || {};
    const interval = Array.isArray(bias.threshold)
      ? `${modelMetric(bias.threshold[0])}–${modelMetric(bias.threshold[1])}`
      : "未知";
    const state = [
      `data_ready=${readiness.data_ready ? "true" : "false"}`,
      `model_validated=${readiness.model_validated ? "true" : "false"}`,
    ].join("、");
    return `${state}；bias ${modelMetric(bias.value)}，驗收區間 ${interval}。`;
  };

  async function renderModels() {
    const root = pageRoot("models");
    root.innerHTML = '<div class="empty">載入模型目錄…</div>';
    try {
      const payload = await api("/api/models");
      state.models = payload;
      const models = payload.models || [];
      if (!models.length) {
        root.innerHTML = '<div class="empty">尚無模型</div>';
        return;
      }
      if (!models.some((item) => item.id === state.modelTab)) {
        state.modelTab = models[0].id;
      }
      root.innerHTML = `
        <div class="models-shell">
          <section class="models-head">
            <div>
              <span class="stage-badge doing">MODEL CATALOG · READ ONLY</span>
              <h2>先選模型，再看它如何由原始資料算出風險。</h2>
              <p>上方按鈕切換模型；下方先說明結構與公式，再用最新月資料逐步代入 w、X、F、D，算出 σ²ₚ。數字由 report 自動讀取，未通過的模型會明確標示。</p>
            </div>
            <div class="models-head-meta">
              <div><span>data_ready</span><strong class="${payload.readiness?.data_ready ? "ok" : "warn"}">${payload.readiness?.data_ready ? "true" : "false"}</strong><small>資料條件</small></div>
              <div><span>model_validated</span><strong class="${payload.readiness?.model_validated ? "ok" : "warn"}">${payload.readiness?.model_validated ? "true" : "false"}</strong><small>bias 驗收</small></div>
              <div><span>gap flags</span><strong>${Number(payload.open_flags || 0).toLocaleString()}</strong><small>open，已排除</small></div>
              <div><span>模型數</span><strong>${models.length}</strong><small>風險模型＋基準</small></div>
            </div>
          </section>
          <section class="models-switcher" role="tablist" aria-label="模型選擇">
            ${models.map((model) => modelTabButton(model, model.id === state.modelTab)).join("")}
          </section>
          <section class="models-detail" id="models-detail"></section>
          <div class="config-banner risk-caveat"><span>!</span><div><strong>未通過不是 bug，是驗收結果。</strong>${modelCaveat(payload)} 不得作正式風險預測或最佳化。</div></div>
        </div>`;
      bindModelTabs();
      paintModelDetail();
      renderMath(root);
    } catch (error) {
      renderError(root, error);
    }
  }

  function modelTabButton(model, active) {
    return `<button type="button" class="model-tab ${active ? "active" : ""}" data-model-tab="${esc(model.id)}" role="tab" aria-selected="${active ? "true" : "false"}">
      <strong>${esc(model.name)}</strong>
    </button>`;
  }

  function bindModelTabs() {
    $$(".model-tab").forEach((button) => {
      button.addEventListener("click", () => {
        const id = button.dataset.modelTab;
        if (!id || id === state.modelTab) return;
        state.modelTab = id;
        $$(".model-tab").forEach((item) => {
          const active = item.dataset.modelTab === id;
          item.classList.toggle("active", active);
          item.setAttribute("aria-selected", active ? "true" : "false");
        });
        paintModelDetail();
      });
    });
  }

  function modelMetricRows(model) {
    const metrics = model.metrics || {};
    const hasInterval =
      metrics.lower !== null && metrics.lower !== undefined &&
      metrics.upper !== null && metrics.upper !== undefined;
    const isBaseline = model.type === "baseline";
    return [
      ["bias", modelMetric(metrics.bias), hasInterval ? `${modelMetric(metrics.lower)}–${modelMetric(metrics.upper)}` : "—"],
      ...(isBaseline
        ? []
        : [
            ["市值加權 bias", modelMetric(metrics.cap_bias), "—"],
            ["隨機組合中位數", modelMetric(metrics.random_median), "—"],
            ["平均檔數", modelMetric(metrics.mean_obs, 1), "—"],
            ["平均 R²", modelMetric(metrics.mean_r2), "—"],
          ]),
      [isBaseline ? "月數（共同子集）" : "月數", isBaseline ? (metrics.months ? String(metrics.months) : "未知") : (metrics.months_total ? String(metrics.months_total) : "未知"), "—"],
    ].filter(([label, value]) => value !== "未知" || label === "bias");
  }

  function paintModelDetail() {
    const root = $("#models-detail");
    const model = modelById(state.modelTab);
    if (!root || !model) return;
    const status = modelStatusClass(model.status);
    const isBaseline = model.type === "baseline";
    const metricRows = modelMetricRows(model);
    const factors = (model.factors || []).map((item) => `<span class="model-chip">${esc(item)}</span>`).join("") || '<span class="model-chip">無</span>';
    const inputs = (model.inputs || []).map((item) => `<span class="model-chip">${esc(item)}</span>`).join("") || '<span class="model-chip">無</span>';
    const limitations = (model.limitations || []).map((item) => `<li>${esc(item)}</li>`).join("") || "<li>未知</li>";
    const useCases = (model.use_cases || []).map((item) => `<li>${esc(item)}</li>`).join("");
    const symbols = (model.formula_symbols || [])
      .map((item) => `<div><dt>${esc(item.symbol || "")}</dt><dd>${esc(item.meaning || "")}</dd></div>`)
      .join("");
    root.innerHTML = `
      <section class="panel model-detail-head">
        <div class="model-detail-title">
          <div>
            <span class="model-type">${esc(model.type || "model")}</span>
            <h3><span class="model-tip-target" data-model-tip="${esc(model.id)}" data-tip-kind="name" tabindex="0">${esc(model.name)}</span> <small>${esc(model.version || "")}</small></h3>
          </div>
          <span class="pill ${status}">${esc(model.status_label || MODEL_STATUS_LABELS[model.status] || model.status)}</span>
        </div>
        <div class="model-meta-line">
          <span>snapshot <code>${esc(model.snapshot_id || "未知")}</code></span>
          ${isBaseline
            ? '<span>baseline · 僅作風險預測對照</span>'
            : `<span>data_ready <b class="${model.data_ready ? "ok" : "warn"}">${model.data_ready ? "true" : "false"}</b></span>
               <span>model_validated <b class="${model.model_validated ? "ok" : "warn"}">${model.model_validated ? "true" : "false"}</b></span>`}
        </div>
        <div class="model-metrics">
          ${metricRows.map(([label, value, extra]) => `<div><span>${esc(label)}</span><b>${esc(value)}</b>${extra !== "—" ? `<small>${esc(extra)}</small>` : ""}</div>`).join("")}
        </div>
      </section>

      <div class="models-detail-top">
        <section class="panel">
          <div class="panel-head">
            <div><h3>模型概念與公式</h3><p>先定義每個符號與矩陣方向，再進入實際代入。</p></div>
            <span class="mono">${esc(model.id)}</span>
          </div>
          <p class="model-concept">${esc(model.concept || "尚未撰寫")}</p>
          <div class="model-formula model-tip-target" data-model-tip="${esc(model.id)}" data-tip-kind="formula" tabindex="0" aria-label="公式說明">
            <span data-katex="${esc(model.formula || "")}">${esc(model.formula || "未知")}</span>
            ${model.formula_hint ? `<small class="model-formula-hint">${esc(model.formula_hint)}</small>` : ""}
          </div>
          ${model.formula_note ? `<p class="model-formula-note">${esc(model.formula_note)}</p>` : ""}
          ${symbols ? `<dl class="model-symbols" aria-label="符號與矩陣維度">${symbols}</dl>` : ""}
          ${useCases ? `<div class="model-section"><span>使用場景</span><ul class="model-limitations">${useCases}</ul></div>` : ""}
        </section>

        <aside class="models-detail-side">
          <section class="panel model-side-card">
            <div class="panel-head"><div><h3>因子</h3><p>X 的欄位</p></div></div>
            <div class="model-chips">${factors}</div>
            <div class="model-section"><span>輸入</span><div class="model-chips">${inputs}</div></div>
          </section>
          <section class="panel model-side-card">
            <div class="panel-head"><div><h3>限制</h3><p>未通過前不得正式使用</p></div></div>
            <ul class="model-limitations">${limitations}</ul>
          </section>
          <section class="panel model-side-card">
            <div class="panel-head"><div><h3>報告</h3><p>數字來源</p></div></div>
            <code class="model-report">${esc(model.report_path || "未知")}</code>
            <details class="model-rationale">
              <summary>設計理由</summary>
              <pre>${esc(model.rationale || "尚未撰寫")}</pre>
            </details>
          </section>
        </aside>
      </div>

      <section class="panel" id="model-worked">
        <div class="panel-head">
          <div><h3>實際代入：由原始資料到 σ²ₚ</h3><p>用報告最後一個月的資料排列 w、X、F、D，逐步做矩陣乘法；不是只給通式。</p></div>
          <span class="mono">WORKED EXAMPLE</span>
        </div>
        <div id="model-worked-body" class="worked-body"><div class="empty">載入實際代入資料…</div></div>
      </section>`;
    renderMath(root);
    loadModelWorked(model.id);
  }

  function paintWorkedExample(payload) {
    const target = $("#model-worked-body");
    if (!target) return;
    target.innerHTML = renderWorkedExample(payload);
    renderMath(target);
    bindWorkedInteractions();
  }

  async function loadModelWorked(modelId) {
    const body = $("#model-worked-body");
    if (!body) return;
    if (state.modelWorked[modelId]) {
      paintWorkedExample(state.modelWorked[modelId]);
      return;
    }
    if (state.modelWorkedErrors[modelId]) {
      body.innerHTML = `<div class="empty">${esc(state.modelWorkedErrors[modelId])}</div>`;
      return;
    }
    body.innerHTML = '<div class="empty">載入實際代入資料…</div>';
    try {
      const payload = await api(`/api/models/${encodeURIComponent(modelId)}/worked-example`);
      state.modelWorked[modelId] = payload;
      if (state.modelTab === modelId) {
        paintWorkedExample(payload);
      }
    } catch (error) {
      state.modelWorkedErrors[modelId] = error.message;
      if (state.modelTab === modelId && $("#model-worked-body")) {
        $("#model-worked-body").innerHTML = `<div class="empty">${esc(error.message)}</div>`;
      }
    }
  }

  function workedHead(example, title) {
    const badges = [
      example.as_of ? `<span class="pill default">${esc(example.as_of)}</span>` : "",
      example.n_stocks ? `<span class="pill default">N=${esc(example.n_stocks)}</span>` : "",
      example.n_factors ? `<span class="pill default">K=${esc(example.n_factors)}</span>` : "",
      example.window_months ? `<span class="pill default">T=${esc(example.window_months)}</span>` : "",
      example.exposure_as_of ? `<span class="pill default">曝露 ${esc(example.exposure_as_of)}</span>` : "",
    ].filter(Boolean).join("");
    const csv = example.exposure_csv
      ? `完整 X 可<a href="/${esc(example.exposure_csv)}" target="_blank" rel="noreferrer">下載 CSV</a> 驗算。`
      : "";
    return `<div class="worked-head">
      <div>
        <span class="worked-kicker">ACTUAL SUBSTITUTION</span>
        <h4>${esc(title)}</h4>
        <p class="worked-lead">下列數字由本機 snapshot 重算，不是示意圖。${csv}</p>
      </div>
      <div class="worked-badges">${badges}</div>
    </div>`;
  }

  function workedLineage(example) {
    const items = example.lineage || [];
    if (!items.length) return "";
    return `<div class="worked-lineage">${items.map((item, index) => `<div><span>${String(index + 1).padStart(2, "0")} ${esc(item.step)}</span><p>${esc(item.detail)}</p></div>`).join("")}</div>`;
  }

  function workedWeights(example, step, title, note) {
    const weights = example.weights || {};
    const hasAlt = weights.alt_sum !== null && weights.alt_sum !== undefined;
    const rows = (weights.top || []).map((row) => `<tr><td class="nowrap">${esc(row.stock_id)} ${esc(row.name)}</td><td>${esc(row.industry)}</td><td class="num">${pct(row.weight, 2)}</td>${hasAlt ? `<td class="num">${row.alt_weight === null || row.alt_weight === undefined ? "—" : pct(row.alt_weight, 2)}</td>` : ""}</tr>`).join("");
    const others = weights.others || {};
    return `<div class="worked-block">
      <div class="worked-block-head"><span class="worked-step">${esc(step)}</span><div><h5>${esc(title)}</h5><p class="worked-note">${note}${hasAlt ? " 右欄是同一組股票的市值權重，只作對照；實際計算用左欄等權。" : ""}</p></div></div>
      <div class="worked-table-wrap"><table class="worked-table">
        <thead><tr><th>股票</th><th>產業</th><th class="num">w_i</th>${hasAlt ? '<th class="num">市值 w（對照）</th>' : ""}</tr></thead>
        <tbody>${rows}
          <tr><td colspan="2">其餘 ${esc(others.count ?? 0)} 檔</td><td class="num">${pct(others.weight, 2)}</td>${hasAlt ? `<td class="num">${pct(others.alt_weight, 2)}</td>` : ""}</tr>
          <tr><td colspan="2"><strong>Σ w_i</strong></td><td class="num"><strong>${pct(weights.sum, 2)}</strong></td>${hasAlt ? `<td class="num"><strong>${pct(weights.alt_sum, 2)}</strong></td>` : ""}</tr>
        </tbody>
      </table></div>
    </div>`;
  }

  const transposeMatrix = (matrix) => (matrix.length ? matrix[0].map((_, column) => matrix.map((row) => row[column])) : []);

  function svgMatrixBlock({ x, y, values, title, dims, cellW = 58, cellH = 26, accent = "#5eead4", titleY = null, truncatedRows = false, truncatedCols = false }) {
    const rows = values.length;
    const cols = values[0]?.length || 1;
    const ellipsisW = truncatedCols ? 22 : 0;
    const ellipsisH = truncatedRows ? 18 : 0;
    const gridW = cols * cellW + ellipsisW;
    const gridH = rows * cellH + ellipsisH;
    const labelY = titleY === null ? y : titleY;
    const cells = values.map((row, rowIndex) => row.map((value, columnIndex) => {
      const cellX = x + columnIndex * cellW;
      const cellY = y + rowIndex * cellH;
      return `<rect x="${cellX}" y="${cellY}" width="${cellW}" height="${cellH}" fill="rgba(255,255,255,.03)" stroke="rgba(148,163,184,.22)"/>` +
        `<text x="${cellX + cellW / 2}" y="${cellY + cellH / 2 + 4}" text-anchor="middle" class="matrix-value">${esc(value)}</text>`;
    }).join("")).join("");
    const columnDots = truncatedCols
      ? values.map((_, rowIndex) => {
          const cellX = x + cols * cellW;
          const cellY = y + rowIndex * cellH;
          return `<rect x="${cellX}" y="${cellY}" width="${ellipsisW}" height="${cellH}" fill="rgba(255,255,255,.015)" stroke="rgba(148,163,184,.14)"/>` +
            `<text x="${cellX + ellipsisW / 2}" y="${cellY + cellH / 2 + 4}" text-anchor="middle" class="matrix-ellipsis">…</text>`;
        }).join("")
      : "";
    const rowDots = truncatedRows
      ? `<rect x="${x}" y="${y + rows * cellH}" width="${gridW}" height="${ellipsisH}" fill="rgba(255,255,255,.015)" stroke="rgba(148,163,184,.14)"/>` +
        `<text x="${x + gridW / 2}" y="${y + rows * cellH + ellipsisH / 2 + 4}" text-anchor="middle" class="matrix-ellipsis">⋮</text>`
      : "";
    return `<g class="matrix-block">
      <text x="${x + gridW / 2}" y="${labelY - 32}" text-anchor="middle" class="matrix-title">${esc(title)}</text>
      <text x="${x + gridW / 2}" y="${labelY - 14}" text-anchor="middle" class="matrix-dims">${esc(dims)}</text>
      <path d="M ${x - 7} ${y} h -5 v ${gridH} h 5" fill="none" stroke="${accent}" stroke-width="1.4"/>
      <path d="M ${x + gridW + 7} ${y} h 5 v ${gridH} h -5" fill="none" stroke="${accent}" stroke-width="1.4"/>
      ${cells}${columnDots}${rowDots}
    </g>`;
  }

  function svgOperator(x, y, text = "×") {
    return `<text x="${x}" y="${y}" text-anchor="middle" class="matrix-op">${esc(text)}</text>`;
  }

  function svgResultBox({ x, y, width, label, value, sub }) {
    return `<g>
      <rect x="${x}" y="${y}" width="${width}" height="92" rx="10" fill="rgba(251,191,36,.04)" stroke="rgba(251,191,36,.28)"/>
      <text x="${x + 14}" y="${y + 24}" class="matrix-result-label">${esc(label)}</text>
      <text x="${x + 14}" y="${y + 55}" class="matrix-result-value">${esc(value)}</text>
      <text x="${x + 14}" y="${y + 77}" class="matrix-dims">${esc(sub)}</text>
    </g>`;
  }

  function matrixFigureShell(svg, katex, caption, notes = []) {
    const noteHtml = notes.length
      ? `<div class="matrix-notes"><span class="matrix-notes-label">化簡式</span><div class="matrix-notes-row">${notes.map((note) => `<div class="matrix-note" data-katex="${esc(note)}"></div>`).join("")}</div></div>`
      : "";
    return `<div class="matrix-figure" data-matrix-figure>
      <div class="matrix-toolbar">
        <strong>矩陣實際代入圖</strong>
        <div class="matrix-actions">
          <button type="button" class="matrix-open" data-matrix-open="tab">新分頁</button>
          <button type="button" class="matrix-open" data-matrix-open="modal">放大檢視</button>
          <div class="matrix-zoom">
            <button type="button" data-matrix-zoom="-1" aria-label="縮小">−</button>
            <span data-matrix-zoom-label>100%</span>
            <button type="button" data-matrix-zoom="1" aria-label="放大">＋</button>
            <button type="button" data-matrix-zoom="reset">重設</button>
          </div>
        </div>
      </div>
      <div class="matrix-katex" data-katex="${esc(katex)}"></div>
      <div class="matrix-stage">
        <div class="matrix-canvas">
          <svg class="matrix-svg" viewBox="0 0 1680 720" role="img" aria-label="矩陣實際代入圖">${svg}</svg>
        </div>
      </div>
      ${noteHtml}
      <p class="matrix-caption">${caption}</p>
    </div>`;
  }

  function renderFactorMatrixFigure(example) {
    const n = example.n_stocks;
    const k = example.n_factors;
    const weights = (example.weights?.top || []).slice(0, 4).map((row) => fmtSmall(row.weight, 5));
    const xRows = (example.exposure_rows || []).slice(0, 4);
    const xCols = (example.factor_names || []).slice(0, 4);
    const xValues = xRows.map((row) => xCols.map((_, index) => fmtSmall((row.values || [])[index], 3)));
    const fValues = (example.factor_cov?.values || []).slice(0, 4).map((row) => row.slice(0, 4).map((value) => fmtSmall(value, 5)));
    const xtValues = transposeMatrix(xValues);
    const diagonal = (example.specific?.top || []).slice(0, 4).map((row) => fmtSmall(row.specific_variance, 5));
    const dValues = diagonal.map((value, row) => diagonal.map((_, column) => (row === column ? value : "0")));
    const wColumn = weights.map((value) => [value]);
    const steps = example.steps || {};
    const y1 = 150;
    const y2 = 460;
    const factorBlocks = [
      svgMatrixBlock({ x: 90, y: y1 + 48, values: [weights], title: "wᵀ", dims: `1×${n} · 每欄一檔`, cellW: 64, truncatedCols: true }),
      svgOperator(384, y1 + 67),
      svgMatrixBlock({ x: 400, y: y1, values: xValues, title: "X", dims: `${n}×${k} · 列個股／欄因子`, truncatedRows: true, truncatedCols: true }),
      svgOperator(670, y1 + 67),
      svgMatrixBlock({ x: 686, y: y1, values: fValues, title: "F", dims: `${k}×${k} · 列／欄因子`, truncatedRows: true, truncatedCols: true }),
      svgOperator(956, y1 + 67),
      svgMatrixBlock({ x: 972, y: y1, values: xtValues, title: "Xᵀ", dims: `${k}×${n} · 列因子／欄個股`, truncatedRows: true, truncatedCols: true }),
      svgOperator(1242, y1 + 67),
      svgMatrixBlock({ x: 1258, y: y1, values: wColumn, title: "w", dims: `${n}×1 · 每列一檔`, cellW: 64, truncatedRows: true }),
      svgOperator(1338, y1 + 67, "="),
      svgResultBox({ x: 1354, y: y1 + 15, width: 235, label: "wᵀXFXᵀw", value: fmtSmall(steps.factor_variance), sub: "共同因子變異" }),
    ].join("");
    const specificBlocks = [
      `<text x="90" y="${y2 + 67}" class="matrix-row-label">特異風險</text>`,
      svgMatrixBlock({ x: 376, y: y2 + 48, values: [weights], title: "wᵀ", dims: `1×${n} · 每欄一檔`, cellW: 64, truncatedCols: true }),
      svgOperator(670, y2 + 67),
      svgMatrixBlock({ x: 686, y: y2, values: dValues, title: "D", dims: `${n}×${n} · 對角 d_i`, truncatedRows: true, truncatedCols: true }),
      svgOperator(956, y2 + 67),
      svgMatrixBlock({ x: 972, y: y2, values: wColumn, title: "w", dims: `${n}×1 · 每列一檔`, cellW: 64, truncatedRows: true }),
      svgOperator(1052, y2 + 67, "="),
      svgResultBox({ x: 1068, y: y2 + 15, width: 235, label: "wᵀDw", value: fmtSmall(steps.specific_variance), sub: "特異變異" }),
    ].join("");
    const summary = `<rect x="90" y="628" width="1540" height="62" rx="10" fill="rgba(94,234,212,.04)" stroke="rgba(94,234,212,.22)"/>
      <text x="110" y="653" class="matrix-summary">σ²ₚ = ${fmtSmall(steps.factor_variance)} + ${fmtSmall(steps.specific_variance)} = ${fmtSmall(steps.total_variance)}</text>
      <text x="110" y="676" class="matrix-dims">σₚ = √${fmtSmall(steps.total_variance)} = ${pct(steps.total_vol_monthly, 2)}／月（年化 ${pct(steps.total_vol_annual, 2)}）</text>`;
    const svg = `<text x="90" y="100" class="matrix-row-label">共同因子風險</text>${factorBlocks}${specificBlocks}${summary}`;
    const caption = `圖中每個矩陣只列前 4 列／欄，矩陣內的 …／⋮ 表示省略的列或欄；沒有省略的乘項。右側數值為完整 ${n}×${k} 矩陣的計算結果。可按右上角放大／縮小，不影響頁面其他內容。`;
    return matrixFigureShell(
      svg,
      "\\sigma_p^2 = \\mathbf{w}^{\\top} X F X^{\\top}\\mathbf{w} + \\mathbf{w}^{\\top} D\\mathbf{w}",
      caption,
      [
        `\\sum_{i=1}^{${n}} w_i = w_1 + \\cdots + w_{${n}} = 1`,
        `(X^{\\top}w)_k = \\sum_{i=1}^{${n}} x_{i,k} w_i`,
        `w^{\\top}Dw = \\sum_{i=1}^{${n}} w_i^2 d_i`,
        `w^{\\top}XFX^{\\top}w = \\sum_{k=1}^{${k}} e_k (Fe)_k,\\quad e = X^{\\top}w`,
      ],
    );
  }

  function renderLedoitMatrixFigure(example) {
    const n = example.n_stocks;
    const sample = (example.sample_cov?.values || []).slice(0, 4).map((row) => row.slice(0, 4).map((value) => fmtSmall(value, 5)));
    const lw = (example.lw_cov?.values || []).slice(0, 4).map((row) => row.slice(0, 4).map((value) => fmtSmall(value, 5)));
    const identity = Array.from({ length: 4 }, (_, row) => Array.from({ length: 4 }, (_, column) => (row === column ? "1" : "0")));
    const steps = example.steps || {};
    const y = 280;
    const blocks = [
      svgMatrixBlock({ x: 244, y, values: sample, title: "(1−δ)S", dims: `${n}×${n} · 樣本 covariance`, truncatedRows: true, truncatedCols: true }),
      svgOperator(528, y + 67, "+"),
      svgMatrixBlock({ x: 558, y, values: identity, title: "δμI", dims: `${n}×${n} · 單位矩陣`, truncatedRows: true, truncatedCols: true }),
      svgOperator(842, y + 67, "="),
      svgMatrixBlock({ x: 872, y, values: lw, title: "Σ_LW", dims: `${n}×${n} · 收縮後`, truncatedRows: true, truncatedCols: true }),
      svgResultBox({ x: 1186, y: y + 15, width: 250, label: "wᵀΣ_LWw", value: fmtSmall(steps.lw_variance), sub: `δ=${fmtSmall(example.shrinkage, 4)} · μ=${fmtSmall(example.mu, 6)}` }),
    ].join("");
    const summary = `<rect x="244" y="600" width="1192" height="62" rx="10" fill="rgba(94,234,212,.04)" stroke="rgba(94,234,212,.22)"/>
      <text x="264" y="625" class="matrix-summary">Σ_LW = ${fmtSmall(steps.one_minus_delta)}·S + ${fmtSmall(steps.delta_mu)}·I</text>
      <text x="264" y="648" class="matrix-dims">σ = √${fmtSmall(steps.lw_variance)} = ${pct(steps.vol_monthly, 2)}／月（年化 ${pct(steps.vol_annual, 2)}）</text>`;
    const svg = `<text x="244" y="150" class="matrix-row-label">收縮：樣本 covariance 向 μI 拉近</text>${blocks}${summary}`;
    return matrixFigureShell(
      svg,
      "\\Sigma_{LW} = (1-\\delta) S + \\delta\\,\\mu I",
      `圖中 S、I、Σ_LW 只列前 4 列／欄，矩陣內的 …／⋮ 表示省略；右側 wᵀΣ_LWw 與 σ 用完整 ${n}×${n} 矩陣計算。`,
      [
        `\\Sigma_{LW} = (1-\\delta)S + \\delta\\mu I`,
        `w^{\\top}\\Sigma_{LW}w = \\sum_{i=1}^{${n}}\\sum_{j=1}^{${n}} w_i \\Sigma_{ij} w_j`,
      ],
    );
  }

  function renderHistoricalMatrixFigure(example) {
    const n = example.n_stocks;
    const vector = example.vector || [];
    const weights = vector.map((row) => fmtSmall(row.weight, 5));
    const returns = vector.map((row) => pct(row.return, 2, true));
    const y = 280;
    const blocks = [
      svgMatrixBlock({ x: 460, y: y + 48, values: [weights], title: "wᵀ", dims: `1×${n} · 每欄一檔`, cellW: 76, truncatedCols: true }),
      svgOperator(811, y + 67),
      svgMatrixBlock({ x: 836, y, values: returns.map((value) => [value]), title: "r_t", dims: `${n}×1 · 最近一個月`, cellW: 84, truncatedRows: true }),
      svgOperator(945, y + 67, "="),
      svgResultBox({ x: 970, y: y + 15, width: 250, label: "wᵀr_t（最近月）", value: pct((example.monthly_returns || []).slice(-1)[0]?.return, 2, true), sub: "單月組合報酬" }),
    ].join("");
    const summary = `<rect x="460" y="600" width="760" height="62" rx="10" fill="rgba(94,234,212,.04)" stroke="rgba(94,234,212,.22)"/>
      <text x="480" y="625" class="matrix-summary">σ = std(wᵀr_t, t−59…t) = ${pct(example.steps?.std, 2)}／月</text>
      <text x="480" y="648" class="matrix-dims">年化 ${pct(example.steps?.vol_annual, 2)}；60 個月，ddof=1</text>`;
    const svg = `<text x="460" y="150" class="matrix-row-label">每月算一次 wᵀr_t，再對 60 個月取標準差</text>${blocks}${summary}`;
    return matrixFigureShell(
      svg,
      "\\sigma = \\operatorname{std}_{t-59:t}\\left(\\mathbf{w}^{\\top}\\mathbf{r}_t\\right)",
      `wᵀr_t 圖示只列最近月的 4 檔股票，矩陣內的 …／⋮ 表示省略；σ 用完整 ${n} 檔、${example.window_months} 個月計算。`,
      [
        `w^{\\top}r_t = \\sum_{i=1}^{${n}} w_i r_{i,t}`,
        `\\sigma = \\operatorname{std}_{t-59:t}\\left(w^{\\top}r_t\\right)`,
      ],
    );
  }

  function renderMatrixFigure(example) {
    if (example.kind === "factor") return renderFactorMatrixFigure(example);
    if (example.kind === "ledoit_wolf") return renderLedoitMatrixFigure(example);
    if (example.kind === "historical") return renderHistoricalMatrixFigure(example);
    return "";
  }

  function initMatrixViewer(root) {
    if (!root || root.dataset.matrixBound === "1") return;
    const stage = root.querySelector(".matrix-stage");
    const svg = root.querySelector("svg.matrix-svg");
    const label = root.querySelector("[data-matrix-zoom-label]");
    if (!stage || !svg) return;
    root.dataset.matrixBound = "1";
    const box = svg.viewBox.baseVal;
    const baseW = box.width || 1680;
    const baseH = box.height || 720;
    if (!root.dataset.matrixBaseViewBox) {
      root.dataset.matrixBaseViewBox = svg.getAttribute("viewBox") || `0 0 ${baseW} ${baseH}`;
    }
    const state = { x: 0, y: 0, w: baseW, h: baseH };
    const clamp = (value, minimum, maximum) => Math.min(maximum, Math.max(minimum, value));
    const apply = () => {
      svg.setAttribute("viewBox", `${state.x} ${state.y} ${state.w} ${state.h}`);
      if (label) label.textContent = `${Math.round((baseW / state.w) * 100)}%`;
    };
    const metrics = () => {
      const rect = svg.getBoundingClientRect();
      const scale = Math.min(rect.width / state.w, rect.height / state.h);
      const offsetX = (rect.width - state.w * scale) / 2;
      const offsetY = (rect.height - state.h * scale) / 2;
      return { rect, scale, offsetX, offsetY };
    };
    const center = () => {
      state.x = 0;
      state.y = 0;
      state.w = baseW;
      state.h = baseH;
      apply();
    };
    const zoomAt = (clientX, clientY, factor) => {
      const { rect, scale, offsetX, offsetY } = metrics();
      const svgX = state.x + (clientX - rect.left - offsetX) / scale;
      const svgY = state.y + (clientY - rect.top - offsetY) / scale;
      const nextW = clamp(state.w / factor, baseW / 4, baseW);
      const nextH = baseH * (nextW / baseW);
      if (nextW === state.w) return;
      state.x = clamp(svgX - (svgX - state.x) * (nextW / state.w), 0, baseW - nextW);
      state.y = clamp(svgY - (svgY - state.y) * (nextH / state.h), 0, baseH - nextH);
      state.w = nextW;
      state.h = nextH;
      apply();
    };
    stage.addEventListener("wheel", (event) => {
      event.preventDefault();
      zoomAt(event.clientX, event.clientY, event.deltaY < 0 ? 1.12 : 1 / 1.12);
    }, { passive: false });
    let drag = null;
    stage.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      const { scale } = metrics();
      drag = {
        id: event.pointerId,
        x: event.clientX,
        y: event.clientY,
        startX: state.x,
        startY: state.y,
        scale,
      };
      stage.setPointerCapture(event.pointerId);
      stage.classList.add("dragging");
    });
    stage.addEventListener("pointermove", (event) => {
      if (!drag || event.pointerId !== drag.id) return;
      state.x = clamp(drag.startX - (event.clientX - drag.x) / drag.scale, 0, baseW - state.w);
      state.y = clamp(drag.startY - (event.clientY - drag.y) / drag.scale, 0, baseH - state.h);
      apply();
    });
    const endDrag = (event) => {
      if (!drag || event.pointerId !== drag.id) return;
      drag = null;
      stage.classList.remove("dragging");
      if (stage.hasPointerCapture(event.pointerId)) stage.releasePointerCapture(event.pointerId);
    };
    stage.addEventListener("pointerup", endDrag);
    stage.addEventListener("pointercancel", endDrag);
    root.querySelectorAll("[data-matrix-zoom]").forEach((button) => {
      button.addEventListener("click", () => {
        const action = button.dataset.matrixZoom;
        if (action === "reset") {
          center();
          return;
        }
        const rect = stage.getBoundingClientRect();
        zoomAt(rect.left + rect.width / 2, rect.top + rect.height / 2, Number(action) > 0 ? 1.2 : 1 / 1.2);
      });
    });
    center();
  }

  let matrixModal = null;

  function closeMatrixModal() {
    if (!matrixModal) return;
    matrixModal.remove();
    matrixModal = null;
    document.body.classList.remove("matrix-modal-open");
    document.removeEventListener("keydown", matrixModalEscape);
  }

  function matrixModalEscape(event) {
    if (event.key === "Escape") closeMatrixModal();
  }

  function openMatrixModal(figure) {
    closeMatrixModal();
    const overlay = document.createElement("div");
    overlay.className = "matrix-modal";
    overlay.innerHTML = `
      <div class="matrix-modal-shell" role="dialog" aria-modal="true" aria-label="矩陣實際代入圖">
        <div class="matrix-modal-head">
          <div><strong>矩陣實際代入圖</strong><small>滾輪縮放 · 按住拖移</small></div>
          <div class="matrix-modal-actions">
            <button type="button" data-matrix-modal-tab>新分頁</button>
            <button type="button" data-matrix-modal-close>關閉</button>
          </div>
        </div>
        <div class="matrix-modal-body"></div>
      </div>`;
    const clone = figure.cloneNode(true);
    clone.removeAttribute("data-matrix-bound");
    clone.querySelectorAll("[data-matrix-open]").forEach((button) => button.remove());
    const cloneSvg = clone.querySelector("svg.matrix-svg");
    if (cloneSvg) {
      cloneSvg.setAttribute("viewBox", figure.dataset.matrixBaseViewBox || "0 0 1680 720");
    }
    overlay.querySelector(".matrix-modal-body").appendChild(clone);
    document.body.appendChild(overlay);
    document.body.classList.add("matrix-modal-open");
    matrixModal = overlay;
    initMatrixViewer(clone);
    overlay.querySelector("[data-matrix-modal-close]").addEventListener("click", closeMatrixModal);
    overlay.querySelector("[data-matrix-modal-tab]").addEventListener("click", () => openMatrixNewTab(clone));
    overlay.addEventListener("click", (event) => {
      if (event.target === overlay) closeMatrixModal();
    });
    document.addEventListener("keydown", matrixModalEscape);
  }

  function openMatrixNewTab(figure) {
    const svg = figure.querySelector("svg.matrix-svg");
    if (!svg) return;
    const baseViewBox = figure.dataset.matrixBaseViewBox || "0 0 1680 720";
    const svgClone = svg.cloneNode(true);
    svgClone.setAttribute("viewBox", baseViewBox);
    const katexNode = figure.querySelector(".matrix-katex");
    const katexHtml = katexNode
      ? (katexNode.dataset.katexRendered === "1" ? katexNode.innerHTML : esc(katexNode.textContent || ""))
      : "";
    const notesNode = figure.querySelector(".matrix-notes");
    const notesHtml = notesNode ? notesNode.innerHTML : "";
    const caption = figure.querySelector(".matrix-caption")?.textContent || "";
    const origin = window.location.origin;
    const html = `<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>矩陣實際代入圖</title>
<link rel="stylesheet" href="${origin}/static/vendor/katex/katex.min.css">
<link rel="stylesheet" href="${origin}/static/styles.css">
<style>
  html, body { height: 100%; }
  body { margin: 0; background: #070b10; color: var(--text); overflow: hidden; }
  .matrix-tab-shell { display: flex; flex-direction: column; height: 100vh; }
  .matrix-tab-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 10px 16px; border-bottom: 1px solid var(--border); background: rgba(15,23,42,.96); }
  .matrix-tab-head strong { display: block; font-size: 12px; }
  .matrix-tab-head small { display: block; margin-top: 2px; color: var(--faint); font-size: 9.5px; }
  .matrix-tab-katex { padding: 10px 16px 0; }
  .matrix-tab-stage { position: relative; flex: 1; min-height: 0; overflow: hidden; cursor: grab; touch-action: none; background: radial-gradient(ellipse at 50% 0%, rgba(94,234,212,.05), transparent 60%); }
  .matrix-tab-stage.dragging { cursor: grabbing; }
  .matrix-tab-canvas { position: absolute; inset: 0; }
  .matrix-tab-canvas svg { display: block; width: 100%; height: 100%; }
  .matrix-tab-caption { margin: 0; padding: 8px 16px 12px; border-top: 1px solid var(--border); color: var(--muted); font-size: 10px; line-height: 1.6; }
</style>
</head>
<body>
<div class="matrix-tab-shell">
  <div class="matrix-tab-head">
    <div><strong>矩陣實際代入圖</strong><small>滾輪縮放 · 按住拖移</small></div>
    <div class="matrix-zoom">
      <button type="button" data-zoom="-1" aria-label="縮小">−</button>
      <span id="tab-zoom-label">100%</span>
      <button type="button" data-zoom="1" aria-label="放大">＋</button>
      <button type="button" data-zoom="reset">重設</button>
    </div>
  </div>
  <div class="matrix-tab-katex matrix-katex">${katexHtml}</div>
  <div class="matrix-notes">${notesHtml}</div>
  <div class="matrix-tab-stage" id="tab-stage">
    <div class="matrix-tab-canvas" id="tab-canvas">${svgClone.outerHTML}</div>
  </div>
  <p class="matrix-tab-caption">${esc(caption)}</p>
</div>
<script>
(() => {
  const stage = document.getElementById("tab-stage");
  const svg = document.querySelector("#tab-canvas svg");
  const label = document.getElementById("tab-zoom-label");
  const box = svg.viewBox.baseVal;
  const baseW = box.width || 1680;
  const baseH = box.height || 720;
  const state = { x: 0, y: 0, w: baseW, h: baseH };
  const clamp = (value, minimum, maximum) => Math.min(maximum, Math.max(minimum, value));
  const apply = () => {
    svg.setAttribute("viewBox", state.x + " " + state.y + " " + state.w + " " + state.h);
    label.textContent = Math.round((baseW / state.w) * 100) + "%";
  };
  const metrics = () => {
    const rect = svg.getBoundingClientRect();
    const scale = Math.min(rect.width / state.w, rect.height / state.h);
    const offsetX = (rect.width - state.w * scale) / 2;
    const offsetY = (rect.height - state.h * scale) / 2;
    return { rect: rect, scale: scale, offsetX: offsetX, offsetY: offsetY };
  };
  const center = () => {
    state.x = 0;
    state.y = 0;
    state.w = baseW;
    state.h = baseH;
    apply();
  };
  const zoomAt = (clientX, clientY, factor) => {
    const view = metrics();
    const svgX = state.x + (clientX - view.rect.left - view.offsetX) / view.scale;
    const svgY = state.y + (clientY - view.rect.top - view.offsetY) / view.scale;
    const nextW = clamp(state.w / factor, baseW / 4, baseW);
    const nextH = baseH * (nextW / baseW);
    if (nextW === state.w) return;
    state.x = clamp(svgX - (svgX - state.x) * (nextW / state.w), 0, baseW - nextW);
    state.y = clamp(svgY - (svgY - state.y) * (nextH / state.h), 0, baseH - nextH);
    state.w = nextW;
    state.h = nextH;
    apply();
  };
  stage.addEventListener("wheel", (event) => {
    event.preventDefault();
    zoomAt(event.clientX, event.clientY, event.deltaY < 0 ? 1.12 : 1 / 1.12);
  }, { passive: false });
  let drag = null;
  stage.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    const view = metrics();
    drag = {
      id: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      startX: state.x,
      startY: state.y,
      scale: view.scale,
    };
    stage.setPointerCapture(event.pointerId);
    stage.classList.add("dragging");
  });
  stage.addEventListener("pointermove", (event) => {
    if (!drag || event.pointerId !== drag.id) return;
    state.x = clamp(drag.startX - (event.clientX - drag.x) / drag.scale, 0, baseW - state.w);
    state.y = clamp(drag.startY - (event.clientY - drag.y) / drag.scale, 0, baseH - state.h);
    apply();
  });
  const end = (event) => {
    if (!drag || event.pointerId !== drag.id) return;
    drag = null;
    stage.classList.remove("dragging");
    if (stage.hasPointerCapture(event.pointerId)) stage.releasePointerCapture(event.pointerId);
  };
  stage.addEventListener("pointerup", end);
  stage.addEventListener("pointercancel", end);
  document.querySelectorAll("[data-zoom]").forEach((button) => {
    button.addEventListener("click", () => {
      const action = button.dataset.zoom;
      if (action === "reset") { center(); return; }
      const rect = stage.getBoundingClientRect();
      zoomAt(rect.left + rect.width / 2, rect.top + rect.height / 2, Number(action) > 0 ? 1.2 : 1 / 1.2);
    });
  });
  center();
  window.addEventListener("resize", center);
})();
<\/script>
</body>
</html>`;
    const tab = window.open("", "_blank");
    if (!tab) {
      showToast("瀏覽器阻擋了新分頁，請允許彈出視窗", true);
      return;
    }
    tab.document.open();
    tab.document.write(html);
    tab.document.close();
    tab.focus();
  }

  function bindWorkedInteractions() {
    document.querySelectorAll("#model-worked-body [data-matrix-figure]").forEach((figure) => {
      initMatrixViewer(figure);
      figure.querySelectorAll("[data-matrix-open]").forEach((button) => {
        if (button.dataset.matrixOpenBound === "1") return;
        button.dataset.matrixOpenBound = "1";
        button.addEventListener("click", () => {
          const target = button.closest("[data-matrix-figure]");
          if (!target) return;
          if (button.dataset.matrixOpen === "tab") openMatrixNewTab(target);
          else openMatrixModal(target);
        });
      });
    });
  }

  function renderWorkedExample(payload) {
    const example = payload.example || {};
    if (example.kind === "factor") return renderFactorWorked(example);
    if (example.kind === "ledoit_wolf") return renderLedoitWorked(example);
    if (example.kind === "historical") return renderHistoricalWorked(example);
    return '<div class="empty">此模型尚無實際代入示例。</div>';
  }

  function renderFactorWorked(example) {
    const n = example.n_stocks;
    const k = example.n_factors;
    const factors = example.factor_names || [];
    const previewRows = (example.exposure_rows || []).slice(0, example.exposure_preview_rows || 8);
    const exposureHeader = `<tr><th>股票</th><th>產業</th><th class="num">w</th>${factors.map((factor) => `<th class="num">${esc(factor)}</th>`).join("")}</tr>`;
    const exposureBody = previewRows.map((row) => `<tr><td class="nowrap">${esc(row.stock_id)} ${esc(row.name)}</td><td>${esc(row.industry)}</td><td class="num">${pct(row.weight, 2)}</td>${(row.values || []).map((value) => `<td class="num">${fmtSmall(value, 3)}</td>`).join("")}</tr>`).join("");
    const covNames = example.factor_cov?.factor_names || [];
    const covRows = (example.factor_cov?.values || []).map((row, index) => `<tr><th>${esc(covNames[index])}</th>${row.map((value) => `<td class="num">${fmtSmall(value)}</td>`).join("")}</tr>`).join("");
    const specific = example.specific || {};
    const specificRows = (specific.top || []).map((row) => `<tr><td class="nowrap">${esc(row.stock_id)} ${esc(row.name)}</td><td class="num">${pct(row.weight, 2)}</td><td class="num">${fmtSmall(row.specific_variance)}</td><td class="num">${fmtSmall(row.contribution)}</td><td class="num">${pct(row.share, 1)}</td></tr>`).join("");
    const steps = example.steps || {};
    const eRows = (steps.exposure_vector || []).map((row) => `<tr><td>${esc(row.factor)}</td><td class="num">${fmtSmall(row.value)}</td></tr>`).join("");
    const feRows = (steps.cov_times_exposure || []).map((row) => `<tr><td>${esc(row.factor)}</td><td class="num">${fmtSmall(row.value)}</td></tr>`).join("");
    const contributionRows = (steps.factor_rows || []).map((row) => `<tr><td>${esc(row.factor)}</td><td class="num">${fmtSmall(row.portfolio_exposure)}</td><td class="num">${fmtSmall(row.cov_times_exposure)}</td><td class="num">${fmtSmall(row.contribution)}</td><td class="num">${pct(row.share, 1)}</td></tr>`).join("");
    const weightTitle = `w：投資組合權重（${n}×1）`;
    const weightNote = `示例採等權 w_i = 1/${n}，與 walk-forward 的主要檢定一致。換成市值權重或主動權重時，只換這一欄，X／F／D 不變。`;
    return `
      ${workedHead(example, "把最新月資料排成 w、X、F、D，再逐矩陣算出 σ²ₚ")}
      ${workedLineage(example)}
      ${renderMatrixFigure(example)}

      ${workedWeights(example, "01", weightTitle, weightNote)}

      <div class="worked-block">
        <div class="worked-block-head"><span class="worked-step">02</span><div><h5>X：個股×因子曝露（${n}×${k}）</h5><p class="worked-note">列是個股、欄是因子。style 欄是橫斷面 z-score；產業欄是 0/1 虛擬變數。下表只列前 ${previewRows.length} 列，完整矩陣可下載 CSV。</p></div></div>
        <div class="worked-table-wrap"><table class="worked-table">
          <thead>${exposureHeader}</thead>
          <tbody>${exposureBody}</tbody>
        </table></div>
      </div>

      <div class="worked-block">
        <div class="worked-block-head"><span class="worked-step">03</span><div><h5>F：因子 covariance（${k}×${k}）</h5><p class="worked-note">列與欄都是因子；對角線是因子變異數，非對角線是 covariance。單位為月報酬變異數。</p></div></div>
        <div class="worked-table-wrap"><table class="worked-table">
          <thead><tr><th>因子</th>${covNames.map((name) => `<th class="num">${esc(name)}</th>`).join("")}</tr></thead>
          <tbody>${covRows}</tbody>
        </table></div>
      </div>

      <div class="worked-block">
        <div class="worked-block-head"><span class="worked-step">04</span><div><h5>D：特異變異數（${n}×${n} 對角）</h5><p class="worked-note">D 只有對角線 d_i 有值，其餘為 0；因此 wᵀDw = Σ w_i² d_i。下表按貢獻排序。</p></div></div>
        <div class="worked-table-wrap"><table class="worked-table">
          <thead><tr><th>股票</th><th class="num">w_i</th><th class="num">d_i</th><th class="num">w_i²d_i</th><th class="num">占比</th></tr></thead>
          <tbody>${specificRows}
            <tr><td colspan="3">其餘 ${esc(specific.others?.count ?? 0)} 檔</td><td class="num">${fmtSmall(specific.others?.contribution)}</td><td class="num">—</td></tr>
            <tr><td colspan="3"><strong>Σ w_i²d_i</strong></td><td class="num"><strong>${fmtSmall(steps.specific_variance)}</strong></td><td class="num"><strong>100%</strong></td></tr>
          </tbody>
        </table></div>
      </div>

      <div class="worked-block">
        <div class="worked-block-head"><span class="worked-step">05</span><div><h5>逐步矩陣運算</h5><p class="worked-note">① 先把 X 轉置後乘 w，得到組合的因子曝露；② 再乘 F；③ 與曝露向量內積得到共同因子變異。最後加上 ④ 的特異變異。</p></div></div>
        <div class="worked-vectors">
          <div class="worked-vector-card"><span>① Xᵀw（${k}×1）</span><div class="worked-table-wrap"><table class="worked-table"><thead><tr><th>因子</th><th class="num">曝露</th></tr></thead><tbody>${eRows}</tbody></table></div></div>
          <div class="worked-vector-card"><span>② F(Xᵀw)（${k}×1）</span><div class="worked-table-wrap"><table class="worked-table"><thead><tr><th>因子</th><th class="num">值</th></tr></thead><tbody>${feRows}</tbody></table></div></div>
        </div>
        <div class="worked-table-wrap" style="margin-top:10px"><table class="worked-table">
          <thead><tr><th>③ 因子</th><th class="num">e_k=(Xᵀw)_k</th><th class="num">(Fe)_k</th><th class="num">e_k(Fe)_k</th><th class="num">占共同因子</th></tr></thead>
          <tbody>${contributionRows}
            <tr><td colspan="3"><strong>共同因子變異 eᵀFe</strong></td><td class="num"><strong>${fmtSmall(steps.factor_variance)}</strong></td><td class="num"><strong>100%</strong></td></tr>
          </tbody>
        </table></div>
        <p class="worked-note">因子貢獻可為負（避險效果），所以個別占比可能小於 0 或大於 100%；全部因子加總仍為 100%。</p>
      </div>

      <div class="worked-result">
        <div><span>共同因子變異</span><strong>${fmtSmall(steps.factor_variance)}</strong><small>${pct(steps.factor_share, 2)}</small></div>
        <div><span>特異變異</span><strong>${fmtSmall(steps.specific_variance)}</strong><small>${pct(steps.specific_share, 2)}</small></div>
        <div><span>總變異 σ²ₚ</span><strong>${fmtSmall(steps.total_variance)}</strong><small>月頻</small></div>
        <div><span>月波動 σₚ</span><strong>${pct(steps.total_vol_monthly, 2)}</strong><small>年化 ${pct(steps.total_vol_annual, 2)}</small></div>
      </div>
      <p class="worked-formula-line">σ²ₚ = wᵀXFXᵀw + wᵀDw<br>= ${fmtSmall(steps.factor_variance)} + ${fmtSmall(steps.specific_variance)} = ${fmtSmall(steps.total_variance)}<br>σₚ = √${fmtSmall(steps.total_variance)} = ${pct(steps.total_vol_monthly, 2)}／月（年化 ${pct(steps.total_vol_annual, 2)}）</p>`;
  }

  function workedMatrix(title, stockIds, names, values) {
    const header = `<tr><th>股票</th>${stockIds.map((stock) => `<th class="num">${esc(stock)}</th>`).join("")}</tr>`;
    const rows = values.map((row, index) => `<tr><th>${esc(stockIds[index])} ${esc(names[index] || "")}</th>${row.map((value) => `<td class="num">${fmtSmall(value)}</td>`).join("")}</tr>`).join("");
    return `<div class="worked-matrix-card"><span>${esc(title)}</span><div class="worked-table-wrap"><table class="worked-table"><thead>${header}</thead><tbody>${rows}</tbody></table></div></div>`;
  }

  function renderLedoitWorked(example) {
    const n = example.n_stocks;
    const preview = example.preview_stocks || [];
    const stockIds = preview.map((item) => item.stock_id);
    const names = preview.map((item) => item.name);
    const sample = example.sample_cov || { values: [] };
    const lw = example.lw_cov || { values: [] };
    const steps = example.steps || {};
    const weightTitle = `w：共同子集等權（${n}×1）`;
    const weightNote = `基準比較使用 60 個月完整報酬的共同子集；w_i = 1/${n}。`;
    return `
      ${workedHead(example, "Σ_LW = (1−δ)S + δμI：先看收縮前後矩陣，再算組合變異")}
      ${workedLineage(example)}
      ${renderMatrixFigure(example)}
      ${workedWeights(example, "01", weightTitle, weightNote)}
      <div class="worked-block">
        <div class="worked-block-head"><span class="worked-step">02</span><div><h5>S 與 Σ_LW 預覽（8×8）</h5><p class="worked-note">S 是樣本 covariance；Σ_LW 是把 S 向 μI 收縮後的矩陣。兩者都是 ${n}×${n}，下表只列前 8 檔。</p></div></div>
        <div class="worked-vectors worked-matrices">
          ${workedMatrix("S：樣本 covariance", stockIds, names, sample.values || [])}
          ${workedMatrix("Σ_LW：收縮後 covariance", stockIds, names, lw.values || [])}
        </div>
      </div>
      <div class="worked-block">
        <div class="worked-block-head"><span class="worked-step">03</span><div><h5>收縮參數與組合變異</h5><p class="worked-note">δ 由 Ledoit-Wolf 公式估計；μ 是 S 的平均對角線；I 是 ${n}×${n} 單位矩陣，只有對角線為 1。</p></div></div>
        <div class="worked-result">
          <div><span>δ 收縮強度</span><strong>${fmtSmall(example.shrinkage)}</strong><small>1−δ = ${fmtSmall(steps.one_minus_delta)}</small></div>
          <div><span>μ 平均變異</span><strong>${fmtSmall(example.mu)}</strong><small>trace(S)/N</small></div>
          <div><span>wᵀSw</span><strong>${fmtSmall(steps.sample_variance)}</strong><small>樣本矩陣</small></div>
          <div><span>wᵀΣ_LWw</span><strong>${fmtSmall(steps.lw_variance)}</strong><small>收縮後</small></div>
        </div>
        <p class="worked-formula-line">Σ_LW = (1−δ)S + δμI = ${fmtSmall(steps.one_minus_delta)}·S + ${fmtSmall(steps.delta_mu)}·I<br>wᵀΣ_LWw = ${fmtSmall(steps.lw_variance)}<br>σ = √${fmtSmall(steps.lw_variance)} = ${pct(steps.vol_monthly, 2)}／月（年化 ${pct(steps.vol_annual, 2)}）</p>
      </div>`;
  }

  function renderHistoricalWorked(example) {
    const n = example.n_stocks;
    const steps = example.steps || {};
    const returns = example.monthly_returns || [];
    const preview = returns.slice(-12).reverse();
    const weightTitle = `w：共同子集等權（${n}×1）`;
    const weightNote = `w_i = 1/${n}；每月把 ${n} 檔報酬加總成一個組合報酬純量。`;
    const rows = preview.map((row) => `<tr><td>${esc(row.month)}</td><td class="num">${pct(row.return, 2, true)}</td></tr>`).join("");
    const allRows = returns.map((row) => `<tr><td>${esc(row.month)}</td><td class="num">${pct(row.return, 2, true)}</td></tr>`).join("");
    return `
      ${workedHead(example, "σ = std(wᵀr_t)：把 60 個月的組合報酬直接取標準差")}
      ${workedLineage(example)}
      ${renderMatrixFigure(example)}
      ${workedWeights(example, "01", weightTitle, weightNote)}
      <div class="worked-block">
        <div class="worked-block-head"><span class="worked-step">02</span><div><h5>wᵀr_t：最近 12 個月的組合報酬</h5><p class="worked-note">完整窗期為 60 個月；下表先列最近 12 個月，讓您核對量級。</p></div></div>
        <div class="worked-table-wrap"><table class="worked-table"><thead><tr><th>月份</th><th class="num">組合報酬</th></tr></thead><tbody>${rows}</tbody></table></div>
        <details class="worked-details"><summary>顯示全部 ${returns.length} 個月</summary><div class="worked-table-wrap"><table class="worked-table"><thead><tr><th>月份</th><th class="num">組合報酬</th></tr></thead><tbody>${allRows}</tbody></table></div></details>
      </div>
      <div class="worked-block">
        <div class="worked-block-head"><span class="worked-step">03</span><div><h5>取樣本標準差</h5><p class="worked-note">對 60 個組合報酬取樣本標準差（ddof=1）；不估計因子結構。</p></div></div>
        <div class="worked-result">
          <div><span>平均月報酬</span><strong>${pct(steps.mean, 2, true)}</strong><small>60 個月</small></div>
          <div><span>月波動 σ</span><strong>${pct(steps.std, 2)}</strong><small>ddof=1</small></div>
          <div><span>最小月</span><strong>${pct(steps.min, 2, true)}</strong><small>最差</small></div>
          <div><span>最大月</span><strong>${pct(steps.max, 2, true)}</strong><small>最佳</small></div>
        </div>
        <p class="worked-formula-line">σ = std(wᵀr_t, t−59…t) = ${pct(steps.std, 2)}／月（年化 ${pct(steps.vol_annual, 2)}）</p>
      </div>`;
  }

  async function renderRisk() {
    const root = pageRoot("risk");
    root.innerHTML = '<div class="empty">載入風險模型…</div>';
    try {
      const payload = await api("/api/risk");
      const validation = payload.validation || {};
      const factors = payload.factor_names || [];
      const attribution = payload.attribution || {};
      const checks = [
        ["Barra-style（等權）", validation.factor],
        ["Barra-style（市值加權）", validation.factor_cap],
        ["Barra-style（共同子集）", validation.factor_common],
        ["Ledoit-Wolf", validation.ledoit_wolf],
        ["Historical", validation.historical],
      ];
      root.innerHTML = `
        <div class="risk-shell">
          <section class="risk-hero">
            <div>
              <span class="stage-badge done">RISK MODEL · PROTOTYPE</span>
              <h2>風險不是一個數字，是一組曝露。</h2>
              <p>Reduced Barra-style 模型：市場、Beta、動能、殘差波動、流動性、Value、Size 與產業。左側為模型狀態；未通過驗收前不作為正式風險預測。</p>
            </div>
            <div class="risk-hero-meta">
              <span class="pill ${payload.shares_available ? "ok" : "open"}">Size ${payload.shares_available ? "已納入" : "未納入"}</span>
              <span class="pill ${payload.corporate_actions_available ? "ok" : "open"}">公司行動 ${payload.corporate_actions_available ? "已修正" : "未修正"}</span>
              <span class="pill default">${esc(payload.start)}–${esc(payload.end)}</span>
            </div>
          </section>

          <div class="risk-grid">
            ${[
              ["月數", payload.months, "total"],
              ["平均檔數", num(payload.mean_obs, 1), "total"],
              ["平均 R²", num(payload.mean_r2, 3), "latest"],
              ["Barra bias", num(validation.factor?.bias, 3), validation.factor && validation.factor.bias >= validation.factor.lower && validation.factor.bias <= validation.factor.upper ? "latest" : "stale"],
              ["Ledoit-Wolf", num(validation.ledoit_wolf?.bias, 3), "stale"],
              ["Market corr", num(payload.market_factor_correlation, 3), payload.market_factor_correlation >= 0.9 ? "latest" : "stale"],
            ].map(([label, value, tone]) => `<div class="risk-stat ${tone}"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`).join("")}
          </div>

          <div class="risk-two-col">
            <section class="panel">
              <div class="panel-head"><div><h3>因子與驗收</h3><p>樣本外 bias；區間依月數變動</p></div><span class="mono">${factors.length} factors</span></div>
              <div class="risk-factor-list">
                ${factors.map((item) => `<span class="risk-factor">${esc(item)}</span>`).join("")}
              </div>
              <div class="table-wrap" style="margin-top:12px">
                <table class="risk-table">
                  <thead><tr><th>模型</th><th class="num">bias</th><th>區間</th><th class="num">月數</th></tr></thead>
                  <tbody>${checks.map(([label, item]) => item ? `<tr><td>${esc(label)}</td><td class="num">${num(item.bias, 3)}</td><td class="mono-cell">${num(item.lower, 3)}–${num(item.upper, 3)}</td><td class="num">${item.months}</td></tr>` : "").join("") || '<tr><td colspan="4" class="empty">尚無驗證</td></tr>'}</tbody>
                </table>
              </div>
              ${validation.periods ? `<div class="risk-periods">${Object.entries(validation.periods).map(([period, item]) => `<span><b>${esc(period)}</b> ${num(item.bias, 3)} <small>${num(item.lower, 3)}–${num(item.upper, 3)}</small></span>`).join("")}</div>` : ""}
            </section>

            <section class="panel">
              <div class="panel-head"><div><h3>最近月歸因</h3><p>${esc(attribution.date || "—")} · 報酬貢獻與風險占比</p></div><span class="mono">${num(attribution.total, 4)}</span></div>
              <div class="table-wrap">
                <table class="risk-table">
                  <thead><tr><th>來源</th><th class="num">報酬貢獻</th><th class="num">風險占比</th></tr></thead>
                  <tbody>${Object.entries(attribution.items || {}).map(([key, value]) => `<tr><td>${esc(key)}</td><td class="num ${Number(value) >= 0 ? "pos-text" : "neg-text"}">${num(value, 4, true)}</td><td class="num">${num((attribution.risk_share || {})[key], 3)}</td></tr>`).join("") || '<tr><td colspan="3" class="empty">尚無歸因</td></tr>'}</tbody>
                </table>
              </div>
              <p class="risk-footnote">報酬貢獻合計與實際報酬差額 ${num(attribution.reconciliation, 6)}；風險占比可為負（避險效果），合計為 1。</p>
            </section>
          </div>

          <div class="config-banner risk-caveat">
            <span>!</span>
            <div><strong>Prototype，不是 Barra 官方模型。</strong>目前 bias ${num(validation.factor?.bias, 3)}，尚未通過風險驗收；Size 覆蓋、PIT 財報與完整宇宙仍需完成。不得作為投資建議或正式最佳化輸入。</div>
          </div>
        </div>`;
    } catch (error) {
      root.innerHTML = `<div class="panel error-panel"><p>${esc(error.message)}</p></div>`;
    }
  }

  function renderUniverse() {
    const root = pageRoot("universe");
    const payload = state.universe;
    if (!payload?.available) {
      root.innerHTML = `<div class="panel empty"><strong>宇宙資料尚未建立</strong>${esc(payload?.message || "請先執行結果版本的主版本檢定。")}</div>`;
      return;
    }
    const rows = payload.rows || [];
    const meta = payload.meta || {};
    const versions = payload.versions || [];
    const version = payload.version || state.universeVersion || "pilot_v0";
    const industries = [...new Set(rows.map((row) => row.industry).filter(Boolean))].sort();
    const reasons = [...new Set(rows.map((row) => row.selection_reason).filter(Boolean))];
    const industryBars = collapseIndustry(meta.industry_counts || [], 10);
    const filtered = getUniverseRows(rows);

    root.innerHTML = `
      <div class="config-banner universe-banner">
        <span style="font-size:16px">◈</span>
        <div>
          <strong>宇宙版本：${esc(version)}${payload.frozen ? "（已凍結）" : ""} · 基準日 ${esc(payload.selected_as_of || "—")}。</strong>
          這是 Pilot 樣本：僅 TWSE、以 2026 年市值／產業與現行清單挑選、偏大型股，存在選擇與前視偏誤。
          不可外推為全市場因子結論。詳見
          <a href="/reports/${encodeURIComponent(version)}/research_report.md" target="_blank" rel="noreferrer">研究報告</a>、
          <a href="#/docs">DATA SOURCES／Q22</a>。
        </div>
      </div>

      <section class="research-hero" style="padding:24px 28px">
        <div style="display:flex;justify-content:space-between;gap:18px;flex-wrap:wrap;align-items:flex-start">
          <div>
            <span class="stage-badge done">UNIVERSE · ${esc(meta.universe)} STOCKS</span>
            <h2 style="font-size:clamp(24px,3.2vw,38px);margin-bottom:8px">研究樣本長什麼樣子？</h2>
            <p>宇宙是回測的唯一股票集合。這頁把 97 檔的成分、資料覆蓋、Q5 入選與報酬貢獻攤開，讓取樣偏誤可以被檢查，而不是藏在 CSV 裡。</p>
          </div>
          <label class="version-select" style="margin-top:4px">結果版本
            <select id="universe-version">
              ${versions.map((item) => `<option value="${esc(item.version)}" ${item.version === version ? "selected" : ""}>${esc(item.version)}${item.frozen ? " · frozen" : ""}</option>`).join("")}
            </select>
          </label>
        </div>
        <div class="research-meta">
          <span class="pill">${meta.current} 現行</span>
          <span class="pill">${meta.delisted} 下市</span>
          <span class="pill">${meta.industries} 產業</span>
          <span class="pill default">Q5 貢獻合計（算術） ${pct(meta.q5_contribution_sum, 1, true)}</span>
          <span class="pill default">報告 ${esc(fmtDate(meta.report_generated_at, true))}</span>
        </div>
      </section>

      <div class="universe-charts">
        <section class="panel">
          <div class="panel-head"><div><h3>產業組成</h3><p>檔數；金融／電子權重較高</p></div><span class="mono">${meta.industries} 類</span></div>
          <div class="bar-list">${barList(industryBars, "industry", "count", (value) => `${value} 檔`)}</div>
        </section>
        <section class="panel">
          <div class="panel-head"><div><h3>入選原因</h3><p>selection_reason</p></div></div>
          <div class="bar-list">${barList(meta.reason_counts || [], "selection_reason", "count", (value) => `${value} 檔`, REASON_LABELS)}</div>
          <div class="composition-split">${barList(meta.group_counts || [], "group", "count", (value) => `${value} 檔`, {current: "現行", delisted: "下市"})}</div>
        </section>
        <section class="panel">
          <div class="panel-head"><div><h3>Q5 貢獻前 10</h3><p>毛報酬貢獻（算術加總） ${pct(meta.q5_contribution_sum, 1, true)}</p></div><span class="mono">集中度</span></div>
          <div class="bar-list">${barList(meta.q5_top || [], "name", "q5_contribution", (value) => pct(value, 1, true), null, "stock_id")}</div>
        </section>
      </div>

      <section class="panel" style="margin-top:14px">
        <div class="panel-head">
          <div><h3>成分股</h3><p>搜尋、排序、篩選；匯出目前結果</p></div>
          <button class="btn ghost small" id="universe-export">匯出 CSV</button>
        </div>
        <div class="universe-toolbar">
          <label class="search">
            <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4.2-4.2"/></svg>
            <input id="universe-search" type="search" placeholder="搜尋代號、名稱、產業…" value="${esc(state.universeQuery)}" />
          </label>
          <select id="universe-group" class="filter-select">
            <option value="ALL">全部狀態</option>
            <option value="current" ${state.universeGroup === "current" ? "selected" : ""}>現行</option>
            <option value="delisted" ${state.universeGroup === "delisted" ? "selected" : ""}>下市</option>
          </select>
          <select id="universe-reason" class="filter-select">
            <option value="ALL">全部入選原因</option>
            ${reasons.map((reason) => `<option value="${esc(reason)}" ${state.universeReason === reason ? "selected" : ""}>${esc(REASON_LABELS[reason] || reason)}</option>`).join("")}
          </select>
          <select id="universe-industry" class="filter-select">
            <option value="ALL">全部產業</option>
            ${industries.map((industry) => `<option value="${esc(industry)}" ${state.universeIndustry === industry ? "selected" : ""}>${esc(industry)}</option>`).join("")}
          </select>
          <span class="universe-count">${filtered.length} / ${rows.length} 檔</span>
        </div>
        <div class="table-wrap universe-table-wrap">
          <table class="universe-table">
            <thead>
              <tr>
                ${universeHeader("代號 / 名稱", "stock_id")}
                ${universeHeader("產業", "industry")}
                ${universeHeader("狀態", "group")}
                <th>下市日</th>
                ${universeHeader("入選原因", "selection_reason")}
                <th>資料起訖</th>
                ${universeHeader("月營收", "revenue_months", true)}
                ${universeHeader("日行情", "price_days", true)}
                ${universeHeader("法人", "flow_days", true)}
                ${universeHeader("Q5 月數", "q5_months", true)}
                ${universeHeader("平均 SURP", "avg_surp", true)}
                ${universeHeader("Q5 貢獻", "q5_contribution", true)}
                ${universeHeader("占比", "q5_contribution_share", true)}
              </tr>
            </thead>
            <tbody>
              ${filtered.length ? filtered.map((row) => `
                <tr>
                  <td><a class="stock-link" href="/stocks/${encodeURIComponent(row.stock_id)}" target="_blank" rel="noreferrer"><strong>${esc(row.stock_id)}</strong><div class="muted">${esc(row.name)}</div></a></td>
                  <td>${esc(row.industry)}</td>
                  <td>${row.group === "delisted" ? '<span class="pill loser">下市</span>' : '<span class="pill ok">現行</span>'}</td>
                  <td>${row.delisting_date_approx ? `${fmtDate(row.delisting_date)} <span class="faint">近似</span>` : "—"}</td>
                  <td>${esc(REASON_LABELS[row.selection_reason] || row.selection_reason)}</td>
                  <td class="mono-cell">${coverage(row)}</td>
                  <td class="num">${row.revenue_months ?? 0}</td>
                  <td class="num">${row.price_days ?? 0}</td>
                  <td class="num">${row.flow_days ?? 0}</td>
                  <td class="num">${row.q5_months ?? 0}</td>
                  <td class="num">${num(row.avg_surp, 2, true)}</td>
                  <td class="num ${Number(row.q5_contribution) >= 0 ? "pos-text" : "neg-text"}">${pct(row.q5_contribution, 1, true)}</td>
                  <td class="num">${pct(row.q5_contribution_share, 2)}</td>
                </tr>`).join("") : '<tr><td colspan="13"><div class="empty"><strong>沒有符合條件的股票</strong>試試其他搜尋或篩選。</div></td></tr>'}
            </tbody>
          </table>
        </div>
        <p class="faint" style="margin:10px 2px 0;font-size:9px">Q5 貢獻為月頻毛報酬的算術加總，權重已套用 5% ADV 上限；不是單檔策略績效，也不是投資建議。</p>
      </section>
    `;
  }

  function universeHeader(label, key, numeric = false) {
    const arrow = state.universeSort.key === key ? (state.universeSort.dir > 0 ? " ↑" : " ↓") : "";
    return `<th class="${numeric ? "num" : ""}" data-universe-sort="${key}" style="cursor:pointer">${label}${arrow}</th>`;
  }

  function coverage(row) {
    if (!row.price_start || !row.price_end) return "—";
    return `${fmtDate(row.price_start)}–${fmtDate(row.price_end)}`;
  }

  function collapseIndustry(items, limit = 10) {
    const sorted = [...items].sort((a, b) => Number(b.count) - Number(a.count));
    if (sorted.length <= limit) return sorted;
    const top = sorted.slice(0, limit);
    const rest = sorted.slice(limit);
    top.push({
      industry: `其他 ${rest.length} 類`,
      count: rest.reduce((sum, item) => sum + Number(item.count || 0), 0),
    });
    return top;
  }

  function barList(items, labelKey, valueKey, formatter, labelMap = null, secondaryKey = null) {    if (!items.length) return '<div class="empty">尚無資料</div>';
    const max = Math.max(...items.map((item) => Math.abs(Number(item[valueKey]) || 0)), 0.000001);
    return items.map((item) => {
      const label = labelMap?.[item[labelKey]] || item[labelKey];
      const value = Number(item[valueKey]) || 0;
      const secondary = secondaryKey ? item[secondaryKey] : "";
      return `<div class="bar-row">
        <div class="bar-label"><span>${esc(label)}${secondary ? ` <em>${esc(secondary)}</em>` : ""}</span><strong>${formatter(value)}</strong></div>
        <div class="bar-track"><div class="bar-fill ${value < 0 ? "negative" : ""}" style="width:${Math.max(2, Math.abs(value) / max * 100)}%"></div></div>
      </div>`;
    }).join("");
  }

  function getUniverseRows(rows = null) {
    const data = rows || state.universe?.rows || [];
    const query = state.universeQuery.trim().toLowerCase();
    const filtered = data.filter((row) => {
      if (state.universeGroup !== "ALL" && row.group !== state.universeGroup) return false;
      if (state.universeReason !== "ALL" && row.selection_reason !== state.universeReason) return false;
      if (state.universeIndustry !== "ALL" && row.industry !== state.universeIndustry) return false;
      if (!query) return true;
      return `${row.stock_id} ${row.name} ${row.industry} ${row.selection_reason}`.toLowerCase().includes(query);
    });
    const { key, dir } = state.universeSort;
    const numeric = new Set(["revenue_months", "price_days", "flow_days", "q5_months", "avg_surp", "q5_contribution", "q5_contribution_share"]);
    return filtered.sort((a, b) => {
      const left = a[key];
      const right = b[key];
      if (numeric.has(key)) return ((Number(left) || 0) - (Number(right) || 0)) * dir;
      return String(left || "").localeCompare(String(right || ""), "zh-Hant") * dir;
    });
  }

  function downloadUniverseCsv() {
    const rows = getUniverseRows();
    const version = state.universe?.version || "pilot_v0";
    const headers = ["stock_id", "name", "industry", "group", "selection_reason", "selected_as_of", "delisting_date", "price_start", "price_end", "price_days", "revenue_start", "revenue_end", "revenue_months", "flow_days", "avg_surp", "q5_months", "q5_contribution", "q5_contribution_share"];
    const escapeCsv = (value) => {
      const text = value === null || value === undefined ? "" : String(value);
      return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
    };
    const csv = [headers.join(","), ...rows.map((row) => headers.map((key) => escapeCsv(row[key])).join(","))].join("\n");
    const blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `universe_${version}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    showToast(`已匯出 ${rows.length} 檔`);
  }

  function renderActions() {
    const root = pageRoot("actions");
    const overview = state.overview;
    if (!overview) return;
    const actions = overview.actions || [];
    const ingest = overview.ingest_progress;
    const groups = ["驗證", "資料管線", "分析"];
    const runs = state.runs?.items || [];
    const active = state.runs?.active;
    const icons = {
      tests: '<path d="M9 3h6"/><path d="M10 3v6l-5 8.5A2 2 0 0 0 6.7 21h10.6a2 2 0 0 0 1.7-3.5L14 9V3"/><path d="M7.5 15h9"/>',
      lint: '<path d="M5 5l14 14"/><path d="M19 5L5 19"/>',
      ingest: '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
      build: '<path d="M4 7h16"/><path d="M4 12h16"/><path d="M4 17h10"/><circle cx="18" cy="17" r="2"/>',
      full: '<path d="M4 7h16"/><path d="M4 12h16"/><path d="M4 17h10"/><path d="M17 15l3 3-3 3"/>',
      main: '<path d="M4 19V5"/><path d="M4 19h16"/><path d="M7 15l4-4 3 2 5-7"/>',
      robust: '<path d="M12 3l8 4v5c0 5-3.4 8-8 9-4.6-1-8-4-8-9V7z"/><path d="M9 12l2 2 4-4"/>',
    };
    root.innerHTML = `
      ${ingest && ingest.completed < ingest.total ? `
        <div class="config-banner" style="border-color:rgba(251,191,36,.18);background:var(--amber-dim);color:#ffe9b0">
          <span style="font-size:16px">◔</span>
          <div><strong>FinMind pilot 抓取進度 ${ingest.completed}/${ingest.total} 檔。</strong>
          ${ingest.rate_limited ? "免費層額度已用完；稍後重試「抓取資料」會從快取續傳。" : "尚有股票未完成，可重跑抓取。"}</div>
        </div>` : ""}
      <div class="action-toolbar">
        <div class="legend">
          <span><i style="background:var(--teal)"></i>可用</span>
          <span><i style="background:var(--amber)"></i>執行中</span>
          <span><i style="background:var(--red)"></i>缺前置條件</span>
        </div>
        ${active ? `<button class="btn small" data-run-id="${esc(active.id)}">查看執行中：${esc(active.label)}</button>` : ""}
      </div>
      ${groups.map((group) => {
        const list = actions.filter((action) => action.group === group);
        if (!list.length) return "";
        return `<section style="margin-bottom:18px">
          <div class="panel-head" style="margin-bottom:10px"><div><h3>${esc(group)}</h3></div><span class="mono">${list.length} actions</span></div>
          <div class="action-grid">
            ${list.map((action) => {
              const run = action.last_run;
              return `<article class="action-card ${action.available ? "" : "locked"}">
                <div class="action-top">
                  <span class="action-icon"><svg viewBox="0 0 24 24">${icons[action.key] || icons.main}</svg></span>
                  ${run ? badge(run.status, run.status) : '<span class="pill">READY</span>'}
                </div>
                <div>
                  <h3>${esc(action.label)}</h3>
                  <p>${esc(action.description)}</p>
                </div>
                <code class="action-code">${esc(action.command)}</code>
                ${action.reason ? `<div class="lock-note">⛔ ${esc(action.reason)}</div>` : ""}
                ${action.key === "ingest" && ingest && ingest.completed < ingest.total ? `<div class="lock-note">◔ 已抓取 ${ingest.completed}/${ingest.total} 檔${ingest.rate_limited ? "，免費額度用完，稍後可續傳" : ""}</div>` : ""}
                <div class="action-foot">
                  <span class="last-run">${run ? `${timeAgo(run.finished_at || run.started_at)} · ${fmtDuration(durationOf(run))}` : "尚未執行"}</span>
                  <button class="btn ${action.available ? "primary" : "ghost"} small" data-action="${esc(action.key)}" ${action.available && !active ? "" : "disabled"}>
                    ${action.available ? "執行" : "尚未開放"}
                  </button>
                </div>
              </article>`;
            }).join("")}
          </div>
        </section>`;
      }).join("")}

      <section class="panel">
        <div class="panel-head">
          <div><h3>最近執行</h3><p>只保留本次伺服器啟動後的紀錄</p></div>
          <span class="mono">${runs.length} runs</span>
        </div>
        ${runs.length ? `<div class="table-wrap"><table class="run-table">
          <thead><tr><th>狀態</th><th>動作</th><th>開始</th><th class="num">耗時</th><th>Exit</th><th></th></tr></thead>
          <tbody>${runs.map((run) => `
            <tr>
              <td><span class="run-status-dot ${esc(run.status)}"></span>${esc(run.status)}</td>
              <td><strong>${esc(run.label)}</strong><div class="mono-cell">${esc(run.command)}</div></td>
              <td>${fmtDate(run.started_at || run.created_at, true)}</td>
              <td class="num">${fmtDuration(durationOf(run))}</td>
              <td class="num">${run.returncode ?? "—"}</td>
              <td><button class="link-btn" data-run-id="${esc(run.id)}">log</button></td>
            </tr>`).join("")}</tbody>
        </table></div>` : '<div class="empty"><strong>尚未有執行紀錄</strong>從上方選擇一個動作，或先跑測試。</div>'}
      </section>
    `;
  }

  function renderConfig() {
    const root = pageRoot("config");
    const payload = state.config;
    if (!payload) return;
    const raw = payload.raw || {};
    const pending = payload.pending || [];
    const sections = Object.keys(raw).sort((a, b) => {
      const order = ["sample", "data", "surp", "events", "universe", "liquidity", "costs", "chips", "backtest", "research", "inference", "data_quality", "environments", "robustness", "paths", "project", "web"];
      return order.indexOf(a) - order.indexOf(b);
    });
    root.innerHTML = `
      <div class="config-banner">
        <span style="font-size:16px">◈</span>
        <div><strong>參數唯讀。</strong> 所有研究參數集中在 <code>config/main.yaml</code>；控制台不提供直接編輯，避免在產生結果後無意間改動已登記設定。${pending.length ? ` 目前仍有 ${pending.length} 個未決／未設定路徑。` : " 目前沒有未決的 null 參數。"}</div>
      </div>
      <div class="config-grid">
        ${sections.map((key) => {
          if (key === "robustness") {
            return `<section class="panel config-card span-3">
              <div class="config-head"><div><h3>${esc(CONFIG_LABELS[key] || key)}</h3></div><code>${esc(key)}</code></div>
              <div class="robust-grid">
                ${Object.entries(raw[key]).map(([version, overrides]) => `
                  <div class="robust-item"><strong>${esc(version)}</strong><span>${esc(compact(overrides))}</span></div>`).join("")}
              </div>
            </section>`;
          }
          return `<section class="panel config-card ${["environments", "costs", "data", "sample"].includes(key) ? "span-2" : ""}">
            <div class="config-head"><div><h3>${esc(CONFIG_LABELS[key] || key)}</h3></div><code>${esc(key)}</code></div>
            <dl class="kv">${renderConfigRows(key, raw[key], key, pending)}</dl>
          </section>`;
        }).join("")}
      </div>
      <details class="raw-block">
        <summary>原始 YAML（config/main.yaml）</summary>
        <pre>${esc(payload.yaml)}</pre>
      </details>
    `;
  }

  function renderConfigRows(section, value, path, pending) {
    if (value === null || value === undefined) {
      return `<div class="kv-row"><dt>${esc(path.split(".").pop())}</dt><dd>${pending.includes(path) ? '<span class="pill open">待決</span>' : '<span class="pill">null</span>'}</dd></div>`;
    }
    if (typeof value !== "object" || Array.isArray(value)) {
      return `<div class="kv-row"><dt>${esc(path.split(".").pop())}</dt><dd>${renderScalar(value, pending.includes(path))}</dd></div>`;
    }
    return Object.entries(value).map(([key, child]) => {
      const childPath = path ? `${path}.${key}` : key;
      if (child && typeof child === "object" && !Array.isArray(child)) {
        return `<div class="kv-row" style="display:block"><dt style="margin-bottom:4px">${esc(key)}</dt><dd style="text-align:left;margin-left:0"><div class="nested">${renderConfigRows(section, child, childPath, pending)}</div></dd></div>`;
      }
      return `<div class="kv-row"><dt>${esc(key)}</dt><dd>${renderScalar(child, pending.includes(childPath))}</dd></div>`;
    }).join("");
  }

  function renderScalar(value, isPending) {
    if (isPending) return '<span class="pill open">待決</span>';
    if (value === null || value === undefined) return '<span class="pill">null</span>';
    if (typeof value === "boolean") return `<span class="value-bool">${value ? "true" : "false"}</span>`;
    if (Array.isArray(value)) {
      if (!value.length) return '<span class="pill">未使用</span>';
      if (value.every((item) => typeof item !== "object")) {
        return value.map((item) => `<span class="pill" style="margin-left:4px">${esc(item)}</span>`).join("");
      }
      if (value.every((item) => item && typeof item === "object")) {
        return `<div class="tier-list">${value.map((item) => {
          const cap = item.max_adv_twd ?? item.max_market_cap_twd;
          return `<div class="tier"><span>${cap === null || cap === undefined ? "不限" : `≤ ${Number(cap).toLocaleString("en-US")}`}</span><strong>${esc(item.bps)} bps</strong></div>`;
        }).join("")}</div>`;
      }
      return `<code>${esc(JSON.stringify(value))}</code>`;
    }
    if (typeof value === "number") return `<span class="mono-cell">${Number.isInteger(value) ? value : value.toFixed(4)}</span>`;
    return `<span>${esc(value)}</span>`;
  }

  function compact(value) {
    if (value === null || value === undefined) return "—";
    if (typeof value !== "object") return String(value);
    if (Array.isArray(value)) return value.map(compact).join(" / ");
    return Object.entries(value).map(([key, child]) => `${key}: ${compact(child)}`).join(" · ");
  }

  function renderDecisions() {
    const root = pageRoot("decisions");
    const payload = state.questions;
    if (!payload) return;
    const counts = payload.counts || {};
    const items = payload.items || [];
    const filters = ["ALL", "OPEN", "DEFAULT", "RESOLVED"];
    const filtered = items.filter((item) => {
      if (state.decisionFilter !== "ALL" && item.status !== state.decisionFilter) return false;
      const query = state.decisionQuery.trim().toLowerCase();
      if (!query) return true;
      return `${item.id} ${item.question} ${item.handling} ${item.status}`.toLowerCase().includes(query);
    });
    root.innerHTML = `
      <div class="decision-toolbar">
        <div class="count-chips">
          <span class="count-chip">全部 <strong>${counts.total ?? 0}</strong></span>
          <span class="count-chip open">OPEN <strong>${counts.open ?? 0}</strong></span>
          <span class="count-chip default">DEFAULT <strong>${counts.default ?? 0}</strong></span>
          <span class="count-chip resolved">RESOLVED <strong>${counts.resolved ?? 0}</strong></span>
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <div class="segmented">
            ${filters.map((filter) => `<button data-decision-filter="${filter}" class="${state.decisionFilter === filter ? "active" : ""}">${filter}</button>`).join("")}
          </div>
          <label class="search">
            <svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4.2-4.2"/></svg>
            <input id="decision-search" type="search" placeholder="搜尋問題、處理方式…" value="${esc(state.decisionQuery)}" />
          </label>
        </div>
      </div>
      <section class="panel">
        <div class="panel-head"><div><h3>決策登錄表</h3><p>OPEN／DEFAULT 需在正式結果前確認；RESOLVED 已寫入 config 或文件。</p></div><button class="link-btn" data-goto="docs">原始文件 →</button></div>
        <div class="table-wrap">
          <table class="decision-table">
            <thead><tr><th style="width:56px">編號</th><th style="width:34%">問題</th><th style="width:80px">狀態</th><th>目前處理</th></tr></thead>
            <tbody>
              ${filtered.length ? filtered.map((item) => `
                <tr>
                  <td><span class="decision-id">${esc(item.id)}</span></td>
                  <td><div class="decision-question">${rich(item.question)}</div></td>
                  <td>${badge(item.status)}</td>
                  <td><div class="decision-handling">${rich(item.handling)}</div></td>
                </tr>`).join("") : '<tr><td colspan="4"><div class="empty"><strong>沒有符合條件的項目</strong>試試其他篩選或清空搜尋。</div></td></tr>'}
            </tbody>
          </table>
        </div>
      </section>
    `;
  }

  function renderTasks() {
    const root = pageRoot("tasks");
    const tasks = state.tasks;
    if (!tasks) return;
    root.innerHTML = `
      <section class="panel progress-card" style="margin-bottom:14px">
        <div>
          <div class="panel-head" style="margin-bottom:0"><div><h3>專案進度</h3><p>依 docs/TASKS.md 即時解析</p></div></div>
          <div class="progress-track"><div class="progress-fill" style="width:${Math.min(100, Number(tasks.percent || 0))}%"></div></div>
        </div>
        <div class="progress-num">${tasks.done}<small> / ${tasks.total}</small><div class="faint" style="font-size:10px;letter-spacing:.08em">${num(tasks.percent, 1)}% COMPLETE</div></div>
      </section>
      <div class="task-grid">
        ${(tasks.sections || []).filter((section) => section.items.length).map((section) => `
          <section class="panel task-section">
            <div class="panel-head" style="margin-bottom:8px"><div><h3>${esc(section.title)}</h3><p>${section.items.filter((item) => item.state === "done").length}/${section.items.length} 完成</p></div></div>
            ${section.items.map((item) => `
              <div class="task-item ${esc(item.state)}">
                <span class="task-check">${item.state === "done" ? "✓" : ""}</span>
                <span>${esc(item.text)}</span>
              </div>`).join("")}
          </section>`).join("")}
      </div>
    `;
  }

  function renderDocs() {
    const root = pageRoot("docs");
    const index = state.docsIndex;
    if (!index) return;
    const items = index.items || [];
    root.innerHTML = `
      <div class="docs-layout">
        <div class="doc-list">
          ${items.map((item) => `<button data-doc="${esc(item.key)}" class="${state.docKey === item.key ? "active" : ""}">${esc(item.title)}</button>`).join("")}
        </div>
        <section class="doc-body">
          <div class="doc-toolbar">
            <div><div class="eyebrow">DOCUMENT</div><h2 id="doc-title" style="margin:0;font-size:22px;letter-spacing:-.03em">${esc(items.find((item) => item.key === state.docKey)?.title || "")}</h2></div>
            <div style="display:flex;gap:8px">
              <button class="btn ghost small" id="doc-copy">複製原文</button>
              <button class="btn ghost small" data-refresh-page>重新整理</button>
            </div>
          </div>
          <div class="prose" id="doc-prose"><div class="page-loading"><span class="spinner"></span>載入文件…</div></div>
        </section>
      </div>
    `;
    loadDoc(state.docKey);
  }

  async function loadDoc(key) {
    state.docKey = key;
    $$("[data-doc]").forEach((button) => button.classList.toggle("active", button.dataset.doc === key));
    const prose = $("#doc-prose");
    if (!prose) return;
    try {
      const doc = await api(`/api/docs/${encodeURIComponent(key)}`);
      state.doc = doc;
      const title = $("#doc-title");
      if (title) title.textContent = doc.title;
      prose.innerHTML = doc.html;
      renderMath(prose);
    } catch (error) {
      prose.innerHTML = `<div class="empty"><strong>文件載入失敗</strong>${esc(error.message)}</div>`;
    }
  }

  function openDrawer() {
    $("#log-drawer").classList.add("open");
    $("#log-drawer").setAttribute("aria-hidden", "false");
    $("#drawer-backdrop").classList.add("open");
  }

  function openLightbox(source, alt = "圖表") {
    $("#lightbox-image").src = source;
    $("#lightbox-image").alt = alt;
    $("#image-lightbox").classList.add("open");
    $("#image-lightbox").setAttribute("aria-hidden", "false");
  }

  function closeLightbox() {
    $("#image-lightbox").classList.remove("open");
    $("#image-lightbox").setAttribute("aria-hidden", "true");
    $("#lightbox-image").src = "";
  }

  function drawerIsOpen() {
    return $("#log-drawer").classList.contains("open");
  }

  function closeDrawer() {
    $("#log-drawer").classList.remove("open");
    $("#log-drawer").setAttribute("aria-hidden", "true");
    $("#drawer-backdrop").classList.remove("open");
  }

  function showRun(run, open = true) {
    const status = run?.status || "idle";
    const statusEl = $("#log-status");
    statusEl.textContent = String(status).toUpperCase();
    statusEl.className = `log-status ${status}`;
    $("#log-title").textContent = run?.label || "執行紀錄";
    $("#log-command").textContent = run?.command || "";
    const meta = run
      ? `${status} · ${fmtDate(run.started_at || run.created_at, true)} · ${fmtDuration(durationOf(run))}`
      : "選擇一個動作開始，或查看最近的執行。";
    $("#log-meta").textContent = meta;
    const output = $("#log-output");
    const nearBottom = output.scrollHeight - output.scrollTop - output.clientHeight < 60;
    output.textContent = run?.output || (run ? "等待輸出…" : "尚無輸出。");
    if (nearBottom || status === "running" || status === "queued") output.scrollTop = output.scrollHeight;
    if (open) openDrawer();
  }

  async function startPolling(id, open = true) {
    if (state.pollTimer) clearTimeout(state.pollTimer);
    try {
      const run = await api(`/api/runs/${id}`);
      state.activeRun = run;
      showRun(run, open || drawerIsOpen());
      if (state.page === "history" && (run.action === "history_update" || state.historyRun)) {
        renderHistoryRun(run);
      }
      $("#quick-test").disabled = ["running", "queued"].includes(run.status);
      if (["running", "queued"].includes(run.status)) {
        state.pollTimer = setTimeout(() => startPolling(id, false), 900);
      } else {
        state.activeRun = null;
        state.overview = null;
        state.research = null;
        state.universe = null;
        state.runs = null;
        state.config = null;
        state.history = null;
        $("#quick-test").disabled = false;
        showToast(run.status === "succeeded" ? `${run.label} 完成` : `${run.label} 失敗（exit ${run.returncode}）`, run.status !== "succeeded");
        if (["actions", "overview", "research", "history"].includes(state.page)) {
          await showPage(state.page, true);
        }
        if (run.action === "main" || run.action === "robust") {
          state.research = null;
        }
      }
    } catch (error) {
      $("#log-output").textContent += `\n[控制台] 讀取失敗：${error.message}\n`;
    }
  }

  async function runAction(action) {
    try {
      const run = await api("/api/runs", {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      showToast(`已開始：${run.label}`);
      showRun(run);
      state.activeRun = run;
      $("#quick-test").disabled = true;
      $$("[data-action]").forEach((button) => { button.disabled = true; });
      startPolling(run.id, false);
    } catch (error) {
      showToast(error.message, true);
    }
  }

  async function runTests() {
    await runAction("tests");
  }

  async function refreshCurrent() {
    if (state.research) state.research = null;
    if (state.universe) state.universe = null;
    if (state.runs) state.runs = null;
    if (state.history) state.history = null;
    await showPage(state.page, true);
  }

  let hoverTip = null;
  let hoverTipBound = false;
  let modelTipShowTimer = null;
  let modelTipHideTimer = null;

  const ensureHoverTip = () => {
    if (hoverTip) return hoverTip;
    hoverTip = document.createElement("div");
    hoverTip.id = "hover-tip";
    hoverTip.className = "hover-tip";
    hoverTip.setAttribute("role", "tooltip");
    hoverTip.hidden = true;
    document.body.appendChild(hoverTip);
    return hoverTip;
  };

  const modelById = (id) =>
    (state.models?.models || []).find((item) => String(item.id) === String(id));

  const modelTipHtml = (model, kind) => {
    const cases = (model.use_cases || []).map((item) => `<li>${esc(item)}</li>`).join("");
    const formula = model.formula
      ? `<div class="hover-tip-formula" data-katex="${esc(model.formula)}"></div>`
      : '<p class="hover-tip-empty">尚無公式</p>';
    const formulaNote = model.formula_note
      ? `<p>${esc(model.formula_note)}</p>`
      : "";
    const formulaSymbols = (model.formula_symbols || [])
      .map((item) => `<div><dt>${esc(item.symbol || "")}</dt><dd>${esc(item.meaning || "")}</dd></div>`)
      .join("");
    const symbolBlock = formulaSymbols
      ? `<dl class="hover-tip-symbols" aria-label="符號與矩陣維度">${formulaSymbols}</dl>`
      : "";
    const heading = kind === "formula" ? "公式說明" : "模型概念";
    return `
      <div class="hover-tip-head">
        <div><span class="hover-tip-kicker">${esc(heading)}</span><strong>${esc(model.name)}</strong></div>
        <span class="pill ${modelStatusClass(model.status)}">${esc(model.status_label || model.status || "")}</span>
      </div>
      <div class="hover-tip-meta">${esc(model.type || "model")} · ${esc(model.version || "")} · ${esc(model.snapshot_id || "無 snapshot")}</div>
      <div class="hover-tip-section"><span>概念</span><p>${esc(model.concept || "尚未撰寫")}</p></div>
      ${cases ? `<div class="hover-tip-section"><span>使用場景</span><ul>${cases}</ul></div>` : ""}
      <div class="hover-tip-section"><span>公式與假設</span>${formula}${formulaNote}${symbolBlock}</div>
      <div class="hover-tip-section"><span>驗收狀態</span><p>${model.type === "baseline" ? "baseline 僅作對照，不參與 model_validated" : `data_ready ${model.data_ready ? "true" : "false"} · model_validated ${model.model_validated ? "true" : "false"}`}</p></div>`;
  };

  const placeHoverTip = (event, anchor) => {
    const tip = ensureHoverTip();
    const pad = 14;
    const point = event && Number.isFinite(event.clientX)
      ? { x: event.clientX + 18, y: event.clientY + 18 }
      : (() => {
          const rect = anchor.getBoundingClientRect();
          return { x: rect.left, y: rect.bottom + 8 };
        })();
    tip.style.left = "0px";
    tip.style.top = "0px";
    const width = tip.offsetWidth || 380;
    const height = tip.offsetHeight || 320;
    tip.style.left = `${Math.max(pad, Math.min(point.x, window.innerWidth - width - pad))}px`;
    tip.style.top = `${Math.max(pad, Math.min(point.y, window.innerHeight - height - pad))}px`;
  };

  const showModelTip = (anchor, event, kind) => {
    const model = modelById(anchor.dataset.modelTip);
    if (!model) return;
    const tip = ensureHoverTip();
    tip.innerHTML = modelTipHtml(model, kind);
    tip.hidden = false;
    renderMath(tip);
    placeHoverTip(event, anchor);
  };

  const hideModelTip = () => {
    if (modelTipShowTimer) {
      clearTimeout(modelTipShowTimer);
      modelTipShowTimer = null;
    }
    if (hoverTip) hoverTip.hidden = true;
  };

  const bindModelTips = () => {
    if (hoverTipBound) return;
    hoverTipBound = true;
    document.addEventListener("mouseover", (event) => {
      const anchor = event.target.closest("[data-model-tip]");
      if (!anchor) return;
      if (modelTipHideTimer) {
        clearTimeout(modelTipHideTimer);
        modelTipHideTimer = null;
      }
      if (modelTipShowTimer) clearTimeout(modelTipShowTimer);
      modelTipShowTimer = setTimeout(() => {
        modelTipShowTimer = null;
        showModelTip(anchor, event, anchor.dataset.tipKind);
      }, HOVER_DELAY_MS);
    });
    document.addEventListener("mousemove", (event) => {
      if (!hoverTip || hoverTip.hidden) return;
      if (!event.target.closest?.("[data-model-tip]")) return;
      placeHoverTip(event, event.target);
    });
    document.addEventListener("mouseout", (event) => {
      const anchor = event.target.closest("[data-model-tip]");
      if (!anchor) return;
      if (event.relatedTarget && anchor.contains(event.relatedTarget)) return;
      if (modelTipShowTimer) {
        clearTimeout(modelTipShowTimer);
        modelTipShowTimer = null;
      }
      if (modelTipHideTimer) clearTimeout(modelTipHideTimer);
      modelTipHideTimer = setTimeout(() => {
        modelTipHideTimer = null;
        hideModelTip();
      }, HOVER_DELAY_MS);
    });
    document.addEventListener("focusin", (event) => {
      const anchor = event.target.closest?.("[data-model-tip]");
      if (anchor) showModelTip(anchor, null, anchor.dataset.tipKind);
    });
    document.addEventListener("focusout", (event) => {
      if (event.target.closest?.("[data-model-tip]")) hideModelTip();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") hideModelTip();
    });
    window.addEventListener("scroll", hideModelTip, true);
  };

  let historyPresetTip = null;
  let historyPresetTipBound = false;
  let historyPresetTipShowTimer = null;
  let historyPresetTipHideTimer = null;
  let historyPresetTipKey = null;

  const ensureHistoryPresetTip = () => {
    if (historyPresetTip) return historyPresetTip;
    historyPresetTip = document.createElement("div");
    historyPresetTip.id = "history-preset-tip";
    historyPresetTip.className = "hover-tip history-preset-tip";
    historyPresetTip.setAttribute("role", "tooltip");
    historyPresetTip.hidden = true;
    historyPresetTip.addEventListener("mouseenter", () => {
      if (historyPresetTipHideTimer) {
        clearTimeout(historyPresetTipHideTimer);
        historyPresetTipHideTimer = null;
      }
    });
    historyPresetTip.addEventListener("mouseleave", () => {
      historyPresetTipHideTimer = setTimeout(() => {
        historyPresetTipHideTimer = null;
        hideHistoryPresetTip();
      }, HOVER_DELAY_MS);
    });
    document.body.appendChild(historyPresetTip);
    return historyPresetTip;
  };

  const historyPresetTipHtml = (group) => {
    const members = group.members || [];
    return `
      <div class="hover-tip-head">
        <div><span class="hover-tip-kicker">PRIORITY GROUP</span><strong>${esc(group.label || group.key)}</strong></div>
        <span class="pill default">${Number(group.count || members.length || 0).toLocaleString()} 檔</span>
      </div>
      <div class="hover-tip-meta">${esc(group.description || "")}${group.as_of ? ` · as of ${esc(group.as_of)}` : ""}</div>
      <div class="hover-tip-section">
        <span>成份股</span>
        <div class="history-preset-members">
          ${members.map((member) => `<span class="history-preset-member ${esc(member.status || "")}" title="${esc(member.status_label || member.status || "")}">${esc(member.stock_id)} ${esc(member.name)}</span>`).join("") || '<span class="hover-tip-empty">尚無成員資料</span>'}
        </div>
      </div>
      ${group.caveat ? `<p class="history-preset-caveat">${esc(group.caveat)}</p>` : ""}
      <p class="history-preset-source">${esc(group.source || "")}</p>`;
  };

  const placeHistoryPresetTip = (anchor) => {
    const tip = ensureHistoryPresetTip();
    const pad = 14;
    const rect = anchor.getBoundingClientRect();
    const width = tip.offsetWidth || 440;
    const height = tip.offsetHeight || 320;
    let left = Math.max(pad, Math.min(rect.left, window.innerWidth - width - pad));
    let top = rect.bottom + 8;
    if (top + height > window.innerHeight - pad) {
      top = Math.max(pad, rect.top - height - 8);
    }
    tip.style.left = `${left}px`;
    tip.style.top = `${top}px`;
  };

  const showHistoryPresetTip = (anchor, key) => {
    const group = state.history?.priority_groups?.[key];
    if (!group) return;
    const tip = ensureHistoryPresetTip();
    tip.innerHTML = historyPresetTipHtml(group);
    tip.hidden = false;
    historyPresetTipKey = key;
    placeHistoryPresetTip(anchor);
  };

  function hideHistoryPresetTip() {
    if (historyPresetTipShowTimer) {
      clearTimeout(historyPresetTipShowTimer);
      historyPresetTipShowTimer = null;
    }
    if (historyPresetTipHideTimer) {
      clearTimeout(historyPresetTipHideTimer);
      historyPresetTipHideTimer = null;
    }
    if (historyPresetTip) historyPresetTip.hidden = true;
    historyPresetTipKey = null;
  }

  const bindHistoryPresetTips = () => {
    if (historyPresetTipBound) return;
    historyPresetTipBound = true;
    document.addEventListener("mouseover", (event) => {
      const anchor = event.target.closest?.("[data-history-preset-tip]");
      if (!anchor) {
        if (event.target.closest?.("#history-preset-tip") && historyPresetTipHideTimer) {
          clearTimeout(historyPresetTipHideTimer);
          historyPresetTipHideTimer = null;
        }
        return;
      }
      const key = anchor.dataset.historyPresetTip;
      if (historyPresetTipHideTimer) {
        clearTimeout(historyPresetTipHideTimer);
        historyPresetTipHideTimer = null;
      }
      if (historyPresetTip && !historyPresetTip.hidden && historyPresetTipKey === key) return;
      if (historyPresetTipShowTimer) clearTimeout(historyPresetTipShowTimer);
      historyPresetTipShowTimer = setTimeout(() => {
        historyPresetTipShowTimer = null;
        showHistoryPresetTip(anchor, key);
      }, HOVER_DELAY_MS);
    });
    document.addEventListener("mouseout", (event) => {
      const anchor = event.target.closest?.("[data-history-preset-tip]");
      if (!anchor) return;
      const next = event.relatedTarget;
      if (next && (anchor.contains(next) || historyPresetTip?.contains(next))) return;
      if (historyPresetTipShowTimer) {
        clearTimeout(historyPresetTipShowTimer);
        historyPresetTipShowTimer = null;
      }
      if (historyPresetTipHideTimer) clearTimeout(historyPresetTipHideTimer);
      historyPresetTipHideTimer = setTimeout(() => {
        historyPresetTipHideTimer = null;
        hideHistoryPresetTip();
      }, HOVER_DELAY_MS);
    });
    document.addEventListener("focusin", (event) => {
      const anchor = event.target.closest?.("[data-history-preset-tip]");
      if (!anchor) return;
      showHistoryPresetTip(anchor, anchor.dataset.historyPresetTip);
    });
    document.addEventListener("focusout", (event) => {
      if (event.target.closest?.("[data-history-preset-tip]")) hideHistoryPresetTip();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") hideHistoryPresetTip();
    });
    window.addEventListener("scroll", hideHistoryPresetTip, true);
    window.addEventListener("resize", hideHistoryPresetTip);
  };

  function bindEvents() {
    bindModelTips();
    bindHistoryPresetTips();
    window.addEventListener("hashchange", () => showPage(currentPage()));

    document.addEventListener("click", (event) => {
      const goto = event.target.closest("[data-goto]");
      if (goto) {
        event.preventDefault();
        location.hash = `#/${goto.dataset.goto}`;
        return;
      }
      const action = event.target.closest("[data-action]");
      if (action && !action.disabled) {
        event.preventDefault();
        runAction(action.dataset.action);
        return;
      }
      const runButton = event.target.closest("[data-run-id]");
      if (runButton) {
        event.preventDefault();
        startPolling(runButton.dataset.runId, true);
        return;
      }
      const docButton = event.target.closest("[data-doc]");
      if (docButton) {
        event.preventDefault();
        loadDoc(docButton.dataset.doc);
        return;
      }
      const figureImage = event.target.closest(".figure-card img");
      if (figureImage) {
        event.preventDefault();
        openLightbox(figureImage.getAttribute("src"), figureImage.getAttribute("alt") || "圖表");
        return;
      }
      const universeSort = event.target.closest("[data-universe-sort]");
      if (universeSort) {
        event.preventDefault();
        const key = universeSort.dataset.universeSort;
        if (state.universeSort.key === key) state.universeSort.dir *= -1;
        else state.universeSort = { key, dir: 1 };
        renderUniverse();
        return;
      }
      if (event.target.closest("#universe-export")) {
        event.preventDefault();
        downloadUniverseCsv();
        return;
      }
      const historyPageButton = event.target.closest("[data-history-page]");
      if (historyPageButton) {
        event.preventDefault();
        historyPage(historyPageButton.dataset.historyPage);
        return;
      }
      if (event.target.closest("#history-check")) {
        event.preventDefault();
        checkHistory();
        return;
      }
      if (event.target.closest("#history-update")) {
        event.preventDefault();
        startHistoryUpdate();
        return;
      }
      if (event.target.closest("#history-backfill")) {
        event.preventDefault();
        startHistoryUpdate();
        return;
      }
      const historyTab = event.target.closest("[data-history-tab]");
      if (historyTab) {
        event.preventDefault();
        const rawTab = historyTab.dataset.historyTab || "";
        hideHistoryPresetTip();
        if (rawTab.startsWith("preset:")) {
          state.historyPreset = rawTab.slice("preset:".length);
          state.historyStatus = "all";
          state.historyGroup = "all";
        } else {
          state.historyPreset = "all";
          if (rawTab === "delisted") {
            state.historyGroup = "delisted";
            state.historyStatus = "all";
          } else {
            state.historyGroup = "all";
            state.historyStatus = rawTab;
          }
        }
        state.historyOffset = 0;
        state.history = null;
        loadHistory().catch((error) => showToast(`載入失敗：${error.message}`, true));
        return;
      }
      const historyFocus = event.target.closest("[data-history-focus]");
      if (historyFocus) {
        event.preventDefault();
        state.historyStatus = historyFocus.dataset.historyFocus;
        state.historyOffset = 0;
        state.history = null;
        loadHistory().catch((error) => showToast(`載入失敗：${error.message}`, true));
        return;
      }
      if (event.target.closest("[data-history-log]")) {
        event.preventDefault();
        if (state.historyRun) showRun(state.historyRun);
        return;
      }
      if (event.target.closest("[data-history-retry]")) {
        event.preventDefault();
        startHistoryUpdate();
        return;
      }
      if (event.target.closest("#history-reset")) {
        event.preventDefault();
        resetHistoryFilters();
        return;
      }
      const aiSample = event.target.closest("[data-ai-sample]");
      if (aiSample) {
        event.preventDefault();
        const query = aiSample.dataset.aiSample || "";
        const input = $("#ai-search-input");
        if (input) input.value = query;
        const modeSelect = $("#ai-search-mode");
        runAiSearch(query, modeSelect ? modeSelect.value : "graph");
        return;
      }
      const filter = event.target.closest("[data-decision-filter]");
      if (filter) {
        event.preventDefault();
        state.decisionFilter = filter.dataset.decisionFilter;
        renderDecisions();
        return;
      }
      if (event.target.closest("[data-toggle-report]")) {
        const prose = $("#report-prose");
        if (prose) prose.hidden = !prose.hidden;
        return;
      }
      if (event.target.closest("[data-refresh-page]")) {
        refreshCurrent();
        return;
      }
      if (event.target.closest("#refresh-btn")) {
        refreshCurrent();
        return;
      }
    });

    $("#quick-test").addEventListener("click", runTests);
    $("#log-close").addEventListener("click", closeDrawer);
    $("#drawer-backdrop").addEventListener("click", closeDrawer);
    $("#image-lightbox").addEventListener("click", (event) => {
      if (event.target.id === "image-lightbox" || event.target.id === "lightbox-close") closeLightbox();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        closeLightbox();
        closeDrawer();
      }
    });
    $("#log-copy").addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText($("#log-output").textContent || "");
        showToast("已複製輸出");
      } catch (error) {
        showToast(`複製失敗：${error.message}`, true);
      }
    });
    document.addEventListener("submit", (event) => {
      if (event.target.id !== "ai-search-form") return;
      event.preventDefault();
      const input = $("#ai-search-input");
      const modeSelect = $("#ai-search-mode");
      runAiSearch(input ? input.value : "", modeSelect ? modeSelect.value : "graph");
    });
    document.addEventListener("input", (event) => {
      if (event.target.id === "decision-search") {
        state.decisionQuery = event.target.value;
        renderDecisions();
        const input = $("#decision-search");
        if (input) {
          input.focus();
          input.setSelectionRange(input.value.length, input.value.length);
        }
      }
      if (event.target.id === "universe-search") {
        state.universeQuery = event.target.value;
        renderUniverse();
        const input = $("#universe-search");
        if (input) {
          input.focus();
          input.setSelectionRange(input.value.length, input.value.length);
        }
      }
      if (event.target.id === "history-search") {
        state.historyQuery = event.target.value;
        state.historyOffset = 0;
        clearTimeout(state.historyTimer);
        state.historyTimer = setTimeout(() => {
          loadHistory()
            .then(() => {
              const input = $("#history-search");
              if (input) {
                input.focus();
                input.setSelectionRange(input.value.length, input.value.length);
              }
            })
            .catch((error) => showToast(`查詢失敗：${error.message}`, true));
        }, 300);
      }
    });
    document.addEventListener("change", (event) => {
      if (event.target.id === "research-version") {
        state.researchVersion = event.target.value;
        state.research = null;
        showPage("research", true);
      }
      if (event.target.id === "universe-version") {
        state.universeVersion = event.target.value;
        state.universe = null;
        showPage("universe", true);
      }
      if (event.target.id === "universe-group") {
        state.universeGroup = event.target.value;
        renderUniverse();
      }
      if (event.target.id === "universe-reason") {
        state.universeReason = event.target.value;
        renderUniverse();
      }
      if (event.target.id === "universe-industry") {
        state.universeIndustry = event.target.value;
        renderUniverse();
      }
      const historyFilter = {
        "history-market": "historyMarket",
        "history-group": "historyGroup",
        "history-coverage": "historyCoverage",
        "history-sort": "historySort",
      }[event.target.id];
      if (historyFilter) {
        state[historyFilter] = event.target.value;
        state.historyOffset = 0;
        loadHistory().catch((error) => showToast(`查詢失敗：${error.message}`, true));
      }
      if (event.target.id === "history-day") {
        state.historyDay = event.target.value;
        if (!state.historyDay) state.historyCoverage = "all";
        state.historyOffset = 0;
        loadHistory().catch((error) => showToast(`查詢失敗：${error.message}`, true));
      }
      if (event.target.id === "history-batch") {
        state.historyBatch = event.target.value === "all" ? "all" : Number(event.target.value || 55);
      }
    });
    document.addEventListener("click", async (event) => {
      if (event.target.closest("#doc-copy")) {
        const raw = state.doc?.raw || "";
        try {
          await navigator.clipboard.writeText(raw);
          showToast("已複製文件原文");
        } catch (error) {
          showToast(`複製失敗：${error.message}`, true);
        }
      }
    });
  }

  async function loadAuth() {
    try {
      const response = await fetch("/api/auth/me", { cache: "no-store" });
      if (!response.ok) return;
      const payload = await response.json();
      const email = $("#admin-email");
      if (email && payload.email) email.textContent = payload.email;
    } catch (error) {
      // 登入狀態不影響主要研究頁；失敗時保留「已登入」佔位文字。
    }
  }

  async function boot() {
    bindEvents();
    await loadAuth();
    const page = currentPage();
    await showPage(page);
    if (state.runs?.active) startPolling(state.runs.active.id, false);
  }

  boot();
})();
