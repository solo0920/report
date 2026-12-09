"""資料表 schema 定義與檢查。

每張資料表都要有欄位、型別與主鍵唯一性檢查（AGENTS.md 程式規範）。
型別採寬鬆判定：float 接受任何數值型別、string 接受 object/string、datetime 接受 datetime64。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd
from pandas.api import types as ptypes

ColumnKind = Literal["string", "float", "int", "bool", "datetime"]


class SchemaError(ValueError):
    """資料表不符合 schema。"""


@dataclass(frozen=True)
class Column:
    name: str
    kind: ColumnKind
    nullable: bool = False


@dataclass(frozen=True)
class TableSchema:
    name: str
    columns: tuple[Column, ...]
    primary_key: tuple[str, ...] = ()

    @property
    def names(self) -> list[str]:
        return [column.name for column in self.columns]


SECURITY_MASTER = TableSchema(
    name="security_master",
    columns=(
        Column("stock_id", "string"),
        Column("name", "string", nullable=True),
        Column("market", "string"),
        Column("listing_date", "datetime"),
        # 下市日（當日起不可交易）；null 表示目前仍上市
        Column("delisting_date", "datetime", nullable=True),
    ),
    primary_key=("stock_id",),
)

MONTHLY_REVENUE = TableSchema(
    name="monthly_revenue",
    columns=(
        Column("stock_id", "string"),
        Column("revenue_month", "datetime"),
        Column("revenue", "float"),
        Column("announce_date", "datetime", nullable=True),
    ),
    primary_key=("stock_id", "revenue_month"),
)

DAILY_PRICES = TableSchema(
    name="daily_prices",
    columns=(
        Column("stock_id", "string"),
        Column("date", "datetime"),
        Column("open_adj", "float", nullable=True),
        Column("high_adj", "float", nullable=True),
        Column("low_adj", "float", nullable=True),
        Column("close_adj", "float", nullable=True),
        Column("volume_shares", "float"),
        Column("turnover_twd", "float"),
        Column("open_limit_up", "bool"),
        Column("open_limit_down", "bool"),
    ),
    primary_key=("stock_id", "date"),
)

INSTITUTIONAL_FLOWS = TableSchema(
    name="institutional_flows",
    columns=(
        Column("stock_id", "string"),
        Column("date", "datetime"),
        Column("foreign_net_shares", "float"),
        Column("trust_net_shares", "float"),
    ),
    primary_key=("stock_id", "date"),
)

FINANCIALS = TableSchema(
    name="financials",
    columns=(
        Column("stock_id", "string"),
        Column("period_end", "datetime"),
        Column("announce_date", "datetime"),
        Column("book_equity_twd", "float"),
    ),
    primary_key=("stock_id", "period_end"),
)

DAILY_MARKET = TableSchema(
    name="daily_market",
    columns=(
        Column("stock_id", "string"),
        Column("date", "datetime"),
        Column("market_cap_twd", "float"),
    ),
    primary_key=("stock_id", "date"),
)

DAILY_VALUATION = TableSchema(
    name="daily_valuation",
    columns=(
        Column("stock_id", "string"),
        Column("date", "datetime"),
        Column("pbr", "float", nullable=True),
        Column("per", "float", nullable=True),
        Column("dividend_yield", "float", nullable=True),
    ),
    primary_key=("stock_id", "date"),
)

BENCHMARK_INDEX = TableSchema(
    name="benchmark_index",
    columns=(
        Column("index_id", "string"),
        Column("date", "datetime"),
        Column("close", "float"),
    ),
    primary_key=("index_id", "date"),
)

FINANCIAL_STATEMENTS = TableSchema(
    name="financial_statements",
    columns=(
        Column("stock_id", "string"),
        Column("date", "datetime"),
        Column("statement", "string"),
        Column("type", "string"),
        Column("value", "float", nullable=True),
        Column("origin_name", "string", nullable=True),
    ),
    primary_key=("stock_id", "date", "statement", "type"),
)


def validate_table(df: pd.DataFrame, schema: TableSchema) -> None:
    """檢查欄位齊全、型別正確、非空欄位無缺失、主鍵唯一。"""
    missing = [name for name in schema.names if name not in df.columns]
    if missing:
        raise SchemaError(f"{schema.name} 缺少欄位：{', '.join(missing)}")

    for column in schema.columns:
        series = df[column.name]
        if not _kind_matches(series, column.kind):
            raise SchemaError(
                f"{schema.name}.{column.name} 型別應為 {column.kind}，實際為 {series.dtype}"
            )
        if not column.nullable and series.isna().any():
            count = int(series.isna().sum())
            raise SchemaError(f"{schema.name}.{column.name} 有 {count} 筆缺失值（不可為空）")

    if schema.primary_key:
        pk = list(schema.primary_key)
        null_pk = df[pk].isna().any()
        if null_pk.any():
            raise SchemaError(f"{schema.name} 主鍵 {null_pk[null_pk].index.tolist()} 不可為空")
        duplicated = df.duplicated(subset=pk).sum()
        if duplicated:
            raise SchemaError(f"{schema.name} 主鍵 {pk} 有 {int(duplicated)} 筆重複")


def _kind_matches(series: pd.Series, kind: ColumnKind) -> bool:
    dtype = series.dtype
    if kind == "string":
        return isinstance(dtype, pd.StringDtype) or ptypes.is_object_dtype(dtype)
    if kind == "float":
        return ptypes.is_numeric_dtype(dtype) and not ptypes.is_bool_dtype(dtype)
    if kind == "int":
        return ptypes.is_integer_dtype(dtype)
    if kind == "bool":
        return ptypes.is_bool_dtype(dtype)
    if kind == "datetime":
        return ptypes.is_datetime64_any_dtype(dtype)
    return False  # pragma: no cover - Literal 已限制可選值
