"""研究圖表（深色底，供網站與報告使用）。"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import FuncFormatter

BG = "#0b0f14"
PANEL = "#111821"
TEXT = "#e8edf5"
MUTED = "#8b98a9"
GRID = "#ffffff"
TEAL = "#5eead4"
AMBER = "#fbbf24"
RED = "#fb7185"
BLUE = "#60a5fa"
PURPLE = "#c084fc"

COLORS = {
    "long_short_net": TEAL,
    "long_short_gross": "#2dd4bf",
    "q5_net": AMBER,
    "q5_gross": "#f59e0b",
    "universe_net": MUTED,
    "benchmark": BLUE,
    "q1": "#f87171",
    "q2": "#fbbf24",
    "q3": "#a3a3a3",
    "q4": "#38bdf8",
    "q5": TEAL,
}

CMAP = LinearSegmentedColormap.from_list(
    "surp_diverging", ["#7f1d1d", "#3f1d1d", PANEL, "#134e4a", "#0f766e", TEAL]
)


def configure() -> None:
    plt.rcParams.update(
        {
            "font.sans-serif": ["PingFang TC", "Heiti TC", "Arial Unicode MS", "DejaVu Sans"],
            "font.family": "sans-serif",
            "axes.unicode_minus": False,
            "figure.facecolor": BG,
            "axes.facecolor": BG,
            "savefig.facecolor": BG,
            "text.color": TEXT,
            "axes.labelcolor": MUTED,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "axes.edgecolor": "#ffffff",
            "axes.linewidth": 0.0,
            "grid.color": GRID,
            "grid.alpha": 0.06,
            "grid.linewidth": 0.8,
            "figure.dpi": 160,
            "font.size": 10,
        }
    )


def save(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160, bbox_inches="tight", facecolor=BG)
    plt.close(fig)
    return path


def _finish(ax: plt.Axes) -> None:
    ax.grid(True, axis="y")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0, labelsize=9)


def _pct(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%"


def plot_performance(monthly: pd.DataFrame, path: Path) -> Path:
    configure()
    frame = monthly.dropna(subset=["long_short_net"]).copy()
    frame["date"] = pd.to_datetime(frame["revenue_month"])
    fig, (ax, ax_dd) = plt.subplots(
        2,
        1,
        figsize=(12.5, 7.6),
        sharex=True,
        gridspec_kw={"height_ratios": [3.2, 1.1], "hspace": 0.08},
    )
    series = {
        "long_short_net_50": ("多空淨（50/50）", TEAL, 2.6),
        "q5_net": ("多頭 Q5 淨報酬", AMBER, 1.8),
        "long_short_gross_50": ("多空毛（50/50）", "#2dd4bf", 1.2),
        "benchmark": ("TAIEX 報酬指數", BLUE, 1.1),
        "universe_net": ("樣本等權基準", MUTED, 1.2),
    }
    for column, (label, color, width) in series.items():
        if column not in frame:
            continue
        cumulative = (1.0 + frame[column].fillna(0.0)).cumprod()
        ax.plot(
            frame["date"],
            cumulative,
            label=label,
            color=color,
            linewidth=width,
            solid_capstyle="round",
            alpha=0.95 if column == "long_short_net" else 0.85,
        )
        ax.annotate(
            f"{cumulative.iloc[-1]:.2f}x",
            xy=(frame["date"].iloc[-1], cumulative.iloc[-1]),
            xytext=(6, 0),
            textcoords="offset points",
            color=color,
            fontsize=9,
            va="center",
        )
    ax.axhline(1.0, color="#ffffff", linewidth=0.8, alpha=0.18)
    ax.set_title("累積報酬：SURP 多空與多頭組合", loc="left", fontsize=15, pad=16, color=TEXT)
    ax.text(
        0,
        1.02,
        "Pilot 宇宙｜2013–2024｜扣交易成本",
        transform=ax.transAxes,
        color=MUTED,
        fontsize=9,
    )
    ax.legend(loc="upper left", frameon=False, ncol=2, fontsize=9)
    _finish(ax)

    drawdown = (1.0 + frame["long_short_net_50"].fillna(0.0)).cumprod()
    drawdown = drawdown / drawdown.cummax() - 1.0
    ax_dd.fill_between(
        frame["date"], drawdown.to_numpy(), 0, color=RED, alpha=0.28, linewidth=0
    )
    ax_dd.plot(frame["date"], drawdown, color=RED, linewidth=1.2)
    ax_dd.set_ylabel("回撤", fontsize=9)
    ax_dd.yaxis.set_major_formatter(FuncFormatter(lambda x, _: _pct(x, 0)))
    ax_dd.xaxis.set_major_locator(mdates.YearLocator(1))
    ax_dd.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    _finish(ax_dd)
    return save(fig, path)


def plot_quintiles(monthly: pd.DataFrame, path: Path) -> Path:
    configure()
    columns = [f"q{i}_net" for i in range(1, 6)]
    available = [column for column in columns if column in monthly]
    means = monthly[available].mean() * 100
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    colors = ["#f87171", "#fbbf24", "#a3a3a3", "#38bdf8", TEAL]
    bars = ax.bar(
        [column.replace("_net", "").upper() for column in available],
        means.to_numpy(),
        color=colors[: len(available)],
        width=0.58,
    )
    for bar, value in zip(bars, means.to_numpy(), strict=True):
        ax.annotate(
            f"{value:+.2f}%",
            xy=(bar.get_x() + bar.get_width() / 2, value),
            xytext=(0, 6 if value >= 0 else -12),
            textcoords="offset points",
            ha="center",
            color=TEXT,
            fontsize=9,
        )
    ax.axhline(0, color="#ffffff", linewidth=0.8, alpha=0.3)
    ax.set_title("SURP 五分组月均報酬（淨）", loc="left", fontsize=15, pad=14)
    ax.text(
        0,
        1.02,
        f"{len(monthly)} 個月；等權重；單檔 ≤ 5% ADV",
        transform=ax.transAxes,
        color=MUTED,
        fontsize=9,
    )
    ax.set_ylabel("月均報酬")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.1f}%"))
    _finish(ax)
    return save(fig, path)


def plot_ic(ic_series: pd.Series, path: Path) -> Path:
    configure()
    series = ic_series.dropna().copy()
    index = pd.to_datetime(series.index)
    rolling = series.rolling(12, min_periods=6).mean()
    fig, ax = plt.subplots(figsize=(12.5, 4.6))
    colors = [TEAL if value >= 0 else RED for value in series]
    ax.bar(index, series.to_numpy(), width=20, color=colors, alpha=0.55, linewidth=0)
    ax.plot(index, rolling.to_numpy(), color=AMBER, linewidth=2.0, label="12 個月滾動平均")
    ax.axhline(0, color="#ffffff", linewidth=0.8, alpha=0.25)
    ax.set_title("SURP 月頻 IC 與滾動平均", loc="left", fontsize=15, pad=14)
    ax.text(
        0,
        1.02,
        f"IC 均值 {series.mean():+.3f}｜ICIR {series.mean() / series.std(ddof=1):+.2f}",
        transform=ax.transAxes,
        color=MUTED,
        fontsize=9,
    )
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    ax.xaxis.set_major_locator(mdates.YearLocator(1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    _finish(ax)
    return save(fig, path)


def plot_double_sort(foreign: pd.DataFrame, trust: pd.DataFrame, path: Path) -> Path:
    configure()
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.8))
    for ax, matrix, title in (
        (axes[0], foreign, "外資：公告前 20 日買超"),
        (axes[1], trust, "投信：公告前 20 日買超"),
    ):
        if matrix is None or matrix.empty:
            ax.text(0.5, 0.5, "樣本不足", ha="center", va="center", color=MUTED)
            ax.set_title(title, loc="left", fontsize=13)
            continue
        values = matrix.to_numpy(dtype=float) * 100
        limit = np.nanmax(np.abs(values)) if np.isfinite(values).any() else 1.0
        image = ax.imshow(
            values,
            cmap=CMAP,
            vmin=-limit,
            vmax=limit,
            aspect="auto",
        )
        ax.set_xticks(range(matrix.shape[1]), [f"{label}\n籌碼" for label in ["低", "中", "高"][: matrix.shape[1]]])
        ax.set_yticks(range(matrix.shape[0]), ["低", "中", "高"][: matrix.shape[0]])
        ax.set_ylabel("SURP 分組")
        ax.set_title(title, loc="left", fontsize=13, pad=12)
        for row in range(values.shape[0]):
            for column in range(values.shape[1]):
                value = values[row, column]
                if np.isfinite(value):
                    ax.text(
                        column,
                        row,
                        f"{value:+.2f}%",
                        ha="center",
                        va="center",
                        color=TEXT if abs(value) < limit * 0.75 else "#06131a",
                        fontsize=10,
                        fontweight="600",
                    )
        ax.tick_params(length=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
        fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04).ax.tick_params(labelsize=8)
    fig.suptitle("SURP × 法人籌碼 3×3 雙重排序：月均毛報酬", x=0.01, ha="left", fontsize=15)
    fig.subplots_adjust(top=0.82, wspace=0.28)
    return save(fig, path)


def plot_event_time(paths: pd.DataFrame, path: Path) -> Path:
    configure()
    fig, ax = plt.subplots(figsize=(12.5, 4.8))
    for column, label, color, width in (
        ("q1", "Q1（低 SURP）", RED, 1.5),
        ("q3", "Q3", MUTED, 1.2),
        ("q5", "Q5（高 SURP）", TEAL, 2.4),
    ):
        if column in paths:
            ax.plot(paths.index, paths[column] * 100, label=label, color=color, linewidth=width)
    ax.axvline(0, color="#ffffff", linewidth=0.8, alpha=0.3)
    ax.axvline(20, color=AMBER, linewidth=0.9, alpha=0.55, linestyle="--")
    ax.text(20, ax.get_ylim()[1], " 出場", color=AMBER, fontsize=8, va="top")
    ax.set_xlabel("相對進場日（交易日）")
    ax.set_ylabel("累積報酬")
    ax.set_title("事件時間報酬：SURP 分組", loc="left", fontsize=15, pad=14)
    ax.text(
        0,
        1.02,
        "以進場前一日收盤為 0；含股利還原",
        transform=ax.transAxes,
        color=MUTED,
        fontsize=9,
    )
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.0f}%"))
    _finish(ax)
    return save(fig, path)


def plot_environments(table: pd.DataFrame, path: Path) -> Path:
    configure()
    data = table.loc[table["series"] == "long_short_net_50"].copy()
    fig, ax = plt.subplots(figsize=(10.4, 4.6))
    colors = [TEAL if value >= 0 else RED for value in data["ann_return"]]
    bars = ax.bar(data["period"], data["ann_return"] * 100, color=colors, width=0.55)
    for bar, (_, row) in zip(bars, data.iterrows(), strict=True):
        value = row["ann_return"] * 100
        ax.annotate(
            f"{value:+.1f}%\nSharpe {row['sharpe']:+.2f}",
            xy=(bar.get_x() + bar.get_width() / 2, value),
            xytext=(0, 6 if value >= 0 else -22),
            textcoords="offset points",
            ha="center",
            color=TEXT,
            fontsize=8,
        )
    ax.axhline(0, color="#ffffff", linewidth=0.8, alpha=0.3)
    ax.set_title("分環境：SURP 多空淨報酬（50/50，年化）", loc="left", fontsize=15, pad=14)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.0f}%"))
    _finish(ax)
    plt.setp(ax.get_xticklabels(), rotation=18, ha="right")
    return save(fig, path)


def plot_robustness(table: pd.DataFrame, path: Path) -> Path:
    configure()
    data = table.loc[table["status"] == "ok"].copy()
    fig, ax = plt.subplots(figsize=(10.8, 4.6))
    colors = [TEAL if value >= 0 else RED for value in data["ann_return"]]
    bars = ax.bar(data["version"], data["ann_return"] * 100, color=colors, width=0.55)
    for bar, (_, row) in zip(bars, data.iterrows(), strict=True):
        ax.annotate(
            f"{row['ann_return'] * 100:+.1f}%\nSR {row['sharpe']:+.2f}",
            xy=(bar.get_x() + bar.get_width() / 2, row["ann_return"] * 100),
            xytext=(0, 6 if row["ann_return"] >= 0 else -22),
            textcoords="offset points",
            ha="center",
            color=TEXT,
            fontsize=8,
        )
    ax.axhline(0, color="#ffffff", linewidth=0.8, alpha=0.3)
    ax.set_title("預先登記穩健性：多空 50/50 淨報酬（年化）", loc="left", fontsize=15, pad=14)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.0f}%"))
    _finish(ax)
    return save(fig, path)


def plot_capacity(table: pd.DataFrame, path: Path) -> Path:
    configure()
    fig, ax = plt.subplots(figsize=(9.6, 4.3))
    labels = [f"{int(value / 1e6)}M" for value in table["portfolio_value_twd"]]
    bars = ax.bar(labels, table["sharpe"], color=[TEAL, "#38bdf8", AMBER, "#f59e0b"], width=0.55)
    for bar, (_, row) in zip(bars, table.iterrows(), strict=True):
        ax.annotate(
            f"SR {row['sharpe']:+.2f}\n年化 {row['ann_return']:+.1%}",
            xy=(bar.get_x() + bar.get_width() / 2, row["sharpe"]),
            xytext=(0, 6 if row["sharpe"] >= 0 else -22),
            textcoords="offset points",
            ha="center",
            color=TEXT,
            fontsize=8,
        )
    ax.axhline(0, color="#ffffff", linewidth=0.8, alpha=0.3)
    ax.set_title("容量敏感度：AUM 與多空 50/50 淨 Sharpe", loc="left", fontsize=15, pad=14)
    ax.set_xlabel("投資組合規模")
    _finish(ax)
    return save(fig, path)


def plot_case(
    case: dict[str, object],
    price_history: pd.DataFrame,
    revenue_history: pd.DataFrame,
    path: Path,
) -> Path:
    configure()
    fig, (ax, ax_rev) = plt.subplots(
        2,
        1,
        figsize=(10.6, 6.6),
        sharex=False,
        gridspec_kw={"height_ratios": [2.4, 1.0], "hspace": 0.32},
    )
    good = bool(case.get("winner"))
    accent = TEAL if good else RED
    entry_date = pd.Timestamp(case["entry_date"])
    exit_date = pd.Timestamp(case["exit_date"])
    ax.plot(price_history["date"], price_history["close_adj"], color=accent, linewidth=1.8)
    ax.scatter(
        [entry_date],
        [case["entry_price"]],
        color=AMBER,
        s=55,
        zorder=5,
        label="進場",
    )
    ax.scatter(
        [exit_date],
        [case["exit_price"]],
        color=RED,
        s=55,
        zorder=5,
        label="出場",
    )
    ax.axvspan(entry_date, exit_date, color=accent, alpha=0.08, linewidth=0)
    ax.set_title(
        f"{case['stock_id']} {case['name']}｜{case['revenue_month']} 營收訊號",
        loc="left",
        fontsize=14,
        pad=14,
    )
    ax.text(
        0,
        1.02,
        f"SURP {case['surp']:+.2f}｜20 日報酬 {case['gross_return']:+.1%}｜"
        f"外資 pre20 {case['foreign_pre20']:+.2%}",
        transform=ax.transAxes,
        color=MUTED,
        fontsize=9,
    )
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    _finish(ax)

    colors = [TEAL if value >= 0 else RED for value in revenue_history["yoy"]]
    ax_rev.bar(
        revenue_history["revenue_month"],
        revenue_history["yoy"] * 100,
        color=colors,
        width=20,
        alpha=0.55,
        linewidth=0,
    )
    ax_rev.plot(
        revenue_history["revenue_month"],
        revenue_history["surp"].to_numpy() * 10,
        color=AMBER,
        linewidth=1.6,
        label="SURP × 10",
    )
    ax_rev.axhline(0, color="#ffffff", linewidth=0.8, alpha=0.25)
    ax_rev.set_ylabel("YoY / SURP×10")
    ax_rev.legend(loc="upper left", frameon=False, fontsize=8)
    ax_rev.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.0f}%"))
    _finish(ax_rev)
    return save(fig, path)
