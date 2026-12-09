# Historical equal-weight：基準理由

## 目的

最簡單的歷史波動基準：用過去 60 個月同一組權重的實現波動，當作下一期的風險預測。

## 方法

- 對共同子集的月報酬加權，計算 60 個月 standard deviation。
- 與 Barra-style、Ledoit-Wolf 使用同一組股票與權重。

## 限制

- 不看因子曝露，無法解釋風險來源。
- 對波動 regime 轉折反應慢。
- 目前 bias 1.219，與 Barra-style 1.219 接近；這表示 Barra-style 還沒有明顯勝過一個簡單基準。
