(() => {
  "use strict";

  const code = document.body.dataset.stock;
  const version = document.body.dataset.version;
  const state = {
    freq: "D",
    overlays: new Set(["sma"]),
    osc: "kd",
    eventType: "all",
    profile: null,
    fundamentals: null,
    events: [],
    charts: { price: null },
    technicalLoaded: false,
    financialLoaded: false,
    pendingLocate: null,
    params: null,
    strategyKey: "",
    candleSeries: null,
    markerPrimitive: null,
    pivotPrimitive: null,
    pivots: true,
    emaLines: false,
    indicatorTab: "sma",
    settingsTimer: null,
    seriesTabs: new Map(),
    emaCloud: null,
    seriesGroups: {},
    smaKeys: [],
    pivotMarkers: [],
    technicalRows: [],
    indicatorRows: [],
    pivotRows: [],
    volumeVisible: true,
    volumeSeries: [],
    quickOpen: false,
    quickIndex: 0,
    quickItems: [],
    quickTimer: null,
    colors: null,
  };
  const DEFAULT_PARAMS = {
    sma: [5, 20, 60, 120, 240],
    bollWindow: 20,
    bollStd: 2,
    emaPairs: [[8, 9], [5, 12], [34, 50]],
    emaSource: "hl2",
    emaType: "ema",
    emaOffset: 0,
    kdWindow: 9,
    kdK: 3,
    kdD: 3,
    rsiWindow: 14,
    macdFast: 12,
    macdSlow: 26,
    macdSignal: 9,
    volumeMa: 20,
    pivotLeft: 5,
    pivotRight: 5,
  };

  const COLORS_KEY = "surp_stock_colors_v1";
  const DEFAULT_COLORS = {
    sma: ["#fbbf24", "#60a5fa", "#c084fc", "#34d399", "#f472b6"],
    boll: { upper: "#94a3b8", middle: "#64748b", lower: "#94a3b8" },
    ema: { up: "#22c55e", down: "#be185d", short: "#86efac", long: "#166534" },
    kd: { k: "#fbbf24", d: "#60a5fa" },
    rsi: "#c084fc",
    macd: { macd: "#5eead4", signal: "#fbbf24", up: "#134e4a", down: "#7f1d1d" },
    volume: { up: "#5eead4", down: "#fb7185", ma: "#fbbf24" },
    pivots: { high: "#fbbf24", low: "#5eead4" },
  };

  const DEFAULT_WATCHLIST = ["2330", "2317", "2454", "2412", "2308"];
  const WATCHLIST_KEY = "surp_watchlist";

  const EMA_CLOUD_STYLES = [
    { up: "#22c55e", down: "#be185d", short: "#86efac", long: "#166534", fill: 0.28 },
    { up: "#4ade80", down: "#f87171", short: "#86efac", long: "#166534", fill: 0.22 },
    { up: "#60a5fa", down: "#fbbf24", short: "#93c5fd", long: "#1d4ed8", fill: 0.20 },
    { up: "#2dd4bf", down: "#f472b6", short: "#5eead4", long: "#0f766e", fill: 0.18 },
    { up: "#22d3ee", down: "#fb923c", short: "#67e8f9", long: "#0e7490", fill: 0.18 },
  ];

  const $ = (selector) => document.querySelector(selector);
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));
  const num = (value, digits = 2, signed = false) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    const text = Number(value).toFixed(digits);
    return signed && Number(value) > 0 ? `+${text}` : text;
  };
  const pct = (value, digits = 1, signed = false) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    const text = `${(Number(value) * 100).toFixed(digits)}%`;
    return signed && Number(value) > 0 ? `+${text}` : text;
  };
  const iso = (value) => String(value || "").slice(0, 10);

  async function api(path) {
    const response = await fetch(path, { cache: "no-store" });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
    return payload;
  }

  function table(rows, columns, empty = "尚無資料") {
    if (!rows.length) return `<div class="empty">${esc(empty)}</div>`;
    return `<table class="stock-table-el"><thead><tr>${columns.map((column) => `<th class="${column.num ? "num" : ""}">${esc(column.label)}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${columns.map((column) => `<td class="${column.num ? "num" : ""}">${column.render(row)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }

  function switchTab(name) {
    document.querySelectorAll("[data-stock-tab]").forEach((button) => {
      button.classList.toggle("active", button.dataset.stockTab === name);
    });
    document.querySelectorAll(".stock-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === `stock-${name}`);
    });
    if (name === "technical") {
      if (!state.technicalLoaded) {
        state.technicalLoaded = true;
        loadTechnical();
      } else {
        window.requestAnimationFrame(() => resizeCharts());
      }
    }
    if (name === "financial" && !state.financialLoaded) {
      state.financialLoaded = true;
      loadFinancials();
    }
  }

  function renderChartTopbar(profile) {
    const symbol = $("#stock-chart-symbol");
    const market = $("#stock-chart-market");
    if (symbol) symbol.textContent = `${profile.stock_id} ${profile.name || ""}`.trim();
    if (market) {
      const status = profile.group === "delisted" ? "下市" : "上市";
      const venue = { twse: "TWSE", tpex: "TPEx" }[profile.market] || profile.market || "";
      market.textContent = [venue, status, profile.industry].filter(Boolean).join(" · ");
    }
  }

  function updateChartOhlc(row, previous = null) {
    const root = $("#stock-chart-ohlc");
    if (!root) return;
    if (!row) {
      root.innerHTML = '<span class="faint">—</span>';
      return;
    }
    const change = previous ? Number(row.close) - Number(previous.close) : null;
    const changePct = change !== null && Number(previous?.close) ? change / Number(previous.close) : null;
    const changeClass = change === null ? "faint" : change >= 0 ? "pos" : "neg";
    root.innerHTML = [
      ["O", row.open],
      ["H", row.high],
      ["L", row.low],
      ["C", row.close],
    ].map(([label, value]) => `<span class="stock-ohlc-item"><i>${label}</i>${num(value, 2)}</span>`).join("") +
      `<span class="stock-ohlc-change ${changeClass}">${change === null ? "—" : `${num(change, 2, true)}（${pct(changePct, 2, true)}）`}</span>`;
  }

  function renderMeta(profile) {
    const status = profile.group === "delisted" ? "下市" : "現行";
    $("#stock-meta").innerHTML = [
      profile.industry,
      status,
      `上市 ${profile.official_listing_date || "未知（待官方來源）"}`,
      profile.delisting_date ? `下市 ${profile.delisting_date}` : "",
      `資料至 ${profile.coverage.price_end || "—"}`,
    ].filter(Boolean).map(esc).join(" · ");
    renderChartTopbar(profile);
  }

  function renderQuickResults() {
    const results = $("#stock-quick-results");
    if (!results) return;
    if (!state.quickItems.length) {
      results.innerHTML = '<div class="stock-quick-empty">沒有符合的股票</div>';
      return;
    }
    results.innerHTML = state.quickItems.map((item, index) => {
      const group = item.group === "delisted" ? "下市" : "現行";
      return `<button type="button" class="stock-quick-item${index === state.quickIndex ? " active" : ""}" data-quick-code="${esc(item.stock_id)}">
        <span class="quick-code">${esc(item.stock_id)}</span>
        <strong>${esc(item.name || "")}</strong>
        <span class="quick-meta">${esc(item.industry || "—")} · ${esc(group)}</span>
      </button>`;
    }).join("");
    const active = results.querySelector(".stock-quick-item.active");
    active?.scrollIntoView({ block: "nearest" });
  }

  function setQuickIndex(index) {
    if (!state.quickItems.length) return;
    state.quickIndex = Math.max(0, Math.min(index, state.quickItems.length - 1));
    const items = document.querySelectorAll(".stock-quick-item");
    items.forEach((item, position) => item.classList.toggle("active", position === state.quickIndex));
    items[state.quickIndex]?.scrollIntoView({ block: "nearest" });
  }

  async function runQuickSearch(query) {
    const input = $("#stock-quick-input");
    const results = $("#stock-quick-results");
    if (!input || !results) return;
    const value = query.trim();
    if (!value) {
      state.quickItems = [];
      results.innerHTML = '<div class="stock-quick-empty">輸入代號或名稱，例如 2303、聯</div>';
      return;
    }
    results.innerHTML = '<div class="stock-quick-empty">搜尋中…</div>';
    try {
      const payload = await api(`/api/stocks/search?q=${encodeURIComponent(value)}&limit=10`);
      if (input.value.trim() !== value) return;
      state.quickItems = payload.items || [];
      state.quickIndex = 0;
      renderQuickResults();
    } catch (error) {
      results.innerHTML = `<div class="stock-quick-empty">搜尋失敗：${esc(error.message)}</div>`;
    }
  }

  function scheduleQuickSearch(query) {
    if (state.quickTimer) clearTimeout(state.quickTimer);
    state.quickTimer = setTimeout(() => {
      state.quickTimer = null;
      runQuickSearch(query);
    }, 120);
  }

  function openQuickSearch(seed = "") {
    const root = $("#stock-quick-search");
    const input = $("#stock-quick-input");
    if (!root || !input) return;
    root.hidden = false;
    state.quickOpen = true;
    input.value = seed;
    input.focus();
    input.setSelectionRange(seed.length, seed.length);
    if (seed.trim()) scheduleQuickSearch(seed);
    else runQuickSearch("");
  }

  function closeQuickSearch() {
    const root = $("#stock-quick-search");
    if (!root) return;
    if (state.quickTimer) {
      clearTimeout(state.quickTimer);
      state.quickTimer = null;
    }
    state.quickOpen = false;
    state.quickItems = [];
    state.quickIndex = 0;
    root.hidden = true;
  }

  function selectQuickResult(code) {
    if (!code) return;
    const url = new URL(location.href);
    url.pathname = `/stocks/${encodeURIComponent(code)}`;
    location.assign(url.toString());
  }

  function bindQuickSearch() {
    const root = $("#stock-quick-search");
    const input = $("#stock-quick-input");
    const results = $("#stock-quick-results");
    if (!root || !input || !results) return;

    input.addEventListener("input", () => scheduleQuickSearch(input.value));
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setQuickIndex(state.quickIndex + 1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        setQuickIndex(state.quickIndex - 1);
      } else if (event.key === "Enter") {
        event.preventDefault();
        const item = state.quickItems[state.quickIndex];
        if (item) selectQuickResult(item.stock_id);
      } else if (event.key === "Escape") {
        event.preventDefault();
        closeQuickSearch();
      }
    });
    results.addEventListener("click", (event) => {
      const item = event.target.closest("[data-quick-code]");
      if (item) selectQuickResult(item.dataset.quickCode);
    });
    document.addEventListener("keydown", (event) => {
      if (event.defaultPrevented) return;
      const target = event.target;
      if (target.closest?.("input, textarea, select, [contenteditable='true']")) return;
      if (event.key === "Escape") {
        if (state.quickOpen) {
          event.preventDefault();
          closeQuickSearch();
        }
        return;
      }
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      const printable = event.key.length === 1 && event.key.trim() !== "";
      const ime = event.key === "Process" || event.key === "Unidentified";
      if (!printable && !ime) return;
      event.preventDefault();
      openQuickSearch(event.key === "/" ? "" : printable ? event.key : "");
    });
    document.addEventListener("click", (event) => {
      if (!state.quickOpen) return;
      if (event.target.closest("#stock-quick-search")) return;
      closeQuickSearch();
    });
  }

  function renderBasic(profile, fundamentals) {
    if (!profile || !fundamentals) return;
    const research = profile.research || {};
    const revenue = (fundamentals.revenue || []).slice(-1)[0];
    const valuation = (fundamentals.valuation || []).slice(-1)[0];
    const cards = [
      ["產業", profile.industry || "—"],
      ["狀態", profile.group === "delisted" ? "下市" : "現行"],
      ["成立日", profile.founded_date || "—"],
      ["上市日", profile.official_listing_date || "未知（待官方來源）"],
      ["行情資料起日（近似）", profile.listing_date || "—"],
      ["資料覆蓋", `${profile.coverage.price_days || 0} 個交易日`],
      ["Q5 入選月數", research.q5_months ?? 0],
      ["平均 SURP", num(research.avg_surp, 2, true)],
      ["最新月營收", revenue ? `${iso(revenue.revenue_month)} · ${Math.round(Number(revenue.revenue) / 1000).toLocaleString()} 千元` : "—"],
      ["最新估值", valuation ? `PBR ${num(valuation.pbr, 2)} · PER ${num(valuation.per, 2)}` : "—"],
    ];
    const cardRoot = $("#stock-basic-cards");
    if (cardRoot) cardRoot.innerHTML = cards.map(([label, value]) => `<div class="stock-card"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`).join("");

    const revenueRows = (fundamentals.revenue || []).slice(-12).reverse();
    const revenueRoot = $("#stock-revenue");
    if (revenueRoot) revenueRoot.innerHTML = table(revenueRows, [
      { label: "月份", render: (row) => esc(iso(row.revenue_month)) },
      { label: "營收（千元）", num: true, render: (row) => row.revenue === null ? "—" : esc(Math.round(Number(row.revenue) / 1000).toLocaleString()) },
      { label: "YoY", num: true, render: (row) => pct(row.yoy, 1, true) },
      { label: "SURP", num: true, render: (row) => num(row.surp, 2, true) },
    ]);
    const valuationRows = (fundamentals.valuation || []).slice(-12).reverse();
    const valuationRoot = $("#stock-valuation");
    if (valuationRoot) valuationRoot.innerHTML = table(valuationRows, [
      { label: "日期", render: (row) => esc(iso(row.date)) },
      { label: "PBR", num: true, render: (row) => num(row.pbr, 2) },
      { label: "PER", num: true, render: (row) => num(row.per, 2) },
      { label: "殖利率", num: true, render: (row) => pct(row.dividend_yield, 2) },
    ]);
  }

  function renderResearch(profile) {
    if (!profile) return;
    const research = profile.research || {};
    $("#stock-research-body").innerHTML = `
      <div class="research-grid">
        <div><span>宇宙版本</span><strong>${esc(profile.selected_as_of || "—")}</strong></div>
        <div><span>入選原因</span><strong>${esc(profile.selection_reason || "—")}</strong></div>
        <div><span>Q5 入選月數</span><strong>${esc(research.q5_months ?? 0)}</strong></div>
        <div><span>平均 SURP</span><strong>${num(research.avg_surp, 2, true)}</strong></div>
        <div><span>Q5 累計貢獻</span><strong>${pct(research.q5_contribution, 1, true)}</strong></div>
        <div><span>結果版本</span><strong>${esc(research.version || version)}</strong></div>
      </div>
      <p><a href="/#/universe">回到宇宙瀏覽</a></p>`;
  }

  const TEX = {
    pe: String.raw`\frac{P}{EPS}`,
    pbr: String.raw`\frac{P}{BVPS}`,
    dividend: String.raw`\frac{DPS}{P}`,
    roe: String.raw`\frac{NI}{\text{Avg Equity}}`,
    netMargin: String.raw`\frac{NI}{Revenue}`,
    debtRatio: String.raw`\frac{Liabilities}{Assets}`,
    revenueYoy: String.raw`\frac{Rev_t-Rev_{t-1}}{Rev_{t-1}}`,
    grossMargin: String.raw`\frac{GP}{Revenue}`,
    operatingMargin: String.raw`\frac{OI}{Revenue}`,
    roa: String.raw`\frac{NI}{\text{Avg Assets}}`,
    currentRatio: String.raw`\frac{CA}{CL}`,
    quickRatio: String.raw`\frac{CA-Inventory}{CL}`,
    inventoryTurnover: String.raw`\frac{COGS}{\text{Avg Inventory}}`,
    receivableTurnover: String.raw`\frac{Revenue}{\text{Avg AR}}`,
    epsYoy: String.raw`\frac{EPS_t-EPS_{t-1}}{EPS_{t-1}}`,
    taxBurden: String.raw`\frac{NI}{Pretax}`,
    interestBurden: String.raw`\frac{Pretax}{EBIT}`,
    ebitMargin: String.raw`\frac{EBIT}{Revenue}`,
    assetTurnover: String.raw`\frac{Revenue}{\text{Avg Assets}}`,
    equityMultiplier: String.raw`\frac{\text{Avg Assets}}{\text{Avg Equity}}`,
    dupont: String.raw`ROE=\frac{NI}{Pretax}\times\frac{Pretax}{EBIT}\times\frac{EBIT}{Revenue}\times\frac{Revenue}{\text{Avg Assets}}\times\frac{\text{Avg Assets}}{\text{Avg Equity}}`,
  };

  function renderMath(root = document) {
    if (!window.katex) return;
    root.querySelectorAll("[data-katex]").forEach((element) => {
      const tex = element.getAttribute("data-katex") || "";
      try {
        element.innerHTML = window.katex.renderToString(tex, {
          throwOnError: false,
          displayMode: element.dataset.display === "true",
        });
      } catch (_) {
        element.textContent = tex;
      }
    });
  }

  function renderFinancial(payload) {
    if (!payload) return;
    const latest = payload.latest || {};
    const ttm = payload.ttm || {};
    const valuation = payload.valuation || {};
    const risk = payload.risk || {};
    const dupont = payload.dupont || {};
    const cards = [
      ["本益比 PE", num(valuation.pe, 2), TEX.pe],
      ["股價淨值比 PBR", num(valuation.pbr, 2), TEX.pbr],
      ["殖利率", pct(valuation.dividend_yield, 2), TEX.dividend],
      ["ROE（TTM）", pct(ttm.roe_ttm ?? latest.roe, 1), TEX.roe],
      ["淨利率（TTM）", pct(ttm.net_margin_ttm ?? latest.net_margin, 1), TEX.netMargin],
      ["負債比", pct(latest.debt_ratio, 1), TEX.debtRatio],
      ["營收 YoY", pct(latest.revenue_yoy, 1, true), TEX.revenueYoy],
      ["EPS（TTM）", num(ttm.eps_ttm ?? latest.eps, 2), null],
    ];
    const summary = $("#stock-fin-summary");
    if (summary) {
      summary.innerHTML = cards.map(([label, value, tex]) => `<div class="stock-card"><span>${esc(label)}</span><strong>${esc(value)}</strong>${tex ? `<small class="card-formula" data-katex="${esc(tex)}"></small>` : ""}</div>`).join("");
      renderMath(summary);
    }

    const dupontRoot = $("#stock-dupont");
    if (dupontRoot) {
      const nodes = [
        ["稅負負擔", pct(dupont.tax_burden, 1), TEX.taxBurden, "稅後淨利 ÷ 稅前淨利；越接近 100%，稅負侵蝕越小。"],
        ["利息負擔", num(dupont.interest_burden, 2), TEX.interestBurden, "稅前淨利 ÷ EBIT；衡量利息費用對獲利的侵蝕。"],
        ["EBIT 利潤率", pct(dupont.ebit_margin, 1), TEX.ebitMargin, "EBIT ÷ 營業收入；本業獲利能力。"],
        ["總資產週轉率", num(dupont.asset_turnover, 2), TEX.assetTurnover, "營業收入 ÷ 平均總資產；資產使用效率。"],
        ["權益乘數", num(dupont.equity_multiplier, 2), TEX.equityMultiplier, "平均總資產 ÷ 平均股東權益；財務槓桿。"],
      ];
      dupontRoot.innerHTML = `
        <div class="dupont-flow">
          ${nodes.map((node, index) => `<div class="dupont-node">
            <span>${esc(node[0])}</span>
            <div class="dupont-formula" data-katex="${esc(node[2])}"></div>
            <strong>${esc(node[1])}</strong>
            <p>${esc(node[3])}</p>
          </div>${index < nodes.length - 1 ? '<div class="dupont-times">×</div>' : ""}`).join("")}
        </div>
        <div class="dupont-result">
          <span data-katex="${esc(TEX.dupont)}"></span>
          <strong>${pct(dupont.roe, 1)}</strong>
        </div>`;
      renderMath(dupontRoot);
    }

    const valuationRoot = $("#stock-fin-valuation");
    if (valuationRoot) {
      valuationRoot.innerHTML = table([
        { label: "PE", value: num(valuation.pe, 2) },
        { label: "PBR", value: num(valuation.pbr, 2) },
        { label: "殖利率", value: pct(valuation.dividend_yield, 2) },
        { label: "盈餘殖利率", value: pct(valuation.earnings_yield, 2) },
        { label: "股價淨值比倒數", value: num(valuation.book_to_market, 3) },
      ], [
        { label: "估值", render: (row) => esc(row.label) },
        { label: "數值", num: true, render: (row) => esc(row.value) },
      ], "尚無估值資料");
    }

    const riskRoot = $("#stock-risk");
    const beta = risk.beta_vs_taiex;
    if (riskRoot) {
      riskRoot.innerHTML = table([
        { label: "年化波動", value: pct(risk.annualized_volatility, 1) },
        { label: "Beta vs TAIEX", value: num(beta, 2) },
        { label: "相關性 vs TAIEX", value: num(risk.correlation_vs_taiex, 2) },
        { label: "窗口", value: `${risk.window_days || 0} 交易日` },
      ], [
        { label: "風險特徵（近一年）", render: (row) => esc(row.label) },
        { label: "數值", num: true, render: (row) => esc(row.value) },
      ], "資料不足");
    }

    const ratioRoot = $("#stock-ratios");
    if (ratioRoot) {
      ratioRoot.innerHTML = table((payload.periods || []).slice(0, 12), [
        { label: "期別", render: (row) => esc(iso(row.date)) },
        { label: "毛利率", num: true, render: (row) => pct(row.gross_margin, 1) },
        { label: "營益率", num: true, render: (row) => pct(row.operating_margin, 1) },
        { label: "淨利率", num: true, render: (row) => pct(row.net_margin, 1) },
        { label: "ROE", num: true, render: (row) => pct(row.roe, 1) },
        { label: "ROA", num: true, render: (row) => pct(row.roa, 1) },
        { label: "負債比", num: true, render: (row) => pct(row.debt_ratio, 1) },
        { label: "流動比", num: true, render: (row) => num(row.current_ratio, 2) },
        { label: "速動比", num: true, render: (row) => num(row.quick_ratio, 2) },
        { label: "存貨週轉", num: true, render: (row) => num(row.inventory_turnover, 2) },
        { label: "應收週轉", num: true, render: (row) => num(row.receivable_turnover, 2) },
        { label: "營收 YoY", num: true, render: (row) => pct(row.revenue_yoy, 1, true) },
        { label: "EPS YoY", num: true, render: (row) => pct(row.eps_yoy, 1, true) },
      ]);
    }

    const notes = [
      ["本益比 PE", TEX.pe, "P = 股價、EPS = 每股盈餘；衡量股價相對盈餘的倍數。"],
      ["股價淨值比 PBR", TEX.pbr, "P = 股價、BVPS = 每股淨值；衡量股價相對帳面價值的倍數。"],
      ["殖利率", TEX.dividend, "DPS = 每股股利、P = 股價；現金股利報酬率。"],
      ["毛利率", TEX.grossMargin, "GP = 毛利、Revenue = 營業收入；產品定價與成本控制的結果。"],
      ["營益率", TEX.operatingMargin, "OI = 營業利益、Revenue = 營業收入；本業經營效率。"],
      ["淨利率", TEX.netMargin, "NI = 稅後淨利、Revenue = 營業收入；最終獲利能力。"],
      ["ROE", TEX.roe, "NI = 稅後淨利、Avg Equity = 平均股東權益；股東資金報酬。"],
      ["ROA", TEX.roa, "NI = 稅後淨利、Avg Assets = 平均總資產；資產報酬。"],
      ["負債比", TEX.debtRatio, "Liabilities = 總負債、Assets = 總資產；財務槓桿與風險。"],
      ["流動比", TEX.currentRatio, "CA = 流動資產、CL = 流動負債；短期償債能力。"],
      ["速動比", TEX.quickRatio, "（CA − Inventory）÷ CL；更嚴格的短期償債能力。"],
      ["存貨週轉", TEX.inventoryTurnover, "COGS = 銷貨成本；平均存貨去化速度。"],
      ["應收週轉", TEX.receivableTurnover, "Revenue ÷ 平均應收帳款（Avg AR）；收款效率。"],
      ["營收 YoY", TEX.revenueYoy, "Rev = 營業收入；本期相對去年同期的成長率。"],
      ["EPS YoY", TEX.epsYoy, "EPS = 每股盈餘；本期相對去年同期的成長率。"],
    ];
    const notesRoot = $("#stock-ratio-notes");
    if (notesRoot) {
      notesRoot.innerHTML = notes.map(([name, tex, desc]) => `<div class="ratio-note">
        <strong>${esc(name)}</strong>
        <div class="ratio-formula" data-katex="${esc(tex)}"></div>
        <p>${esc(desc)}</p>
      </div>`).join("");
      renderMath(notesRoot);
    }
    const note = $("#stock-fin-note");
    if (note) note.textContent = (payload.notes || []).join(" ");
  }

  async function loadFinancials() {
    try {
      const payload = await api(`/api/stocks/${code}/financials?version=${encodeURIComponent(version)}`);
      renderFinancial(payload);
    } catch (error) {
      const summary = $("#stock-fin-summary");
      if (summary) summary.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    }
  }

  function renderEvents() {
    const items = state.events.filter((item) => state.eventType === "all" || item.type === state.eventType);
    const rows = [...items].sort((a, b) => String(b.date).localeCompare(String(a.date))).slice(0, 120);
    $("#stock-events").innerHTML = table(rows, [
      { label: "日期", render: (row) => esc(row.date) },
      { label: "類型", render: (row) => `<span class="event-label">${esc(row.label)}</span>` },
      { label: "SURP", num: true, render: (row) => num(row.surp, 2, true) },
      { label: "Q5", render: (row) => row.q5 ? "是" : "—" },
      { label: "", render: (row) => `<button type="button" class="event-locate" data-event-date="${esc(row.date)}">圖上定位</button>` },
    ], "此類型沒有事件");
  }

  function destroyCharts() {
    if (state.emaCloud?.cleanup) {
      state.emaCloud.cleanup();
      state.emaCloud = null;
    }
    for (const key of Object.keys(state.charts)) {
      if (state.charts[key]) {
        state.charts[key].remove();
        state.charts[key] = null;
      }
    }
    state.seriesGroups = {};
    state.volumeSeries = [];
    state.pivotPrimitive = null;
    state.pivotMarkers = [];
  }

  const CHART_ASPECT = 1.6;

  function chartHeight(width) {
    return Math.max(520, Math.min(900, Math.round(width / CHART_ASPECT)));
  }

  function resizeCharts() {
    const chart = state.charts.price;
    const element = $("#stock-chart");
    if (chart && element && element.clientWidth > 0) {
      const width = element.clientWidth;
      const height = chartHeight(width);
      chart.applyOptions({ width, height });
      const panes = chart.panes();
      if (panes[1]) panes[1].setHeight(150);
      if (panes[0]) panes[0].setHeight(Math.max(320, height - 150));
      state.emaCloud?.redraw?.();
    }
  }

  function scheduleChartResize() {
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => resizeCharts());
    });
  }

  function baseOptions(height, textColor = "#8b98a9") {
    return {
      layout: {
        background: { color: "#0b1119" },
        textColor,
        attributionLogo: true,
        panes: {
          separatorColor: "#1f2a37",
          separatorHoverColor: "rgba(94,234,212,.15)",
        },
      },
      grid: { vertLines: { color: "#1f2a37" }, horzLines: { color: "#1f2a37" } },
      rightPriceScale: { borderColor: "#1f2a37" },
      timeScale: { borderColor: "#1f2a37", timeVisible: false },
      height,
      autoSize: true,
    };
  }

  function lineSeries(chart, color, width = 1, tab = "", paneIndex = 0, priceScaleId = null) {
    const options = {
      color, lineWidth: width, priceLineVisible: false, lastValueVisible: false,
    };
    if (priceScaleId) options.priceScaleId = priceScaleId;
    const series = chart.addSeries(LightweightCharts.LineSeries, options, paneIndex);
    if (tab) state.seriesTabs.set(series, tab);
    return series;
  }

  function emaCloudPairs(params) {
    const pairs = params?.emaPairs || DEFAULT_PARAMS.emaPairs;
    return pairs.slice(0, EMA_CLOUD_STYLES.length);
  }

  function handleIndicatorDblClick(param) {
    if (!param?.point) return;
    const hovered = state.seriesTabs.get(param.hoveredSeries);
    if (hovered) {
      openIndicatorSettings(hovered);
      return;
    }
    // 線條很細，允許雙擊線附近 12px；以該 series 的價格座標換算距離。
    const candidates = [];
    for (const [series, data] of param.seriesData || []) {
      const tab = state.seriesTabs.get(series);
      if (!tab) continue;
      const value = data?.value ?? data?.close;
      if (value === null || value === undefined) continue;
      const y = series.priceToCoordinate?.(Number(value));
      if (y === null || y === undefined) continue;
      candidates.push({ tab, distance: Math.abs(Number(y) - Number(param.point.y)) });
    }
    candidates.sort((a, b) => a.distance - b.distance);
    if (candidates[0] && candidates[0].distance <= 12) {
      openIndicatorSettings(candidates[0].tab);
    }
  }

  function drawEmaClouds(priceChart, candle, rows, indicatorByDate, params) {
    const container = $("#stock-chart");
    if (!container) return null;
    container.querySelector(".ema-cloud-layer")?.remove();
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.classList.add("ema-cloud-layer");
    svg.setAttribute("aria-hidden", "true");
    container.appendChild(svg);

    const pairs = emaCloudPairs(params);
    const series = [];
    const pairPoints = pairs.map(([shortWindow, longWindow], index) => {
      const palette = state.colors?.ema || DEFAULT_COLORS.ema;
      const style = {
        ...EMA_CLOUD_STYLES[index % EMA_CLOUD_STYLES.length],
        up: palette.up,
        down: palette.down,
        short: palette.short,
        long: palette.long,
      };
      const shortKey = `ema_cloud_${index + 1}_short`;
      const longKey = `ema_cloud_${index + 1}_long`;
      const points = rows.map((row) => {
        const values = indicatorByDate.get(iso(row.date));
        const shortValue = values?.[shortKey];
        const longValue = values?.[longKey];
        if (shortValue === null || shortValue === undefined || longValue === null || longValue === undefined) {
          return null;
        }
        return { time: iso(row.date), short: Number(shortValue), long: Number(longValue) };
      }).filter(Boolean);
      if (!points.length) return null;
      const shortLine = lineSeries(priceChart, style.short, 1, "ema_clouds");
      shortLine.setData(points.map((point) => ({ time: point.time, value: point.short })));
      const longLine = lineSeries(priceChart, style.long, 2, "ema_clouds");
      longLine.setData(points.map((point) => ({ time: point.time, value: point.long })));
      series.push(shortLine, longLine);
      return { points, style, shortWindow, longWindow };
    }).filter(Boolean);

    const redraw = () => {
      const width = container.clientWidth;
      const height = container.clientHeight;
      if (!width || !height) return;
      svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
      svg.setAttribute("width", String(width));
      svg.setAttribute("height", String(height));
      svg.innerHTML = "";
      const timeScale = priceChart.timeScale();
      const palette = state.colors?.ema || DEFAULT_COLORS.ema;
      for (const pair of pairPoints) {
        const style = { ...pair.style, up: palette.up, down: palette.down };
        const coords = pair.points.map((point) => {
          const x = timeScale.timeToCoordinate(point.time);
          const yShort = candle.priceToCoordinate(point.short);
          const yLong = candle.priceToCoordinate(point.long);
          if (x === null || yShort === null || yLong === null) return null;
          return { x, yShort, yLong, up: point.short >= point.long };
        }).filter(Boolean);
        if (coords.length < 2) continue;
        const runs = [];
        let run = null;
        for (let index = 0; index < coords.length - 1; index += 1) {
          const relation = coords[index].up;
          if (!run || run.relation !== relation) {
            run = { relation, points: [coords[index]] };
            runs.push(run);
          }
          run.points.push(coords[index + 1]);
        }
        for (const segment of runs) {
          const top = segment.points.map((point) => `L ${point.x} ${point.yShort}`).join(" ");
          const bottom = [...segment.points].reverse().map((point) => `L ${point.x} ${point.yLong}`).join(" ");
          const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
          path.setAttribute("d", `M ${segment.points[0].x} ${segment.points[0].yShort} ${top} ${bottom} Z`);
          path.setAttribute("fill", segment.relation ? style.up : style.down);
          path.setAttribute("fill-opacity", String(style.fill));
          svg.appendChild(path);
        }
      }
    };

    priceChart.timeScale().subscribeVisibleLogicalRangeChange(redraw);
    window.addEventListener("resize", redraw);
    window.requestAnimationFrame(redraw);

    return {
      cleanup: () => {
        priceChart.timeScale().unsubscribeVisibleLogicalRangeChange(redraw);
        window.removeEventListener("resize", redraw);
        svg.remove();
      },
      lines: series,
      svg,
      redraw,
    };
  }

  function buildPivotMarkers(rows, pivots, colors) {
    const valid = new Set(rows.map((row) => iso(row.date)));
    return pivots
      .filter((pivot) => valid.has(iso(pivot.date)))
      .map((pivot) => ({
        time: iso(pivot.date),
        position: pivot.type === "high" ? "aboveBar" : "belowBar",
        color: pivot.type === "high" ? colors.pivots.high : colors.pivots.low,
        shape: pivot.type === "high" ? "arrowDown" : "arrowUp",
        text: num(pivot.price, 2),
      }));
  }

  function drawTechnicals(rows, indicators, pivots = []) {
    destroyCharts();
    state.technicalRows = rows;
    state.indicatorRows = indicators;
    state.pivotRows = pivots;
    state.seriesTabs = new Map();
    state.pivotPrimitive = null;
    state.seriesGroups = { sma: [], bollinger: [], kd: [], rsi: [], macd: [] };
    const indicatorByDate = new Map(indicators.map((row) => [iso(row.date), row]));
    const colors = state.colors || DEFAULT_COLORS;

    const chartElement = $("#stock-chart");
    const chartWidth = chartElement.clientWidth;
    const chartPixelHeight = chartHeight(chartWidth);
    const chartOptions = baseOptions(chartPixelHeight, "#e6edf3");
    chartOptions.autoSize = false;
    chartOptions.width = chartWidth;
    const priceChart = LightweightCharts.createChart(chartElement, chartOptions);
    const volume = priceChart.addSeries(LightweightCharts.HistogramSeries, {
      priceScaleId: "volume",
      priceFormat: { type: "volume" },
      priceLineVisible: false,
      lastValueVisible: false,
    }, 0);
    volume.setData(rows.map((row) => ({
      time: iso(row.date), value: row.volume,
      color: row.close >= row.open
        ? withAlpha(colors.volume.up, "6b")
        : withAlpha(colors.volume.down, "6b"),
    })));
    const volumeMa = lineSeries(priceChart, colors.volume.ma, 1, "volume", 0, "volume");
    volumeMa.setData(rows.map((row) => {
      const value = indicatorByDate.get(iso(row.date))?.volume_ma;
      return value === null || value === undefined ? null : { time: iso(row.date), value };
    }).filter(Boolean));
    state.volumeSeries = [volume, volumeMa];
    state.volumeSeries.forEach((series) => series.applyOptions({ visible: state.volumeVisible }));
    state.seriesTabs.set(volume, "volume");
    state.seriesTabs.set(volumeMa, "volume");
    priceChart.priceScale("volume").applyOptions({
      scaleMargins: { top: 0.8, bottom: 0 },
      borderVisible: false,
    });
    const candle = priceChart.addSeries(LightweightCharts.CandlestickSeries, {
      upColor: "#5eead4", downColor: "#fb7185", borderVisible: false,
      wickUpColor: "#5eead4", wickDownColor: "#fb7185",
    });
    candle.setData(rows.map((row) => ({
      time: iso(row.date), open: row.open, high: row.high, low: row.low, close: row.close,
    })));
    const rowByTime = new Map(rows.map((row, index) => [iso(row.date), { row, previous: rows[index - 1] || null }]));
    updateChartOhlc(rows.at(-1), rows.at(-2));
    priceChart.subscribeCrosshairMove((param) => {
      const bar = param.seriesData.get(candle);
      if (bar) {
        const entry = rowByTime.get(iso(bar.time));
        updateChartOhlc(bar, entry?.previous || null);
      } else {
        updateChartOhlc(rows.at(-1), rows.at(-2));
      }
    });
    state.candleSeries = candle;
    state.markerPrimitive = null;
    state.pivotMarkers = buildPivotMarkers(rows, pivots, colors);
    if (state.pivotMarkers.length) {
      state.pivotPrimitive = LightweightCharts.createSeriesMarkers(
        candle,
        state.pivots ? state.pivotMarkers : [],
      );
    }

    const smaKeys = Object.keys(indicators[0] || {})
      .filter((key) => /^sma_\d+$/.test(key))
      .sort((a, b) => Number(a.split("_")[1]) - Number(b.split("_")[1]));
    state.smaKeys = smaKeys;
    const smaColors = colors.sma;
    const smaVisible = state.overlays.has("sma");
    smaKeys.forEach((key, index) => {
      const line = lineSeries(priceChart, smaColors[index % smaColors.length], 1, "sma");
      line.setData(rows.map((row) => {
        const value = indicatorByDate.get(iso(row.date))?.[key];
        return value === null || value === undefined ? null : { time: iso(row.date), value };
      }).filter(Boolean));
      line.applyOptions({ visible: smaVisible });
      state.seriesGroups.sma.push(line);
    });
    const bollVisible = state.overlays.has("bollinger");
    for (const [key, color] of [
      ["boll_upper", colors.boll.upper],
      ["boll_middle", colors.boll.middle],
      ["boll_lower", colors.boll.lower],
    ]) {
      const line = lineSeries(priceChart, color, 1, "bollinger");
      line.setData(rows.map((row) => {
        const value = indicatorByDate.get(iso(row.date))?.[key];
        return value === null || value === undefined ? null : { time: iso(row.date), value };
      }).filter(Boolean));
      line.applyOptions({ visible: bollVisible });
      state.seriesGroups.bollinger.push(line);
    }
    state.emaCloud = drawEmaClouds(priceChart, candle, rows, indicatorByDate, state.params);
    if (state.emaCloud) {
      const cloudVisible = state.overlays.has("ema_clouds");
      state.emaCloud.lines.forEach((line) => line.applyOptions({ visible: cloudVisible && state.emaLines }));
      state.emaCloud.svg.style.display = cloudVisible ? "" : "none";
      if (cloudVisible) state.emaCloud.redraw();
    }
    state.charts.price = priceChart;
    priceChart.subscribeDblClick(handleIndicatorDblClick);

    const kdVisible = state.osc === "kd";
    for (const [key, color] of [["k", colors.kd.k], ["d", colors.kd.d]]) {
      const line = lineSeries(priceChart, color, 1.2, "kd", 1);
      line.setData(rows.map((row) => {
        const value = indicatorByDate.get(iso(row.date))?.[key];
        return value === null || value === undefined ? null : { time: iso(row.date), value };
      }).filter(Boolean));
      line.applyOptions({ visible: kdVisible });
      state.seriesGroups.kd.push(line);
    }
    const rsiVisible = state.osc === "rsi";
    const rsiLine = lineSeries(priceChart, colors.rsi, 1.2, "rsi", 1);
    rsiLine.setData(rows.map((row) => {
      const value = indicatorByDate.get(iso(row.date))?.rsi;
      return value === null || value === undefined ? null : { time: iso(row.date), value };
    }).filter(Boolean));
    rsiLine.applyOptions({ visible: rsiVisible });
    state.seriesGroups.rsi.push(rsiLine);
    const macdVisible = state.osc === "macd";
    const histogram = priceChart.addSeries(LightweightCharts.HistogramSeries, {
      priceLineVisible: false, lastValueVisible: false,
    }, 1);
    histogram.setData(rows.map((row) => {
      const value = indicatorByDate.get(iso(row.date))?.histogram;
      return value === null || value === undefined ? null : {
        time: iso(row.date), value,
        color: value >= 0 ? colors.macd.up : colors.macd.down,
      };
    }).filter(Boolean));
    histogram.applyOptions({ visible: macdVisible });
    state.seriesGroups.macd.push(histogram);
    for (const [key, color] of [["macd", colors.macd.macd], ["signal", colors.macd.signal]]) {
      const line = lineSeries(priceChart, color, 1.1, "macd", 1);
      line.setData(rows.map((row) => {
        const value = indicatorByDate.get(iso(row.date))?.[key];
        return value === null || value === undefined ? null : { time: iso(row.date), value };
      }).filter(Boolean));
      line.applyOptions({ visible: macdVisible });
      state.seriesGroups.macd.push(line);
    }
    const setPaneHeights = () => {
      const panes = priceChart.panes();
      if (panes[1]) panes[1].setHeight(150);
      if (panes[0]) panes[0].setHeight(Math.max(320, chartPixelHeight - 150));
    };
    setTimeout(setPaneHeights, 80);
    setTimeout(setPaneHeights, 400);
    $("#stock-chart-note").textContent = `${rows.length} 筆 · 還原價 · 週期 ${state.freq} · ${state.osc.toUpperCase()}`;
    renderLegend();
    if (state.pendingLocate) {
      const date = state.pendingLocate;
      state.pendingLocate = null;
      applyLocate(date);
    }
    if (state.strategyKey) loadStrategySignals();
  }

  function renderLegend() {
    const params = state.params || DEFAULT_PARAMS;
    const colors = state.colors || DEFAULT_COLORS;
    const legend = [];
    if (state.overlays.has("sma") && state.smaKeys.length) {
      const windows = state.smaKeys.map((key) => key.split("_")[1]).join(" / ");
      legend.push([colors.sma[0], `SMA ${windows}`, "sma"]);
    }
    if (state.overlays.has("bollinger")) {
      legend.push([colors.boll.upper, `BOLL ${params.bollWindow} / ${params.bollStd}σ`, "bollinger"]);
    }
    if (state.overlays.has("ema_clouds")) {
      const pairs = emaCloudPairs(params).map(([shortWindow, longWindow]) => `${shortWindow}/${longWindow}`).join(" · ");
      legend.push([colors.ema.up, `EMA 雲 ${pairs}`, "ema_clouds"]);
    }
    if (state.osc === "kd") legend.push([colors.kd.k, `KD ${params.kdWindow} / ${params.kdK} / ${params.kdD}`, "kd"]);
    if (state.osc === "rsi") legend.push([colors.rsi, `RSI ${params.rsiWindow}`, "rsi"]);
    if (state.osc === "macd") legend.push([colors.macd.macd, `MACD ${params.macdFast} / ${params.macdSlow} / ${params.macdSignal}`, "macd"]);
    if (state.pivots) legend.push([colors.pivots.high, `高低價 ${params.pivotLeft} / ${params.pivotRight}`, "pivots"]);
    legend.push([colors.volume.ma, `成交量 · 量均 ${params.volumeMa}`, "volume"]);
    const legendRoot = $("#stock-legend");
    if (legendRoot) {
      legendRoot.innerHTML = legend.map(([color, label, tab]) => `<span class="legend-item" data-legend-tab="${esc(tab)}" title="雙擊開啟指標設定"${tab === "volume" && !state.volumeVisible ? " hidden" : ""}><i style="background:${color}"></i>${esc(label)}</span>`).join("");
    }
  }

  function applyIndicatorState() {
    if (!state.charts.price) {
      loadTechnical();
      return;
    }
    const groups = state.seriesGroups || {};
    const smaVisible = state.overlays.has("sma");
    (groups.sma || []).forEach((series) => series.applyOptions({ visible: smaVisible }));
    const bollVisible = state.overlays.has("bollinger");
    (groups.bollinger || []).forEach((series) => series.applyOptions({ visible: bollVisible }));
    if (state.emaCloud) {
      const cloudVisible = state.overlays.has("ema_clouds");
      state.emaCloud.lines.forEach((series) => series.applyOptions({
        visible: cloudVisible && state.emaLines,
      }));
      state.emaCloud.svg.style.display = cloudVisible ? "" : "none";
      if (cloudVisible) state.emaCloud.redraw();
    }
    ["kd", "rsi", "macd"].forEach((key) => {
      const visible = state.osc === key;
      (groups[key] || []).forEach((series) => series.applyOptions({ visible }));
    });
    if (state.pivotPrimitive) {
      state.pivotPrimitive.setMarkers(state.pivots ? state.pivotMarkers : []);
    }
    $("#stock-chart-note").textContent = `${state.technicalRows.length} 筆 · 還原價 · 週期 ${state.freq} · ${state.osc.toUpperCase()}`;
    renderLegend();
  }

  function readEmaPairs() {
    const pairs = [];
    for (let index = 1; index <= 5; index += 1) {
      const shortText = $(`#param-ema-short-${index}`)?.value.trim() || "";
      const longText = $(`#param-ema-long-${index}`)?.value.trim() || "";
      if (!shortText && !longText) continue;
      const short = Number(shortText);
      const long = Number(longText);
      if (!Number.isInteger(short) || !Number.isInteger(long)) {
        throw new Error(`EMA 雲第 ${index} 組需填入整數`);
      }
      if (short < 2 || long > 500 || short >= long) {
        throw new Error(`EMA 雲第 ${index} 組需 2–500，且 short < long`);
      }
      pairs.push([short, long]);
    }
    if (!pairs.length) throw new Error("EMA 雲至少需要 1 組週期");
    return pairs;
  }

  function setParamValue(id, value) {
    const input = $(`#${id}`);
    if (!input) return;
    input.value = value === null || value === undefined ? "" : String(value);
  }

  function syncIndicatorForm() {
    const params = state.params;
    if (!params) return;
    setParamValue("param-sma", params.sma.join(","));
    setParamValue("param-boll-window", params.bollWindow);
    setParamValue("param-boll-std", params.bollStd);
    setParamValue("param-kd-window", params.kdWindow);
    setParamValue("param-kd-k", params.kdK);
    setParamValue("param-kd-d", params.kdD);
    setParamValue("param-rsi", params.rsiWindow);
    setParamValue("param-macd-fast", params.macdFast);
    setParamValue("param-macd-slow", params.macdSlow);
    setParamValue("param-macd-signal", params.macdSignal);
    setParamValue("param-volume-ma", params.volumeMa);
    setParamValue("param-pivot-left", params.pivotLeft);
    setParamValue("param-pivot-right", params.pivotRight);
    const pairs = params.emaPairs || DEFAULT_PARAMS.emaPairs;
    for (let index = 1; index <= 5; index += 1) {
      const pair = pairs[index - 1];
      setParamValue(`param-ema-short-${index}`, pair ? pair[0] : "");
      setParamValue(`param-ema-long-${index}`, pair ? pair[1] : "");
    }
    const source = $("#param-ema-source");
    if (source) source.value = params.emaSource || "hl2";
    const type = $("#param-ema-type");
    if (type) type.value = params.emaType || "ema";
    setParamValue("param-ema-offset", params.emaOffset ?? 0);
    const lines = $("#param-ema-lines");
    if (lines) lines.checked = Boolean(state.emaLines);
    document.querySelectorAll("[data-stock-ema-lines]").forEach((button) => {
      button.classList.toggle("active", state.emaLines);
    });
  }

  function setIndicatorTab(tab) {
    const buttons = Array.from(document.querySelectorAll("[data-indicator-tab]"));
    if (!buttons.some((button) => button.dataset.indicatorTab === tab)) tab = "sma";
    state.indicatorTab = tab;
    buttons.forEach((button) => {
      const active = button.dataset.indicatorTab === tab;
      button.classList.toggle("active", active);
      button.setAttribute("aria-selected", String(active));
    });
    document.querySelectorAll("[data-indicator-section]").forEach((section) => {
      section.classList.toggle("active", section.dataset.indicatorSection === tab);
    });
    const body = $(".indicator-modal-body");
    if (body) body.scrollTop = 0;
  }

  function resetIndicatorPanelPosition() {
    const panel = $("#indicator-settings .indicator-modal-panel");
    if (!panel) return;
    panel.style.left = "";
    panel.style.top = "";
    panel.style.transform = "";
  }

  function openIndicatorSettings(tab = state.indicatorTab || "sma") {
    syncIndicatorForm();
    syncColorInputs();
    setIndicatorTab(tab);
    const modal = $("#indicator-settings");
    if (!modal) return;
    resetIndicatorPanelPosition();
    modal.classList.add("open");
    modal.setAttribute("aria-hidden", "false");
    $("#param-status").textContent = "";
  }

  function closeIndicatorSettings() {
    const modal = $("#indicator-settings");
    if (!modal) return;
    modal.classList.remove("open");
    modal.setAttribute("aria-hidden", "true");
  }

  function readParams() {
    const smaInput = $("#param-sma");
    if (!smaInput) return { ...DEFAULT_PARAMS, sma: [...DEFAULT_PARAMS.sma] };
    const sma = smaInput.value.split(",").map((value) => Number(value.trim())).filter((value) => Number.isFinite(value));
    if (!sma.length || sma.length > 5 || sma.some((value) => value < 2 || value > 500)) {
      throw new Error("SMA 需 1–5 個、每個 2–500");
    }
    const params = {
      sma: [...new Set(sma)].sort((a, b) => a - b),
      bollWindow: Number($("#param-boll-window").value),
      bollStd: Number($("#param-boll-std").value),
      emaPairs: readEmaPairs(),
      emaLines: Boolean($("#param-ema-lines")?.checked),
      emaSource: $("#param-ema-source")?.value || "hl2",
      emaType: $("#param-ema-type")?.value || "ema",
      emaOffset: Number($("#param-ema-offset")?.value || 0),
      kdWindow: Number($("#param-kd-window").value),
      kdK: Number($("#param-kd-k").value),
      kdD: Number($("#param-kd-d").value),
      rsiWindow: Number($("#param-rsi").value),
      macdFast: Number($("#param-macd-fast").value),
      macdSlow: Number($("#param-macd-slow").value),
      macdSignal: Number($("#param-macd-signal").value),
      volumeMa: Number($("#param-volume-ma")?.value || DEFAULT_PARAMS.volumeMa),
      pivotLeft: Number($("#param-pivot-left")?.value || DEFAULT_PARAMS.pivotLeft),
      pivotRight: Number($("#param-pivot-right")?.value || DEFAULT_PARAMS.pivotRight),
    };
    if (params.bollWindow < 2 || params.bollWindow > 250) throw new Error("布林週期需 2–250");
    if (params.bollStd < 0.5 || params.bollStd > 5) throw new Error("布林倍數需 0.5–5");
    if (params.kdWindow < 2 || params.kdWindow > 120) throw new Error("KD 週期需 2–120");
    if (params.kdK < 1 || params.kdK > 20 || params.kdD < 1 || params.kdD > 20) throw new Error("KD 平滑需 1–20");
    if (params.rsiWindow < 2 || params.rsiWindow > 120) throw new Error("RSI 週期需 2–120");
    if (params.macdFast < 2 || params.macdFast > 100 || params.macdSlow < 3 || params.macdSlow > 250 || params.macdSignal < 2 || params.macdSignal > 100) throw new Error("MACD 參數超出範圍");
    if (!Number.isInteger(params.emaOffset) || params.emaOffset < 0 || params.emaOffset > 50) throw new Error("EMA 雲 offset 需 0–50");
    if (params.macdFast >= params.macdSlow) throw new Error("MACD 快線必須小於慢線");
    if (params.pivotLeft < 1 || params.pivotLeft > 50 || params.pivotRight < 1 || params.pivotRight > 50) throw new Error("波段左右需 1–50");
    return params;
  }

  function cloneColors(source = DEFAULT_COLORS) {
    return JSON.parse(JSON.stringify(source));
  }

  function loadColors() {
    try {
      const saved = JSON.parse(localStorage.getItem(COLORS_KEY) || "{}");
      const colors = cloneColors();
      if (Array.isArray(saved.sma)) colors.sma = colors.sma.map((value, index) => saved.sma[index] || value);
      for (const key of ["boll", "ema", "kd", "macd", "volume", "pivots"]) {
        if (saved[key] && typeof saved[key] === "object") Object.assign(colors[key], saved[key]);
      }
      if (typeof saved.rsi === "string") colors.rsi = saved.rsi;
      return colors;
    } catch (_) {
      return cloneColors();
    }
  }

  function saveColors() {
    try {
      localStorage.setItem(COLORS_KEY, JSON.stringify(state.colors || DEFAULT_COLORS));
    } catch (_) {
      /* localStorage 不可用時只保留本次 */
    }
  }

  function readColors() {
    const value = (id, fallback) => $(`#${id}`)?.value || fallback;
    const colors = {
      sma: [1, 2, 3, 4, 5].map((index) => value(`color-sma-${index}`, DEFAULT_COLORS.sma[index - 1])),
      boll: {
        upper: value("color-boll-upper", DEFAULT_COLORS.boll.upper),
        middle: value("color-boll-middle", DEFAULT_COLORS.boll.middle),
        lower: value("color-boll-lower", DEFAULT_COLORS.boll.lower),
      },
      ema: {
        up: value("color-ema-up", DEFAULT_COLORS.ema.up),
        down: value("color-ema-down", DEFAULT_COLORS.ema.down),
        short: value("color-ema-short", DEFAULT_COLORS.ema.short),
        long: value("color-ema-long", DEFAULT_COLORS.ema.long),
      },
      kd: {
        k: value("color-kd-k", DEFAULT_COLORS.kd.k),
        d: value("color-kd-d", DEFAULT_COLORS.kd.d),
      },
      rsi: value("color-rsi", DEFAULT_COLORS.rsi),
      macd: {
        macd: value("color-macd", DEFAULT_COLORS.macd.macd),
        signal: value("color-macd-signal", DEFAULT_COLORS.macd.signal),
        up: value("color-macd-up", DEFAULT_COLORS.macd.up),
        down: value("color-macd-down", DEFAULT_COLORS.macd.down),
      },
      volume: {
        up: value("color-volume-up", DEFAULT_COLORS.volume.up),
        down: value("color-volume-down", DEFAULT_COLORS.volume.down),
        ma: value("color-volume-ma", DEFAULT_COLORS.volume.ma),
      },
      pivots: {
        high: value("color-pivot-high", DEFAULT_COLORS.pivots.high),
        low: value("color-pivot-low", DEFAULT_COLORS.pivots.low),
      },
    };
    state.colors = colors;
    saveColors();
    return colors;
  }

  function syncColorInputs() {
    const colors = state.colors || loadColors();
    state.colors = colors;
    colors.sma.forEach((color, index) => setParamValue(`color-sma-${index + 1}`, color));
    setParamValue("color-boll-upper", colors.boll.upper);
    setParamValue("color-boll-middle", colors.boll.middle);
    setParamValue("color-boll-lower", colors.boll.lower);
    setParamValue("color-ema-up", colors.ema.up);
    setParamValue("color-ema-down", colors.ema.down);
    setParamValue("color-ema-short", colors.ema.short);
    setParamValue("color-ema-long", colors.ema.long);
    setParamValue("color-kd-k", colors.kd.k);
    setParamValue("color-kd-d", colors.kd.d);
    setParamValue("color-rsi", colors.rsi);
    setParamValue("color-macd", colors.macd.macd);
    setParamValue("color-macd-signal", colors.macd.signal);
    setParamValue("color-macd-up", colors.macd.up);
    setParamValue("color-macd-down", colors.macd.down);
    setParamValue("color-volume-up", colors.volume.up);
    setParamValue("color-volume-down", colors.volume.down);
    setParamValue("color-volume-ma", colors.volume.ma);
    setParamValue("color-pivot-high", colors.pivots.high);
    setParamValue("color-pivot-low", colors.pivots.low);
  }

  function withAlpha(color, alpha = "99") {
    return typeof color === "string" && /^#[0-9a-f]{6}$/i.test(color) ? `${color}${alpha}` : color;
  }

  function paramQuery(params) {
    return new URLSearchParams({
      sma_windows: params.sma.join(","),
      boll_window: String(params.bollWindow),
      boll_std: String(params.bollStd),
      ema_pairs: params.emaPairs.map((pair) => pair.join(":")).join(","),
      ema_source: params.emaSource,
      ema_type: params.emaType,
      ema_offset: String(params.emaOffset),
      kd_window: String(params.kdWindow),
      kd_k: String(params.kdK),
      kd_d: String(params.kdD),
      rsi_window: String(params.rsiWindow),
      macd_fast: String(params.macdFast),
      macd_slow: String(params.macdSlow),
      macd_signal: String(params.macdSignal),
      volume_ma: String(params.volumeMa),
    }).toString();
  }

  function resetParams() {
    if (!$("#param-sma")) return;
    setParamValue("param-sma", DEFAULT_PARAMS.sma.join(","));
    setParamValue("param-boll-window", DEFAULT_PARAMS.bollWindow);
    setParamValue("param-boll-std", DEFAULT_PARAMS.bollStd);
    setParamValue("param-kd-window", DEFAULT_PARAMS.kdWindow);
    setParamValue("param-kd-k", DEFAULT_PARAMS.kdK);
    setParamValue("param-kd-d", DEFAULT_PARAMS.kdD);
    setParamValue("param-rsi", DEFAULT_PARAMS.rsiWindow);
    setParamValue("param-macd-fast", DEFAULT_PARAMS.macdFast);
    setParamValue("param-macd-slow", DEFAULT_PARAMS.macdSlow);
    setParamValue("param-macd-signal", DEFAULT_PARAMS.macdSignal);
    setParamValue("param-volume-ma", DEFAULT_PARAMS.volumeMa);
    setParamValue("param-pivot-left", DEFAULT_PARAMS.pivotLeft);
    setParamValue("param-pivot-right", DEFAULT_PARAMS.pivotRight);
    for (let index = 1; index <= 5; index += 1) {
      const pair = DEFAULT_PARAMS.emaPairs[index - 1];
      setParamValue(`param-ema-short-${index}`, pair ? pair[0] : "");
      setParamValue(`param-ema-long-${index}`, pair ? pair[1] : "");
    }
    setParamValue("param-ema-source", DEFAULT_PARAMS.emaSource);
    setParamValue("param-ema-type", DEFAULT_PARAMS.emaType);
    setParamValue("param-ema-offset", DEFAULT_PARAMS.emaOffset);
    const lines = $("#param-ema-lines");
    if (lines) lines.checked = false;
    state.colors = cloneColors();
    syncColorInputs();
    $("#param-status").textContent = "已載入預設";
    scheduleLiveApply();
  }

  function scheduleLiveApply() {
    clearTimeout(state.settingsTimer);
    state.settingsTimer = setTimeout(() => applyParams({ close: false }), 300);
  }

  async function applyParams(options = {}) {
    if (!$("#param-sma")) return;
    const close = options.close !== false;
    try {
      state.params = readParams();
      state.colors = readColors();
      state.emaLines = Boolean($("#param-ema-lines")?.checked);
      document.querySelectorAll("[data-stock-ema-lines]").forEach((button) => {
        button.classList.toggle("active", state.emaLines);
      });
      $("#param-status").textContent = "套用中…";
      if (close) closeIndicatorSettings();
      state.technicalLoaded = true;
      await loadTechnical();
    } catch (error) {
      $("#param-status").textContent = `參數錯誤：${error.message}`;
    }
  }

  function applyColorsOnly() {
    if (!state.charts.price) return;
    const colors = readColors();
    const groups = state.seriesGroups || {};
    const rows = state.technicalRows || [];
    const indicatorByDate = new Map((state.indicatorRows || []).map((row) => [iso(row.date), row]));
    (groups.sma || []).forEach((series, index) => {
      series.applyOptions({ color: colors.sma[index] || DEFAULT_COLORS.sma[index] });
    });
    const boll = groups.bollinger || [];
    [colors.boll.upper, colors.boll.middle, colors.boll.lower].forEach((color, index) => {
      boll[index]?.applyOptions({ color });
    });
    if (state.emaCloud) {
      state.emaCloud.lines.forEach((series, index) => {
        series.applyOptions({ color: index % 2 === 0 ? colors.ema.short : colors.ema.long });
      });
      state.emaCloud.redraw?.();
    }
    const kd = groups.kd || [];
    kd[0]?.applyOptions({ color: colors.kd.k });
    kd[1]?.applyOptions({ color: colors.kd.d });
    groups.rsi?.[0]?.applyOptions({ color: colors.rsi });
    const macd = groups.macd || [];
    macd[1]?.applyOptions({ color: colors.macd.macd });
    macd[2]?.applyOptions({ color: colors.macd.signal });
    macd[0]?.setData(rows.map((row) => {
      const value = indicatorByDate.get(iso(row.date))?.histogram;
      return value === null || value === undefined ? null : {
        time: iso(row.date), value,
        color: value >= 0 ? colors.macd.up : colors.macd.down,
      };
    }).filter(Boolean));
    const [volume, volumeMa] = state.volumeSeries || [];
    volume?.setData(rows.map((row) => ({
      time: iso(row.date), value: row.volume,
      color: row.close >= row.open
        ? withAlpha(colors.volume.up, "6b")
        : withAlpha(colors.volume.down, "6b"),
    })));
    volumeMa?.applyOptions({ color: colors.volume.ma });
    if (state.pivotPrimitive) {
      state.pivotPrimitive.setMarkers(
        state.pivots ? buildPivotMarkers(rows, state.pivotRows || [], colors) : [],
      );
    }
    renderLegend();
    $("#param-status").textContent = "已套用";
  }

  async function loadTechnical() {
    // 一次抓齊所有指標；toggle 只切換 series 可見性，不重建整張圖。
    const names = new Set(["sma", "bollinger", "ema_clouds", "kd", "rsi", "macd", "volume_ma"]);
    let params;
    try {
      params = readParams();
      state.params = params;
    } catch (error) {
      $("#stock-chart-note").textContent = `參數錯誤：${error.message}`;
      return;
    }
    $("#stock-chart-note").textContent = "載入中…";
    try {
      const pivotsPromise = api(
        `/api/stocks/${code}/pivots?left=${params.pivotLeft}&right=${params.pivotRight}&limit=160`,
      );
      const [price, indicators, pivots] = await Promise.all([
        api(`/api/stocks/${code}/ohlcv?freq=${state.freq}&limit=2000`),
        api(`/api/stocks/${code}/indicators?names=${encodeURIComponent([...names].join(","))}&limit=2000&${paramQuery(params)}`),
        pivotsPromise,
      ]);
      drawTechnicals(price.rows, indicators.rows, pivots.rows || []);
      $("#param-status").textContent = "已套用";
    } catch (error) {
      $("#stock-chart-note").textContent = `載入失敗：${error.message}`;
    }
  }

  async function loadFundamentals() {
    const payload = await api(`/api/stocks/${code}/fundamentals?version=${encodeURIComponent(version)}`);
    state.fundamentals = payload;
    return payload;
  }

  async function loadEvents() {
    const payload = await api(`/api/stocks/${code}/events?version=${encodeURIComponent(version)}`);
    state.events = payload.items || [];
    renderEvents();
  }

  function applyLocate(date) {
    if (!state.charts.price) return;
    const target = new Date(`${date}T00:00:00`);
    const from = new Date(target);
    from.setDate(from.getDate() - 45);
    const to = new Date(target);
    to.setDate(to.getDate() + 45);
    state.charts.price.timeScale().setVisibleRange({
      from: from.toISOString().slice(0, 10),
      to: to.toISOString().slice(0, 10),
    });
  }

  function locateEvent(date) {
    switchTab("technical");
    if (!state.charts.price) {
      state.pendingLocate = date;
      return;
    }
    applyLocate(date);
  }

  function readWatchlist() {
    try {
      const stored = JSON.parse(localStorage.getItem(WATCHLIST_KEY) || "[]");
      const codes = Array.isArray(stored) ? stored.filter((value) => typeof value === "string") : [];
      return codes.length ? codes.slice(0, 10) : [...DEFAULT_WATCHLIST];
    } catch (_) {
      return [...DEFAULT_WATCHLIST];
    }
  }

  function saveWatchlist(codes) {
    try {
      localStorage.setItem(WATCHLIST_KEY, JSON.stringify(codes.slice(0, 10)));
    } catch (_) {
      /* localStorage 不可用時仍可操作本次頁面 */
    }
  }

  function renderWatchlist(codes, quotes) {
    const root = $("#watchlist");
    if (!root) return;
    const count = $("#watchlist-count");
    if (count) count.textContent = String(codes.length);
    if (!codes.length) {
      root.innerHTML = '<div class="empty">尚未加入自選股</div>';
      return;
    }
    const byCode = new Map((quotes || []).map((item) => [item.stock_id, item]));
    root.innerHTML = codes.map((itemCode) => {
      const quote = byCode.get(itemCode) || {};
      const positive = Number(quote.change_pct) >= 0;
      return `<div class="watch-row">
        <a href="/stocks/${encodeURIComponent(itemCode)}" class="watch-symbol">
          <strong>${esc(itemCode)}</strong><span>${esc(quote.name || "")}</span>
        </a>
        <div class="watch-quote">
          <strong>${num(quote.last, 2)}</strong>
          <span class="${positive ? "pos" : "neg"}">${pct(quote.change_pct, 2, true)}</span>
        </div>
        <button type="button" class="watch-remove" data-watch-remove="${esc(itemCode)}" aria-label="移除 ${esc(itemCode)}">×</button>
      </div>`;
    }).join("");
  }

  async function loadWatchlist() {
    const codes = readWatchlist();
    renderWatchlist(codes, []);
    try {
      const payload = await api(`/api/stocks/quotes?codes=${encodeURIComponent(codes.join(","))}`);
      renderWatchlist(codes, payload.items || []);
    } catch (error) {
      const root = $("#watchlist");
      if (root) root.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    }
  }

  async function loadSidebarMarket() {
    const root = $("#sidebar-market");
    if (!root) return;
    try {
      const payload = await api("/api/market");
      root.innerHTML = (payload.items || []).map((item) => {
        const positive = Number(item.change_pct) >= 0;
        return `<div class="watch-row market-row">
          <div class="watch-symbol"><strong>${esc(item.label)}</strong><span>${esc(item.date)}</span></div>
          <div class="watch-quote"><strong>${num(item.last, 2)}</strong>
          <span class="${positive ? "pos" : "neg"}">${pct(item.change_pct, 2, true)}</span></div>
        </div>`;
      }).join("") || '<div class="empty">尚無市場資料</div>';
    } catch (error) {
      root.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    }
  }

  async function loadSidebarAccount() {
    try {
      const payload = await api("/api/auth/me");
      const email = $("#sidebar-account");
      if (email) email.textContent = payload.email || "管理者";
    } catch (_) {
      const email = $("#sidebar-account");
      if (email) email.textContent = "管理者";
    }
  }

  function addWatchlist(code) {
    const codes = readWatchlist();
    if (!codes.includes(code) && codes.length < 10) {
      codes.push(code);
      saveWatchlist(codes);
    }
    const form = $("#sidebar-add-form");
    if (form) form.hidden = true;
    const search = $("#sidebar-search");
    if (search) search.value = "";
    const results = $("#sidebar-search-results");
    if (results) results.innerHTML = "";
    loadWatchlist();
  }

  async function searchSidebar(query) {
    const results = $("#sidebar-search-results");
    if (!results) return;
    if (!query.trim()) {
      results.innerHTML = "";
      return;
    }
    try {
      const payload = await api(`/api/stocks/search?q=${encodeURIComponent(query)}&limit=8`);
      results.innerHTML = (payload.items || []).map((item) => `
        <button type="button" data-watch-add="${esc(item.stock_id)}">
          <strong>${esc(item.stock_id)} ${esc(item.name || "")}</strong>
          <span>${esc(item.industry || "")}</span>
        </button>`).join("") || '<div class="empty">沒有符合的股票</div>';
    } catch (error) {
      results.innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    }
  }

  function initSidebar() {
    if (document.body.classList.contains("embed")) return;
    const toggle = $("#stock-sidebar-toggle");
    const sidebar = $("#stock-sidebar");
    if (!toggle || !sidebar) return;
    toggle.addEventListener("click", () => {
      const open = !document.body.classList.contains("stock-sidebar-open");
      document.body.classList.toggle("stock-sidebar-open", open);
      toggle.setAttribute("aria-expanded", String(open));
      sidebar.setAttribute("aria-hidden", String(!open));
      scheduleChartResize();
    });
    const add = $("#sidebar-add");
    const form = $("#sidebar-add-form");
    if (add && form) {
      add.addEventListener("click", () => {
        form.hidden = !form.hidden;
        if (!form.hidden) $("#sidebar-search")?.focus();
      });
    }
    $("#sidebar-add-form")?.addEventListener("submit", (event) => event.preventDefault());
    $("#sidebar-search")?.addEventListener("input", (event) => searchSidebar(event.target.value));
    $("#watchlist")?.addEventListener("click", (event) => {
      const addButton = event.target.closest("[data-watch-add]");
      if (addButton) {
        addWatchlist(addButton.dataset.watchAdd);
        return;
      }
      const remove = event.target.closest("[data-watch-remove]");
      if (remove) {
        const codes = readWatchlist().filter((item) => item !== remove.dataset.watchRemove);
        saveWatchlist(codes);
        loadWatchlist();
      }
    });
    $("#sidebar-search-results")?.addEventListener("click", (event) => {
      const button = event.target.closest("[data-watch-add]");
      if (button) addWatchlist(button.dataset.watchAdd);
    });
    loadSidebarAccount();
    loadWatchlist();
    loadSidebarMarket();
  }

  function renderContext(payload) {
    if (!payload) return;
    const relative = payload.relative_to_taiex || [];
    const relativeMax = Math.max(...relative.map((item) => Math.abs(Number(item.excess) || 0)), 0.01);
    const relativeRoot = $("#context-relative");
    if (relativeRoot) {
      relativeRoot.innerHTML = relative.map((item) => {
        const excess = Number(item.excess);
        const width = Math.min(100, (Math.abs(excess) / relativeMax) * 100);
        const side = excess >= 0 ? "pos" : "neg";
        return `<div class="bar-row">
          <div class="bar-label">${esc(item.period)}</div>
          <div class="bar-track"><span class="bar-fill ${side}" style="left:0;width:${width.toFixed(2)}%"></span></div>
          <div class="bar-value ${side}">${pct(item.excess, 1, true)}</div>
          <div class="bar-note">個股 ${pct(item.stock_return, 1, true)} · 大盤 ${pct(item.benchmark_return, 1, true)}</div>
        </div>`;
      }).join("") || '<div class="empty">資料不足</div>';
    }

    const maItems = payload.above_moving_averages || [];
    const maMax = Math.max(...maItems.map((item) => Math.abs(Number(item.distance) || 0)), 0.01);
    const maRoot = $("#context-ma");
    if (maRoot) {
      maRoot.innerHTML = maItems.map((item) => {
        const distance = Number(item.distance);
        const width = Math.min(100, (Math.abs(distance) / maMax) * 100);
        const side = item.above ? "pos" : "neg";
        return `<div class="bar-row">
          <div class="bar-label">${esc(item.label)}</div>
          <div class="bar-track"><span class="bar-fill ${side}" style="left:0;width:${width.toFixed(2)}%"></span></div>
          <div class="bar-value ${side}">${item.above ? "在線上" : "線下"} ${pct(item.distance, 1, true)}</div>
        </div>`;
      }).join("") || '<div class="empty">資料不足</div>';
    }

    const rangeRoot = $("#context-range");
    if (rangeRoot && payload.range_52w) {
      const range = payload.range_52w;
      const position = Number.isFinite(Number(range.position)) ? Math.max(0, Math.min(1, Number(range.position))) : 0.5;
      rangeRoot.innerHTML = `
        <div class="range-head">
          <span>低 ${num(range.low, 2)} <small>${esc(range.low_date)}</small></span>
          <strong>現在 ${num(payload.close, 2)}</strong>
          <span>高 ${num(range.high, 2)} <small>${esc(range.high_date)}</small></span>
        </div>
        <div class="range-track"><span style="left:${(position * 100).toFixed(2)}%"></span></div>
        <div class="range-foot">
          <span>52 週區間位置 ${pct(position, 0)}</span>
          ${range.new_high ? '<span class="pill ok">接近／創新高</span>' : ""}
          ${range.new_low ? '<span class="pill loser">接近／創新低</span>' : ""}
        </div>`;
    }
  }

  async function loadContext() {
    try {
      const payload = await api(`/api/stocks/${code}/context?version=${encodeURIComponent(version)}`);
      renderContext(payload);
    } catch (error) {
      $("#context-relative").innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    }
  }

  async function loadStrategyOptions() {
    try {
      const payload = await api("/api/strategies");
      const select = $("#stock-strategy");
      if (!select) return;
      select.innerHTML = '<option value="">不顯示策略訊號</option>' + (payload.items || [])
        .filter((item) => item.enabled)
        .map((item) => `<option value="${esc(item.key)}">${esc(item.label)}</option>`)
        .join("");
      const requested = new URLSearchParams(location.search).get("strategy");
      if (requested) {
        const option = Array.from(select.options).find((item) => item.value === requested);
        if (option) {
          select.value = requested;
          state.strategyKey = requested;
        }
      }
    } catch (_) {
      /* 策略庫未載入時不影響個股頁 */
    }
  }

  async function loadStrategySignals() {
    const summary = $("#stock-signal-summary");
    if (!state.candleSeries) return;
    if (!state.strategyKey) {
      if (state.markerPrimitive) state.markerPrimitive.setMarkers([]);
      if (summary) summary.textContent = "未選擇策略";
      return;
    }
    try {
      const payload = await api(`/api/stocks/${code}/signals?strategy=${encodeURIComponent(state.strategyKey)}`);
      const markers = [
        ...(payload.entries || []).map((date) => ({
          time: date, position: "belowBar", color: "#5eead4", shape: "arrowUp", text: "E",
        })),
        ...(payload.exits || []).map((date) => ({
          time: date, position: "aboveBar", color: "#fb7185", shape: "arrowDown", text: "X",
        })),
      ].sort((left, right) => String(left.time).localeCompare(String(right.time)));
      if (!state.markerPrimitive) {
        state.markerPrimitive = LightweightCharts.createSeriesMarkers(state.candleSeries, markers);
      } else {
        state.markerPrimitive.setMarkers(markers);
      }
      const stats = payload.stats || {};
      if (summary) {
        summary.textContent = `訊號 ${stats.n_entries ?? 0} 次 · 平均持有 ${num(stats.avg_holding_days, 0)} 日 · ${stats.latest_position ? "目前持有" : "目前空手"}`;
      }
    } catch (error) {
      if (summary) summary.textContent = `策略訊號載入失敗：${error.message}`;
    }
  }

  function bind() {
    bindQuickSearch();
    document.querySelectorAll("[data-stock-tab]").forEach((button) => {
      button.addEventListener("click", () => switchTab(button.dataset.stockTab));
    });
    document.querySelectorAll("[data-stock-freq]").forEach((button) => {
      button.addEventListener("click", () => {
        state.freq = button.dataset.stockFreq;
        document.querySelectorAll("[data-stock-freq]").forEach((item) => item.classList.toggle("active", item === button));
        state.technicalLoaded = true;
        loadTechnical();
      });
    });
    document.querySelectorAll("[data-stock-overlay]").forEach((button) => {
      button.addEventListener("click", () => {
        const key = button.dataset.stockOverlay;
        if (state.overlays.has(key)) state.overlays.delete(key);
        else state.overlays.add(key);
        button.classList.toggle("active", state.overlays.has(key));
        applyIndicatorState();
      });
    });
    document.querySelectorAll("[data-stock-osc]").forEach((button) => {
      button.addEventListener("click", () => {
        state.osc = button.dataset.stockOsc;
        document.querySelectorAll("[data-stock-osc]").forEach((item) => item.classList.toggle("active", item === button));
        applyIndicatorState();
      });
    });
    document.querySelectorAll("[data-stock-ema-lines]").forEach((button) => {
      button.addEventListener("click", () => {
        state.emaLines = !state.emaLines;
        button.classList.toggle("active", state.emaLines);
        applyIndicatorState();
      });
    });
    document.querySelectorAll("[data-stock-pivot]").forEach((button) => {
      button.addEventListener("click", () => {
        state.pivots = !state.pivots;
        button.classList.toggle("active", state.pivots);
        applyIndicatorState();
      });
    });
    document.querySelectorAll("[data-stock-volume]").forEach((button) => {
      button.addEventListener("click", () => {
        state.volumeVisible = !state.volumeVisible;
        button.classList.toggle("active", state.volumeVisible);
        state.volumeSeries.forEach((series) => series.applyOptions({ visible: state.volumeVisible }));
        renderLegend();
      });
    });
    document.querySelectorAll("[data-event-type]").forEach((button) => {
      button.addEventListener("click", () => {
        state.eventType = button.dataset.eventType;
        document.querySelectorAll("[data-event-type]").forEach((item) => item.classList.toggle("active", item === button));
        renderEvents();
      });
    });
    const settingsPanel = $("#indicator-settings .indicator-modal-panel");
    const settingsHead = settingsPanel?.querySelector(".indicator-modal-head");
    if (settingsPanel && settingsHead) {
      let drag = null;
      settingsHead.addEventListener("pointerdown", (event) => {
        if (event.target.closest("button")) return;
        const rect = settingsPanel.getBoundingClientRect();
        settingsPanel.style.transform = "none";
        settingsPanel.style.left = `${rect.left}px`;
        settingsPanel.style.top = `${rect.top}px`;
        drag = {
          id: event.pointerId,
          x: event.clientX - rect.left,
          y: event.clientY - rect.top,
        };
        settingsHead.setPointerCapture(event.pointerId);
        event.preventDefault();
      });
      settingsHead.addEventListener("pointermove", (event) => {
        if (!drag || event.pointerId !== drag.id) return;
        const rect = settingsPanel.getBoundingClientRect();
        const left = Math.max(8, Math.min(event.clientX - drag.x, window.innerWidth - rect.width - 8));
        const top = Math.max(8, Math.min(event.clientY - drag.y, window.innerHeight - rect.height - 8));
        settingsPanel.style.left = `${left}px`;
        settingsPanel.style.top = `${top}px`;
      });
      const endDrag = (event) => {
        if (drag && event.pointerId === drag.id) {
          drag = null;
          try { settingsHead.releasePointerCapture(event.pointerId); } catch (_) { /* ignore */ }
        }
      };
      settingsHead.addEventListener("pointerup", endDrag);
      settingsHead.addEventListener("pointercancel", endDrag);
    }
    const chartElement = $("#stock-chart");
    const chartMenu = $("#chart-context-menu");
    const actionToast = $("#chart-action-toast");
    let toastTimer = null;
    const showChartToast = (message) => {
      if (!actionToast) return;
      actionToast.textContent = message;
      actionToast.classList.add("show");
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => actionToast.classList.remove("show"), 2200);
    };
    const chartBlob = () => new Promise((resolve) => {
      const chart = state.charts.price;
      if (!chart) { resolve(null); return; }
      chart.takeScreenshot().toBlob((blob) => resolve(blob), "image/png");
    });
    const saveChartImage = async () => {
      const blob = await chartBlob();
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${code}-${new Date().toISOString().slice(0, 10)}.png`;
      link.click();
      URL.revokeObjectURL(url);
      showChartToast("圖表 PNG 已下載");
    };
    const copyChartImage = async () => {
      const blob = await chartBlob();
      if (!blob) return;
      if (!navigator.clipboard?.write || typeof ClipboardItem === "undefined") {
        await saveChartImage();
        showChartToast("瀏覽器不支援複製圖片，已改為下載");
        return;
      }
      try {
        await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
        showChartToast("圖表已複製");
      } catch (_) {
        await saveChartImage();
        showChartToast("複製失敗，已改為下載");
      }
    };
    if (chartElement && chartMenu) {
      const hideChartMenu = () => { chartMenu.hidden = true; };
      chartElement.addEventListener("contextmenu", (event) => {
        event.preventDefault();
        chartMenu.hidden = false;
        const width = chartMenu.offsetWidth || 150;
        const height = chartMenu.offsetHeight || 40;
        chartMenu.style.left = `${Math.max(8, Math.min(event.clientX + 2, window.innerWidth - width - 8))}px`;
        chartMenu.style.top = `${Math.max(8, Math.min(event.clientY + 2, window.innerHeight - height - 8))}px`;
      });
      chartMenu.addEventListener("click", (event) => {
        const action = event.target.closest("[data-chart-action]");
        if (!action) return;
        hideChartMenu();
        if (action.dataset.chartAction === "settings") openIndicatorSettings();
        else if (action.dataset.chartAction === "save") saveChartImage();
        else if (action.dataset.chartAction === "copy") copyChartImage();
      });
      document.addEventListener("click", (event) => {
        if (!event.target.closest("#chart-context-menu")) hideChartMenu();
      });
      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") hideChartMenu();
      });
      window.addEventListener("scroll", hideChartMenu, true);
      window.addEventListener("resize", hideChartMenu);
    }
    const applyButton = $("#param-apply");
    if (applyButton) applyButton.addEventListener("click", () => applyParams());
    const settingsBody = $(".indicator-modal-body");
    if (settingsBody) {
      const onSettingChange = (event) => {
        if (event.target.type === "color") {
          clearTimeout(state.settingsTimer);
          state.settingsTimer = setTimeout(applyColorsOnly, 80);
          return;
        }
        scheduleLiveApply();
      };
      settingsBody.addEventListener("input", onSettingChange);
      settingsBody.addEventListener("change", onSettingChange);
    }
    const resetButton = $("#param-reset");
    if (resetButton) resetButton.addEventListener("click", resetParams);
    const settingsOpen = $("#indicator-settings-open");
    if (settingsOpen) settingsOpen.addEventListener("click", () => openIndicatorSettings());
    document.querySelectorAll("[data-indicator-tab]").forEach((button) => {
      button.addEventListener("click", () => setIndicatorTab(button.dataset.indicatorTab));
    });
    const settingsClose = $("#indicator-settings-close");
    if (settingsClose) settingsClose.addEventListener("click", closeIndicatorSettings);
    const settingsCancel = $("#param-cancel");
    if (settingsCancel) settingsCancel.addEventListener("click", closeIndicatorSettings);
    const settingsModal = $("#indicator-settings");
    if (settingsModal) {
      settingsModal.addEventListener("click", (event) => {
        if (event.target.closest("[data-close-settings]")) closeIndicatorSettings();
      });
    }
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeIndicatorSettings();
    });
    document.addEventListener("dblclick", (event) => {
      const item = event.target.closest("[data-legend-tab]");
      if (item && item.dataset.legendTab) {
        event.preventDefault();
        event.stopPropagation();
        openIndicatorSettings(item.dataset.legendTab);
      }
    });
    const strategySelect = $("#stock-strategy");
    if (strategySelect) {
      strategySelect.addEventListener("change", () => {
        state.strategyKey = strategySelect.value;
        if (state.technicalLoaded) loadStrategySignals();
      });
    }
    document.addEventListener("click", (event) => {
      const button = event.target.closest("[data-event-date]");
      if (button) locateEvent(button.dataset.eventDate);
    });
    window.addEventListener("resize", () => resizeCharts());
  }

  async function boot() {
    state.colors = loadColors();
    bind();
    initSidebar();
    await loadStrategyOptions();
    loadContext();
    state.technicalLoaded = true;
    loadTechnical();
    try {
      const profile = await api(`/api/stocks/${code}/profile?version=${encodeURIComponent(version)}`);
      state.profile = profile;
      renderMeta(profile);
      renderResearch(profile);
    } catch (error) {
      $("#stock-meta").textContent = `載入失敗：${error.message}`;
    }
    try {
      const fundamentals = await loadFundamentals();
      renderBasic(state.profile, fundamentals);
    } catch (error) {
      $("#stock-basic-cards").innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    }
    try {
      await loadEvents();
    } catch (error) {
      $("#stock-events").innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    }
  }

  boot();
})();
