# Reduced Barra-style v1：設計理由

## 目的

用一個可解釋、可重跑的 reduced factor model，先把「風險從哪裡來」說清楚，再談風險控管與最佳化。這不是 Barra 官方模型，也沒有 Barra 的授權因子或產業分類。

## 結構

- 市場因子：總市值加權市場報酬，避免用迴歸截距時市場因子與 benchmark 脫節。
- Style：Beta、Momentum、Residual Volatility、Liquidity、Value、Size。
- 產業：7 個大類虛擬變數。
- 估計：月底曝露落後一期，次月報酬對 style／產業做 sqrt(市值) WLS；factor covariance 用 EWMA，specific variance 用殘差平方 EWMA。
- 風險：`σ² = wᵀ X F Xᵀ w + wᵀ D w`。
  - `w` 是 N×1 權重欄向量，`X` 是 N×K 曝露矩陣（列個股、欄因子），`F` 是 K×K 因子 covariance，`D` 是 N×N 特異變異數對角矩陣。
  - `⊤` 是轉置（transpose），不是次方；`Xᵀ` 為 K×N，方向與 `X` 相反，用來把因子風險投影回個股。

## 為什麼這樣做

- 曝露落後一期是 point-in-time 的最低要求；同月收盤後才知道的曝露不能用來解釋同月報酬。
- 市場因子用 cap-weighted 報酬，讓市場風險與 TAIEX 的相關性可檢查；style／產業因子才是 long-short 回歸。
- Size 用總市值（發行股數 × 未還原收盤），free float 不可得時不假裝有。
- Ledoit-Wolf 與 historical equal-weight 是基準，不是裝飾；如果 Barra-style 沒有更好，就不值得增加複雜度。

## 已知限制

- 只有 7 個產業群組，無法捕捉半導體／零組件／光電等次產業共同變異。
- 缺 free float、PIT 財報與完整歷史產業分類。
- 306 檔不是完整宇宙；177 筆 gap flags 仍 open。
- 樣本外 bias 1.219（排除 flags；區間 0.867–1.133），尚未通過驗收。
- `model_ready=false`；不可作正式風險預測或最佳化。

## 下一步

- 在 frozen snapshot 上測試 12–18 組產業、factor covariance 收縮與共同殘差因子。
- 只用 2019–2022 選參；2025–2026 若乾淨才作最終 holdout。
