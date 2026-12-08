(() => {
  "use strict";

  const code = document.body.dataset.stock;
  const version = document.body.dataset.version;
  const state = { freq: "D", chart: null, volume: null, rows: [] };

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

  function table(rows, columns) {
    if (!rows.length) return '<div class="empty">尚無資料</div>';
    return `<table class="stock-table-el"><thead><tr>${columns.map((column) => `<th>${esc(column.label)}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${columns.map((column) => `<td class="${column.num ? "num" : ""}">${column.render(row)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }

  function renderMeta(profile) {
    const status = profile.group === "delisted" ? "下市" : "現行";
    $("#stock-meta").innerHTML = [
      profile.industry,
      status,
      `上市 ${profile.listing_date || "—"}`,
      profile.delisting_date ? `下市 ${profile.delisting_date}` : "",
      `資料至 ${profile.coverage.price_end || "—"}`,
    ].filter(Boolean).map(esc).join(" · ");
  }

  function renderResearch(profile) {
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

  function renderEvents(items) {
    const recent = [...items].sort((a, b) => String(b.date).localeCompare(String(a.date))).slice(0, 80);
    $("#stock-events").innerHTML = `<h2>近期事件</h2>${table(recent, [
      { label: "日期", render: (row) => esc(row.date) },
      { label: "類型", render: (row) => esc(row.label) },
      { label: "SURP", num: true, render: (row) => num(row.surp, 2, true) },
      { label: "Q5", render: (row) => row.q5 ? "是" : "—" },
    ])}`;
  }

  function destroyCharts() {
    if (state.chart) { state.chart.remove(); state.chart = null; }
    if (state.volume) { state.volume.remove(); state.volume = null; }
  }

  function draw(rows, indicators) {
    destroyCharts();
    const priceEl = $("#stock-chart");
    const volumeEl = $("#stock-volume");
    const chart = LightweightCharts.createChart(priceEl, {
      layout: { background: { color: "#0b1119" }, textColor: "#e6edf3", attributionLogo: true },
      grid: { vertLines: { color: "#1f2a37" }, horzLines: { color: "#1f2a37" } },
      rightPriceScale: { borderColor: "#1f2a37" },
      timeScale: { borderColor: "#1f2a37", timeVisible: false },
      height: 420,
      autoSize: true,
    });
    const candle = chart.addSeries(LightweightCharts.CandlestickSeries, {
      upColor: "#5eead4", downColor: "#fb7185", borderVisible: false,
      wickUpColor: "#5eead4", wickDownColor: "#fb7185",
    });
    candle.setData(rows.map((row) => ({
      time: iso(row.date), open: row.open, high: row.high, low: row.low, close: row.close,
    })));
    const indicatorByDate = new Map(indicators.map((row) => [iso(row.date), row]));
    for (const [key, color] of [["sma_20", "#fbbf24"], ["sma_60", "#60a5fa"]]) {
      const line = chart.addSeries(LightweightCharts.LineSeries, {
        color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false,
      });
      line.setData(rows.map((row) => {
        const value = indicatorByDate.get(iso(row.date))?.[key];
        return value === null || value === undefined ? null : { time: iso(row.date), value };
      }).filter(Boolean));
    }
    state.chart = chart;

    const volumeChart = LightweightCharts.createChart(volumeEl, {
      layout: { background: { color: "#0b1119" }, textColor: "#8b98a9", attributionLogo: true },
      grid: { vertLines: { color: "#1f2a37" }, horzLines: { color: "#1f2a37" } },
      rightPriceScale: { borderColor: "#1f2a37" },
      timeScale: { borderColor: "#1f2a37", timeVisible: false },
      height: 130,
      autoSize: true,
    });
    const volume = volumeChart.addSeries(LightweightCharts.HistogramSeries, {
      priceFormat: { type: "volume" }, priceLineVisible: false, lastValueVisible: false,
    });
    volume.setData(rows.map((row) => ({
      time: iso(row.date), value: row.volume,
      color: row.close >= row.open ? "#134e4a" : "#7f1d1d",
    })));
    state.volume = volumeChart;
  }

  async function loadChart() {
    const note = $("#stock-chart-note");
    note.textContent = "載入中…";
    try {
      const [price, indicators] = await Promise.all([
        api(`/api/stocks/${code}/ohlcv?freq=${state.freq}&limit=2000`),
        api(`/api/stocks/${code}/indicators?names=sma&limit=2000`),
      ]);
      state.rows = price.rows;
      draw(price.rows, indicators.rows);
      note.textContent = `${price.rows.length} 筆 · 還原價 · 週期 ${state.freq}`;
    } catch (error) {
      note.textContent = `載入失敗：${error.message}`;
    }
  }

  async function loadFundamentals() {
    try {
      const payload = await api(`/api/stocks/${code}/fundamentals?version=${encodeURIComponent(version)}`);
      const revenue = payload.revenue.slice(-24).reverse();
      const valuation = payload.valuation.slice(-24).reverse();
      $("#stock-revenue").innerHTML = table(revenue, [
        { label: "月份", render: (row) => esc(row.revenue_month) },
        { label: "營收（千元）", num: true, render: (row) => row.revenue === null ? "—" : esc(Math.round(row.revenue / 1000).toLocaleString()) },
        { label: "YoY", num: true, render: (row) => pct(row.yoy, 1, true) },
        { label: "SURP", num: true, render: (row) => num(row.surp, 2, true) },
      ]);
      $("#stock-valuation").innerHTML = table(valuation, [
        { label: "日期", render: (row) => esc(row.date) },
        { label: "PBR", num: true, render: (row) => num(row.pbr, 2) },
        { label: "PER", num: true, render: (row) => num(row.per, 2) },
        { label: "殖利率", num: true, render: (row) => pct(row.dividend_yield, 2) },
      ]);
    } catch (error) {
      $("#stock-revenue").innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    }
  }

  async function loadEvents() {
    try {
      const payload = await api(`/api/stocks/${code}/events?version=${encodeURIComponent(version)}`);
      renderEvents(payload.items || []);
    } catch (error) {
      $("#stock-events").innerHTML = `<div class="empty">${esc(error.message)}</div>`;
    }
  }

  function bind() {
    document.querySelectorAll("[data-stock-tab]").forEach((button) => {
      button.addEventListener("click", () => {
        document.querySelectorAll("[data-stock-tab]").forEach((item) => item.classList.toggle("active", item === button));
        document.querySelectorAll(".stock-panel").forEach((panel) => panel.classList.remove("active"));
        $(`#stock-${button.dataset.stockTab}`).classList.add("active");
      });
    });
    document.querySelectorAll("[data-stock-freq]").forEach((button) => {
      button.addEventListener("click", () => {
        state.freq = button.dataset.stockFreq;
        document.querySelectorAll("[data-stock-freq]").forEach((item) => item.classList.toggle("active", item === button));
        loadChart();
      });
    });
    window.addEventListener("resize", () => { /* autoSize handles resize */ });
  }

  async function boot() {
    bind();
    try {
      const profile = await api(`/api/stocks/${code}/profile?version=${encodeURIComponent(version)}`);
      renderMeta(profile);
      renderResearch(profile);
    } catch (error) {
      $("#stock-meta").textContent = `載入失敗：${error.message}`;
    }
    await Promise.all([loadChart(), loadFundamentals(), loadEvents()]);
  }

  boot();
})();
