"""技術指標（描述性，不產生交易訊號）。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import Config


def sma(values: pd.Series, window: int) -> pd.Series:
    """簡單移動平均；前 window-1 期為 NaN。"""
    return values.rolling(window, min_periods=window).mean()


def ema(values: pd.Series, span: int) -> pd.Series:
    """指數移動平均；min_periods=span，避免早期不穩定值。"""
    return values.ewm(span=span, adjust=False, min_periods=span).mean()


def rsi(values: pd.Series, window: int = 14) -> pd.Series:
    """Wilder RSI；全漲時為 100，全跌時為 0。"""
    delta = values.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / window, adjust=False, min_periods=window).mean()
    avg_loss = loss.ewm(alpha=1.0 / window, adjust=False, min_periods=window).mean()
    result = 100.0 - 100.0 / (1.0 + avg_gain / avg_loss.replace(0.0, np.nan))
    return result.where(avg_loss > 0, 100.0).where(avg_gain.notna())


def kd(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    *,
    window: int = 9,
    k_smooth: int = 3,
    d_smooth: int = 3,
) -> pd.DataFrame:
    """KD（9,3,3）；K/D 以前一期平滑，僅使用當期與過去資料。"""
    low_min = low.rolling(window, min_periods=window).min()
    high_max = high.rolling(window, min_periods=window).max()
    span = (high_max - low_min).replace(0.0, np.nan)
    rsv = (close - low_min) / span * 100.0
    k = rsv.ewm(alpha=1.0 / k_smooth, adjust=False, min_periods=window).mean()
    d = k.ewm(alpha=1.0 / d_smooth, adjust=False, min_periods=window).mean()
    return pd.DataFrame({"k": k, "d": d})


def macd(
    values: pd.Series,
    *,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> pd.DataFrame:
    """MACD 12/26/9；histogram = MACD - signal。"""
    fast_ema = ema(values, fast)
    slow_ema = ema(values, slow)
    line = fast_ema - slow_ema
    signal_line = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame(
        {"macd": line, "signal": signal_line, "histogram": line - signal_line}
    )


def bollinger(
    values: pd.Series, *, window: int = 20, num_std: float = 2.0
) -> pd.DataFrame:
    """布林通道（20, 2）；使用母體標準差。"""
    middle = sma(values, window)
    std = values.rolling(window, min_periods=window).std(ddof=0)
    return pd.DataFrame(
        {
            "middle": middle,
            "upper": middle + num_std * std,
            "lower": middle - num_std * std,
        }
    )


def ema_clouds(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    *,
    pairs: list[list[int]] | list[tuple[int, int]],
    source: str = "hl2",
    ma_type: str = "ema",
    offset: int = 0,
) -> pd.DataFrame:
    """Ripster EMA Clouds 的 Python 等價計算。

    輸入：OHLC 序列；`pairs` 為 (short, long) 週期清單。
    輸出：`ema_cloud_{i}_short`／`ema_cloud_{i}_long`。
    預設來源 hl2、EMA；SMA 僅作為 Pine 範本的替代選項。
    """
    if source == "hl2":
        values = (high.astype(float) + low.astype(float)) / 2.0
    elif source == "close":
        values = close.astype(float)
    else:
        raise ValueError("ema_clouds source 必須是 hl2 或 close")
    if ma_type not in {"ema", "sma"}:
        raise ValueError("ema_clouds ma_type 必須是 ema 或 sma")
    if not 0 <= offset <= 50:
        raise ValueError("ema_clouds offset 需介於 0–50")
    if not 1 <= len(pairs) <= 5:
        raise ValueError("ema_clouds 需要 1–5 組週期")
    output = pd.DataFrame(index=values.index)
    for index, pair in enumerate(pairs, start=1):
        if len(pair) != 2:
            raise ValueError("每個 EMA cloud 週期必須是 (short, long)")
        short, long = int(pair[0]), int(pair[1])
        if short < 2 or long > 500 or short >= long:
            raise ValueError("EMA cloud 週期需 2–500，且 short < long")
        if ma_type == "ema":
            # Pine 的 ema() 從第一根開始，不用 min_periods 裁掉前段。
            short_ma = values.ewm(span=short, adjust=False, min_periods=1).mean()
            long_ma = values.ewm(span=long, adjust=False, min_periods=1).mean()
        else:
            short_ma = sma(values, short)
            long_ma = sma(values, long)
        if offset:
            short_ma = short_ma.shift(offset)
            long_ma = long_ma.shift(offset)
        output[f"ema_cloud_{index}_short"] = short_ma
        output[f"ema_cloud_{index}_long"] = long_ma
    return output


def indicator_frame(
    prices: pd.DataFrame, cfg: Config, names: set[str] | None = None
) -> pd.DataFrame:
    """由 OHLCV 計算指標；`names` 為 None 時計算全部預設指標。"""
    required = {"date", "open_adj", "high_adj", "low_adj", "close_adj", "volume_shares"}
    missing = required.difference(prices.columns)
    if missing:
        raise ValueError(f"行情資料缺少欄位：{sorted(missing)}")
    frame = prices.sort_values("date").reset_index(drop=True)
    close = frame["close_adj"].astype(float)
    out = pd.DataFrame({"date": frame["date"]})
    windows = tuple(int(value) for value in cfg.get("indicators.sma_windows", [5, 20, 60, 120, 240]))
    boll = cfg.get("indicators.bollinger", {"window": 20, "std": 2})
    ema_cloud_cfg = cfg.get(
        "indicators.ema_clouds",
        {
            "source": "hl2",
            "ma_type": "ema",
            "pairs": [[8, 9], [5, 12], [34, 50]],
        },
    )
    kd_cfg = cfg.get("indicators.kd", {"window": 9, "k_smooth": 3, "d_smooth": 3})
    macd_cfg = cfg.get("indicators.macd", {"fast": 12, "slow": 26, "signal": 9})
    rsi_window = int(cfg.get("indicators.rsi_window", 14))
    volume_window = int(cfg.get("indicators.volume_ma_window", 20))

    if names is None or "sma" in names:
        for window in windows:
            out[f"sma_{window}"] = sma(close, window)
    if names is None or "bollinger" in names:
        bands = bollinger(
            close,
            window=int(boll.get("window", 20)),
            num_std=float(boll.get("std", 2)),
        )
        out = pd.concat([out, bands.add_prefix("boll_")], axis=1)
    if names is None or "ema_clouds" in names:
        clouds = ema_clouds(
            frame["high_adj"],
            frame["low_adj"],
            close,
            pairs=ema_cloud_cfg.get(
                "pairs", [[8, 9], [5, 12], [34, 50]]
            ),
            source=str(ema_cloud_cfg.get("source", "hl2")),
            ma_type=str(ema_cloud_cfg.get("ma_type", "ema")),
            offset=int(ema_cloud_cfg.get("offset", 0)),
        )
        out = pd.concat([out, clouds], axis=1)
    if names is None or "kd" in names:
        kd_frame = kd(
            frame["high_adj"].astype(float),
            frame["low_adj"].astype(float),
            close,
            window=int(kd_cfg.get("window", 9)),
            k_smooth=int(kd_cfg.get("k_smooth", 3)),
            d_smooth=int(kd_cfg.get("d_smooth", 3)),
        )
        out = pd.concat([out, kd_frame], axis=1)
    if names is None or "rsi" in names:
        out["rsi"] = rsi(close, rsi_window)
    if names is None or "macd" in names:
        macd_frame = macd(
            close,
            fast=int(macd_cfg.get("fast", 12)),
            slow=int(macd_cfg.get("slow", 26)),
            signal=int(macd_cfg.get("signal", 9)),
        )
        out = pd.concat([out, macd_frame], axis=1)
    if names is None or "volume_ma" in names:
        out["volume_ma"] = sma(frame["volume_shares"].astype(float), volume_window)
    return out


def pivot_points(
    high: pd.Series, low: pd.Series, dates: pd.Series, *, left: int = 5, right: int = 5
) -> pd.DataFrame:
    """偵測波段高低點（pivot high/low）。

    高點：該根 high 是左右各 N 根內最高；低點同理。
    為圖表標記用途；centered window 會使用右側資料，因此不作為交易訊號。
    """
    if left < 1 or right < 1:
        raise ValueError("pivot left/right 必須為正整數")
    window = left + right + 1
    high_series = high.astype(float)
    low_series = low.astype(float)
    high_window = high_series.rolling(window, center=True, min_periods=window).max()
    low_window = low_series.rolling(window, center=True, min_periods=window).min()
    high_mask = high_series.eq(high_window)
    low_mask = low_series.eq(low_window)
    rows: list[dict[str, object]] = []
    for index in range(len(high_series)):
        if bool(high_mask.iat[index]):
            rows.append(
                {
                    "date": dates.iat[index],
                    "type": "high",
                    "price": float(high_series.iat[index]),
                }
            )
        if bool(low_mask.iat[index]):
            rows.append(
                {
                    "date": dates.iat[index],
                    "type": "low",
                    "price": float(low_series.iat[index]),
                }
            )
    return pd.DataFrame(rows, columns=["date", "type", "price"])
