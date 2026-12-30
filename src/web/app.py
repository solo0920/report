"""本機研究控制台（FastAPI）。

提供專案狀態、設定、文件、待決問題與固定管線指令的操作介面。
只允許綁定 loopback；所有可執行指令都在程式內以白名單定義，不接受任意 shell。
"""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import threading
import urllib.parse
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import markdown
import pandas as pd
import uvicorn
import yaml
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.ai import graph_rag_demo
from src.config import PROJECT_ROOT, Config, load_config
from src.export import bi_export
from src.report import versions
from src.web import bi, code_editor, history, models, pipeline, platform, portfolio, risk, stock_report, stocks
from src.web.auth import (
    AdminAuth,
    OAuthError,
    is_public_path,
    render_login_page,
    safe_next_path,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"

DOCS: dict[str, dict[str, str]] = {
    "spec": {"title": "SPEC · 研究規格", "path": "docs/SPEC.md"},
    "tasks": {"title": "TASKS · 進度", "path": "docs/TASKS.md"},
    "agents": {"title": "AGENTS · 協作規則", "path": "AGENTS.md"},
    "questions": {"title": "OPEN QUESTIONS · 待決問題", "path": "docs/open_questions.md"},
    "data": {"title": "DATA SOURCES · 資料源", "path": "docs/DATA_SOURCES.md"},
    "terms": {"title": "DATA TERMS · 資料條款", "path": "docs/DATA_TERMS.md"},
    "demo": {"title": "DEMO MODE · 展示層", "path": "docs/DEMO_MODE_SPEC.md"},
    "profile": {"title": "STOCK PROFILE · 個股頁", "path": "docs/STOCK_PROFILE_SPEC.md"},
    "spike": {"title": "OFFICIAL DATA SPIKE · 官方查核", "path": "docs/OFFICIAL_DATA_SPIKE.md"},
    "readiness": {"title": "MODEL READINESS · 驗收門檻", "path": "docs/MODEL_READINESS.md"},
    "holdout": {"title": "HOLDOUT · 最終驗證協定", "path": "docs/HOLDOUT_PROTOCOL.md"},
    "checkpoints": {"title": "CHECKPOINTS · 資料檢查點", "path": "docs/CHECKPOINTS.md"},
}

DATA_FILES: tuple[dict[str, str], ...] = (
    {"key": "monthly_revenue", "label": "月營收", "path": "data/clean/monthly_revenue.parquet", "stage": "clean"},
    {"key": "daily_prices", "label": "日行情", "path": "data/clean/daily_prices.parquet", "stage": "clean"},
    {"key": "institutional_flows", "label": "法人買賣超",
     "path": "data/clean/institutional_flows.parquet", "stage": "clean"},
    {"key": "security_master", "label": "股票清單",
     "path": "data/clean/security_master.parquet", "stage": "clean"},
    {"key": "daily_valuation", "label": "估值資料",
     "path": "data/clean/daily_valuation.parquet", "stage": "clean"},
    {"key": "benchmark_index", "label": "TAIEX 報酬指數",
     "path": "data/clean/benchmark_index.parquet", "stage": "clean"},
    {"key": "financial_statements", "label": "財務報表",
     "path": "data/clean/financial_statements.parquet", "stage": "clean"},
    {"key": "events", "label": "事件特徵表",
     "path": "data/features/events.parquet", "stage": "features"},
)

BUILD_INPUT_KEYS = ("monthly_revenue", "daily_prices", "institutional_flows", "daily_valuation")
BLOCKING_QUESTIONS = ("Q1", "Q2", "Q3", "Q5", "Q6")

_QUESTION_ROW = re.compile(r"^\|\s*(Q\d+)\s*\|")
_TASK_ROW = re.compile(r"^- \[( |x|~)\] (.+)$")


@dataclass(frozen=True)
class ActionSpec:
    """一個可由控制台執行的固定指令。"""

    key: str
    label: str
    description: str
    command: tuple[str, ...]
    group: str
    implemented: bool = True
    locked_reason: str | None = None


def _actions() -> dict[str, ActionSpec]:
    python = sys.executable
    return {
        "tests": ActionSpec(
            "tests",
            "執行測試",
            "跑完整 pytest 測試套件，包含 point-in-time 與 schema 測試。",
            (python, "-m", "pytest", "-q"),
            "驗證",
        ),
        "lint": ActionSpec(
            "lint",
            "靜態檢查",
            "以 ruff 檢查風格與常見錯誤。",
            (python, "-m", "ruff", "check", "."),
            "驗證",
        ),
        "ingest": ActionSpec(
            "ingest",
            "抓取資料",
            "從 FinMind 抓取 pilot 宇宙的月營收、日行情、法人、股利與估值資料。",
            (python, "-m", "src.ingest.run"),
            "資料管線",
        ),
        "build": ActionSpec(
            "build",
            "建立特徵",
            "計算 SURP、訊號／進場日、法人籌碼時窗與控制變數，寫出 events.parquet。",
            (python, "-m", "src.signals.build"),
            "資料管線",
        ),
        "full": ActionSpec(
            "full",
            "完整重跑",
            "抓取資料（快取優先）→ 特徵 → 主版本檢定 → 報告與圖表。",
            (python, "-m", "src.research.full"),
            "資料管線",
        ),
        "history_update": ActionSpec(
            "history_update",
            "更新歷史資料",
            "官方 OpenAPI 最新快照優先，FinMind 補歷史與法人缺口（預設 55 檔）。",
            (python, "-m", "src.ingest.hybrid_update", "--limit", "55"),
            "資料維護",
        ),
        "main": ActionSpec(
            "main",
            "主版本檢定",
            "分組、IC、Fama-MacBeth、成本、容量，並產生完整報告與圖表。",
            (python, "-m", "src.inference.run_main"),
            "分析",
        ),
        "robust": ActionSpec(
            "robust",
            "穩健性 R1–R8",
            "執行預先登記的穩健性版本並更新總表。",
            (python, "-m", "src.inference.run_robust"),
            "分析",
        ),
    }


ACTIONS = _actions()


class RunRequest(BaseModel):
    action: str


class JobBusyError(RuntimeError):
    """已有另一個指令在執行。"""


@dataclass
class Job:
    id: str
    action: str
    label: str
    command: list[str]
    status: str
    created_at: str
    output: list[str] = field(default_factory=list)
    returncode: int | None = None
    started_at: str | None = None
    finished_at: str | None = None
    process: subprocess.Popen[str] | None = field(default=None, repr=False)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def append_output(self, text: str) -> None:
        with self.lock:
            self.output.append(text)
            if len(self.output) > 3000:
                del self.output[:1500]
                self.output.insert(0, "[控制台] 先前的輸出已截斷。\n")

    def snapshot(self, include_output: bool = False) -> dict[str, Any]:
        with self.lock:
            payload: dict[str, Any] = {
                "id": self.id,
                "action": self.action,
                "label": self.label,
                "command": " ".join(self.command),
                "status": self.status,
                "created_at": self.created_at,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "returncode": self.returncode,
            }
            if include_output:
                payload["output"] = "".join(self.output)
            return payload


class JobManager:
    """以背景執行緒執行固定指令，並保存最近幾次結果。"""

    def __init__(self, root: Path, max_jobs: int = 20) -> None:
        self.root = root
        self.max_jobs = max_jobs
        self._lock = threading.Lock()
        self._jobs: dict[str, Job] = {}
        self._order: list[str] = []
        self._active_id: str | None = None

    def start(self, spec: ActionSpec, command: list[str] | None = None) -> Job:
        with self._lock:
            active = self._jobs.get(self._active_id) if self._active_id else None
            if active and active.status in {"queued", "running"}:
                raise JobBusyError(f"「{active.label}」正在執行中，請等待完成")
            job = Job(
                id=uuid.uuid4().hex[:12],
                action=spec.key,
                label=spec.label,
                command=command or list(spec.command),
                status="queued",
                created_at=_now_iso(),
            )
            self._jobs[job.id] = job
            self._order.append(job.id)
            self._active_id = job.id
            while len(self._order) > self.max_jobs:
                old = self._order.pop(0)
                self._jobs.pop(old, None)
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job

    def _run(self, job: Job) -> None:
        with job.lock:
            job.status = "running"
            job.started_at = _now_iso()
        env = os.environ.copy()
        env.update(
            {
                "PYTHONUNBUFFERED": "1",
                "NO_COLOR": "1",
                "FORCE_COLOR": "0",
                "TERM": "dumb",
            }
        )
        try:
            process = subprocess.Popen(
                job.command,
                cwd=self.root,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env=env,
            )
            with job.lock:
                job.process = process
            assert process.stdout is not None
            for line in process.stdout:
                job.append_output(line)
            returncode = process.wait()
        except Exception as exc:  # pragma: no cover - 系統層級錯誤
            job.append_output(f"\n[控制台] 無法執行：{exc}\n")
            returncode = -1
        with job.lock:
            job.returncode = returncode
            job.status = "succeeded" if returncode == 0 else "failed"
            job.finished_at = _now_iso()
            job.process = None
        job.append_output(
            f"\n[控制台] 指令結束，exit code = {returncode}\n"
        )
        with self._lock:
            if self._active_id == job.id:
                self._active_id = None

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list_recent(self, limit: int = 12) -> list[dict[str, Any]]:
        with self._lock:
            ids = list(reversed(self._order[-limit:]))
            jobs = [self._jobs[job_id] for job_id in ids if job_id in self._jobs]
        return [job.snapshot() for job in jobs]

    def latest_by_action(self) -> dict[str, dict[str, Any]]:
        latest: dict[str, dict[str, Any]] = {}
        with self._lock:
            jobs = [self._jobs[job_id] for job_id in self._order if job_id in self._jobs]
        for job in jobs:
            latest[job.action] = job.snapshot()
        return latest

    def active(self) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(self._active_id) if self._active_id else None
        if job and job.status in {"queued", "running"}:
            return job.snapshot()
        return None


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _read_text(relative_path: str) -> str:
    path = PROJECT_ROOT / relative_path
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"找不到檔案：{relative_path}")
    return path.read_text(encoding="utf-8")


def parse_questions(text: str) -> list[dict[str, str]]:
    """解析 open_questions.md 的 Markdown 表格。"""
    items: list[dict[str, str]] = []
    for line in text.splitlines():
        if not _QUESTION_ROW.match(line):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        items.append(
            {
                "id": cells[0],
                "question": cells[1].replace("`", ""),
                "status": cells[2],
                "handling": cells[3],
            }
        )
    return items


def _question_counts(items: list[dict[str, str]]) -> dict[str, int]:
    return {
        "open": sum(1 for item in items if item["status"] == "OPEN"),
        "default": sum(1 for item in items if item["status"] == "DEFAULT"),
        "resolved": sum(1 for item in items if item["status"] == "RESOLVED"),
        "total": len(items),
    }


def parse_tasks(text: str) -> dict[str, Any]:
    """解析 TASKS.md 的章節與 checkbox。"""
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            current = {"title": stripped[3:].strip(), "items": []}
            sections.append(current)
            continue
        match = _TASK_ROW.match(stripped)
        if current is not None and match:
            state = {" ": "open", "x": "done", "~": "doing"}[match.group(1)]
            current["items"].append({"text": match.group(2).strip(), "state": state})
    done = sum(1 for section in sections for item in section["items"] if item["state"] == "done")
    total = sum(len(section["items"]) for section in sections)
    return {
        "sections": sections,
        "done": done,
        "total": total,
        "percent": round(done / total * 100, 1) if total else 0.0,
    }


def pending_config_paths(cfg: Config) -> list[str]:
    """列出值為 null（或空滑價級距）的設定路徑。"""
    pending: list[str] = []

    def walk(node: Any, prefix: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{prefix}.{key}" if prefix else key)
        elif node is None:
            pending.append(prefix)
        elif prefix == "costs.slippage.tiers" and node == []:
            pending.append(prefix)

    walk(cfg.raw, "")
    if cfg.get("costs.slippage.adv_tiers"):
        # 已採用 ADV 分級時，空的城市值級距不是未決事項。
        pending = [path for path in pending if path != "costs.slippage.tiers"]
    return pending


def data_status() -> list[dict[str, Any]]:
    """檢查資料檔是否存在、大小與修改時間。"""
    rows: list[dict[str, Any]] = []
    for item in DATA_FILES:
        path = PROJECT_ROOT / item["path"]
        exists = path.is_file()
        stat = path.stat() if exists else None
        rows.append(
            {
                **item,
                "exists": exists,
                "size_bytes": stat.st_size if stat else 0,
                "modified_at": (
                    datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds")
                    if stat
                    else None
                ),
            }
        )
    return rows


def _ingest_progress(cfg: Config) -> dict[str, Any] | None:
    path = cfg.resolve_path("data.raw_dir") / "progress.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return {
        "completed": int(payload.get("completed", 0)),
        "total": int(payload.get("total", 0)),
        "failed": len(payload.get("failed", {})),
        "rate_limited": bool(payload.get("rate_limited", False)),
        "current": payload.get("current"),
        "finished_at": payload.get("finished_at"),
    }


def _build_reason(cfg: Config, data: list[dict[str, Any]], pending: list[str]) -> str | None:
    missing = [
        row["label"]
        for row in data
        if row["key"] in BUILD_INPUT_KEYS and not row["exists"]
    ]
    if missing:
        return "缺少清洗資料：" + "、".join(missing)
    unresolved = [
        key
        for key in ("surp.sigma_floor", "surp.min_base_revenue_twd")
        if key in pending
    ]
    if unresolved:
        return "研究參數未決：" + "、".join(unresolved)
    return None


def _full_reason(pending: list[str]) -> str | None:
    unresolved = [
        key
        for key in ("surp.sigma_floor", "surp.min_base_revenue_twd")
        if key in pending
    ]
    if unresolved:
        return "研究參數未決：" + "、".join(unresolved)
    return None


def _action_payloads(
    cfg: Config,
    data: list[dict[str, Any]],
    pending: list[str],
    latest: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    for spec in ACTIONS.values():
        reason = spec.locked_reason
        available = spec.implemented and reason is None
        if spec.key in {"build", "main", "robust"}:
            reason = _build_reason(cfg, data, pending)
            available = reason is None
        elif spec.key == "full":
            reason = _full_reason(pending)
            available = reason is None
        payloads.append(
            {
                "key": spec.key,
                "label": spec.label,
                "description": spec.description,
                "command": " ".join(spec.command),
                "group": spec.group,
                "available": available,
                "reason": reason,
                "last_run": latest.get(spec.key),
            }
        )
    return payloads


def _git_info() -> dict[str, Any]:
    def run(*args: str) -> str | None:
        try:
            result = subprocess.run(
                ["git", *args],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        return result.stdout.strip() if result.returncode == 0 else None

    commit = run("rev-parse", "--short", "HEAD")
    return {
        "commit": commit or "—",
        "dirty": bool(run("status", "--porcelain")),
        "committed_at": run("log", "-1", "--format=%cI"),
    }


def _research_summary(
    cfg: Config, version: str | None = None
) -> tuple[str, dict[str, Any] | None]:
    try:
        resolved, directory = versions.resolve_for_read(cfg, version)
    except versions.VersionError:
        return version or versions.default_version(cfg), None
    try:
        return resolved, json.loads(
            (directory / "research_summary.json").read_text(encoding="utf-8")
        )
    except (json.JSONDecodeError, OSError):
        return resolved, None


def _research_block(cfg: Config, version: str | None = None) -> dict[str, Any]:
    resolved, summary = _research_summary(cfg, version)
    if summary is None:
        return {
            "available": False,
            "version": resolved,
            "versions": versions.list_versions(cfg),
            "generated_at": None,
            "headline": None,
        }
    return {
        "available": True,
        "version": resolved,
        "versions": versions.list_versions(cfg),
        "generated_at": summary.get("generated_at"),
        "headline": summary.get("headline"),
        "pilot": summary.get("pilot"),
        "report_url": f"/reports/{resolved}/research_report.md",
    }


def _pipeline(
    questions: list[dict[str, str]],
    data: list[dict[str, Any]],
    pending: list[str],
    build_reason: str | None,
    research_available: bool,
) -> list[dict[str, str]]:
    blocking = [
        item for item in questions if item["id"] in BLOCKING_QUESTIONS and item["status"] != "RESOLVED"
    ]
    clean_rows = [row for row in data if row["stage"] == "clean"]
    clean_ready = all(row["exists"] for row in clean_rows)
    features_ready = any(row["key"] == "events" and row["exists"] for row in data)
    return [
        {
            "label": "決策定案",
            "state": "done" if not blocking else "ready",
            "detail": (
                f"{len(blocking)} 個關鍵決策未定"
                if blocking
                else "Q1／Q2／Q3／Q5／Q6 已結案"
            ),
        },
        {
            "label": "資料抓取",
            "state": "done" if clean_ready else "blocked",
            "detail": (
                "FinMind pilot 已抓取並快取"
                if clean_ready
                else "等待 D1 與 src/ingest"
            ),
        },
        {
            "label": "資料清洗",
            "state": "done" if clean_ready else "blocked",
            "detail": (
                "核心 clean 檔已就位"
                if clean_ready
                else f"{sum(row['exists'] for row in clean_rows)}/{len(clean_rows)} 個 clean 檔"
            ),
        },
        {
            "label": "特徵建立",
            "state": "done" if features_ready else ("ready" if build_reason is None else "blocked"),
            "detail": (
                "events.parquet 已存在"
                if features_ready
                else (build_reason or "可以執行 build")
            ),
        },
        {
            "label": "統計檢定",
            "state": "done" if research_available else ("ready" if features_ready else "blocked"),
            "detail": (
                "報告與 summary 已產生"
                if research_available
                else ("可以執行主版本檢定" if features_ready else "需要 events.parquet")
            ),
        },
    ]


def _load_config_or_500() -> Config:
    try:
        return load_config()
    except Exception as exc:  # noqa: BLE001 - 將設定錯誤轉成 API 訊息
        raise HTTPException(status_code=500, detail=f"設定檔載入失敗：{exc}") from exc


app = FastAPI(title="量化智研 Quant Intelligence", version="0.1.0")
app.state.auth = AdminAuth(load_config())
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
_reports_dir = PROJECT_ROOT / "reports"
_reports_dir.mkdir(parents=True, exist_ok=True)
app.mount("/reports", StaticFiles(directory=_reports_dir), name="reports")
manager = JobManager(PROJECT_ROOT)
app.include_router(stocks.router)
app.include_router(stock_report.router)
app.include_router(code_editor.router)
app.include_router(history.router)
app.include_router(risk.router)
app.include_router(pipeline.router)
app.include_router(models.router)


def _hardened(response: Response) -> Response:
    """所有回應共用的安全標頭。"""
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _default_port(scheme: str) -> int | None:
    return {"http": 80, "https": 443}.get(scheme)


def _same_origin(request: Request, origin: str) -> bool:
    """檢查 state-changing 請求的 Origin；容許 loopback 別名與瀏覽器 Fetch Metadata。"""
    # 瀏覽器自動送出、無法由跨站頁面偽造；可處理 localhost／127.0.0.1 別名。
    if request.headers.get("sec-fetch-site") in {"same-origin", "none"}:
        return True
    parsed = urllib.parse.urlsplit(origin)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    try:
        request_port = request.url.port or _default_port(request.url.scheme)
        origin_port = parsed.port or _default_port(parsed.scheme)
    except ValueError:
        return False
    if request_port != origin_port:
        return False
    if parsed.hostname == request.url.hostname:
        return (
            parsed.scheme == request.url.scheme
            or request.url.hostname in LOOPBACK_HOSTS
        )
    return (
        request.url.hostname in LOOPBACK_HOSTS
        and parsed.hostname in LOOPBACK_HOSTS
    )


@app.middleware("http")
async def admin_guard(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """未登入者不得取得任何完整資料；API 回 401，頁面導向登入頁。"""
    auth: AdminAuth = request.app.state.auth
    token = request.cookies.get(auth.cookie_name)
    session = auth.get_session(token)
    request.state.admin_email = session.email if session else None

    if request.method not in {"GET", "HEAD", "OPTIONS"} and request.url.path != "/auth/logout":
        origin = request.headers.get("origin")
        if origin and not _same_origin(request, origin):
            print(
                f"[console] 拒絕 Origin={origin!r} host={request.url.netloc!r}",
                flush=True,
            )
            return _hardened(
                JSONResponse(
                    {"detail": "Origin 不符", "origin": origin},
                    status_code=403,
                )
            )

    if session is None and not is_public_path(request.url.path):
        if request.url.path.startswith("/api/"):
            return _hardened(JSONResponse({"detail": "需要管理者登入"}, status_code=401))
        target = request.url.path
        if request.url.query:
            target = f"{target}?{request.url.query}"
        location = f"/login?next={urllib.parse.quote(target, safe='/')}"
        return _hardened(RedirectResponse(location, status_code=303))

    response = await call_next(request)
    return _hardened(response)


@app.get("/login", include_in_schema=False)
def login_page(
    request: Request,
    next: str | None = None,
    error: str | None = None,
    logged_out: bool = False,
) -> Any:
    """顯示管理者登入頁；已登入者直接回首頁。"""
    auth: AdminAuth = request.app.state.auth
    if auth.get_session(request.cookies.get(auth.cookie_name)):
        return RedirectResponse("/", status_code=303)
    page = render_login_page(
        auth,
        error=error,
        next_path=safe_next_path(next),
        logged_out=logged_out,
    )
    response = HTMLResponse(page)
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; img-src data:; "
        "form-action 'self' https://accounts.google.com; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.get("/auth/login", include_in_schema=False)
def auth_login(request: Request, next: str | None = None) -> Any:
    """開始 Google OAuth；設定短期 state cookie 後導向 Google。"""
    auth: AdminAuth = request.app.state.auth
    if auth.get_session(request.cookies.get(auth.cookie_name)):
        return RedirectResponse("/", status_code=303)
    try:
        state, url = auth.start_login(next)
    except OAuthError:
        return HTMLResponse(
            render_login_page(auth, error="config", next_path=safe_next_path(next)),
            status_code=503,
        )
    response = RedirectResponse(url, status_code=303)
    response.set_cookie(
        auth.state_cookie_name,
        state,
        max_age=auth.state_max_age,
        httponly=True,
        samesite="lax",
        secure=auth.cookie_secure,
        path="/auth",
    )
    return response


def _login_error(auth: AdminAuth, code: str) -> RedirectResponse:
    response = RedirectResponse(f"/login?error={urllib.parse.quote(code)}", status_code=303)
    response.delete_cookie(auth.state_cookie_name, path="/auth")
    return response


@app.get("/auth/callback", include_in_schema=False)
def auth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> Any:
    """Google OAuth callback：驗證 state、換 token、檢查 allowlist、建立 session。"""
    auth: AdminAuth = request.app.state.auth
    if error:
        return _login_error(auth, "denied")
    cookie_state = request.cookies.get(auth.state_cookie_name) or ""
    if (
        not code
        or not state
        or not cookie_state
        or not secrets.compare_digest(cookie_state.encode("utf-8"), state.encode("utf-8"))
    ):
        return _login_error(auth, "state")
    pending = auth.consume_pending(state)
    if pending is None:
        return _login_error(auth, "state")
    try:
        profile = auth.complete_login(code, pending.code_verifier)
    except OAuthError as exc:
        return _login_error(auth, exc.code)
    token = auth.create_session(profile.email)
    response = RedirectResponse(safe_next_path(pending.next_path), status_code=303)
    response.set_cookie(
        auth.cookie_name,
        token,
        max_age=auth.session_max_age,
        httponly=True,
        samesite="lax",
        secure=auth.cookie_secure,
        path="/",
    )
    response.delete_cookie(auth.state_cookie_name, path="/auth")
    return response


@app.post("/auth/logout")
def auth_logout(request: Request) -> RedirectResponse:
    """登出並刪除伺服器端 session。"""
    auth: AdminAuth = request.app.state.auth
    auth.destroy_session(request.cookies.get(auth.cookie_name))
    response = RedirectResponse("/login?logged_out=1", status_code=303)
    response.delete_cookie(auth.cookie_name, path="/")
    return response


@app.get("/api/auth/me")
def auth_me(request: Request) -> dict[str, Any]:
    """回傳目前登入狀態；不提供任何完整資料。"""
    auth: AdminAuth = request.app.state.auth
    session = auth.get_session(request.cookies.get(auth.cookie_name))
    return {
        "authenticated": session is not None,
        "email": session.email if session else None,
    }


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


_INDICATOR_LABELS: dict[str, str] = {
    "sma_windows": "SMA",
    "bollinger": "布林通道",
    "ema_clouds": "EMA 雲帶",
    "kd": "KD",
    "rsi_window": "RSI",
    "macd": "MACD",
    "volume_ma_window": "成交量均線",
    "pivots": "波段高低",
}


def _candidate_count() -> int:
    path = PROJECT_ROOT / "config" / "full_universe_candidates.csv"
    if not path.is_file():
        return 0
    try:
        frame = pd.read_csv(path, usecols=["stock_id"])
    except (OSError, ValueError, pd.errors.ParserError):
        return 0
    return int(len(frame))


def _history_feature(candidates: int) -> dict[str, Any]:
    check: dict[str, Any] = {}
    path = PROJECT_ROOT / ".run" / "history_check.json"
    if path.is_file():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                check = payload
        except (OSError, json.JSONDecodeError):
            check = {}
    return {
        "checked_at": check.get("checked_at"),
        "local_latest": check.get("finmind_local_latest"),
        "twse_price_date": check.get("twse_price_date"),
        "tpex_price_date": check.get("tpex_price_date"),
        "twse_revenue_month": check.get("twse_revenue_month"),
        "errors": len(check.get("errors") or []),
        "candidates": candidates,
    }


def _latest_data_version() -> dict[str, Any]:
    directory = PROJECT_ROOT / "reports" / "data_versions"
    if not directory.is_dir():
        return {}
    for path in sorted(directory.glob("*.json"), reverse=True):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict):
            return payload
    return {}


def _risk_feature() -> dict[str, Any]:
    path = PROJECT_ROOT / "reports" / "risk_v1" / "summary.json"
    summary: dict[str, Any] = {}
    if path.is_file():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                summary = payload
        except (OSError, json.JSONDecodeError):
            summary = {}
    factor = (summary.get("validation") or {}).get("factor") or {}
    values: dict[str, float | None] = {}
    for key in ("bias", "lower", "upper"):
        raw = factor.get(key)
        values[key] = float(raw) if isinstance(raw, (int, float)) else None
    bias, lower, upper = values["bias"], values["lower"], values["upper"]
    passed = (
        bias is not None
        and lower is not None
        and upper is not None
        and lower <= bias <= upper
    )
    return {
        "factors": len(summary.get("factor_names") or []),
        "months": summary.get("months"),
        "mean_obs": summary.get("mean_obs"),
        "mean_r2": summary.get("mean_r2"),
        "bias": bias,
        "lower": lower,
        "upper": upper,
        "passed": passed,
        "shares_available": bool(summary.get("shares_available")),
        "corporate_actions_available": bool(summary.get("corporate_actions_available")),
        "start": summary.get("start"),
        "end": summary.get("end"),
    }


def _feature_summaries(
    cfg: Config,
    data: list[dict[str, Any]],
    pending: list[str],
    actions: list[dict[str, Any]],
    research: dict[str, Any],
) -> dict[str, Any]:
    """組裝總覽功能卡所需的輕量摘要，不重跑研究或模型。"""
    candidates = _candidate_count()
    features: dict[str, Any] = {}

    bundles: list[dict[str, Any]] = []
    stock_root = PROJECT_ROOT / "reports" / "stock"
    if stock_root.is_dir():
        for path in sorted(stock_root.iterdir()):
            run_path = path / "report_run.json"
            if not (path.is_dir() and run_path.is_file()):
                continue
            try:
                run = json.loads(run_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(run, dict):
                bundles.append(
                    {
                        "id": path.name,
                        "stock_id": run.get("stock_id"),
                        "name": run.get("name"),
                        "version": run.get("version"),
                        "generated_at": run.get("generated_at"),
                        "data_as_of": run.get("data_as_of"),
                    }
                )
    latest_bundle = (
        max(bundles, key=lambda item: str(item.get("generated_at") or ""))
        if bundles
        else None
    )
    features["stock"] = {"bundles": len(bundles), "latest": latest_bundle}
    features["history"] = _history_feature(candidates)

    indicator_cfg = (cfg.raw.get("indicators") or {}) if isinstance(cfg.raw, dict) else {}
    features["indicators"] = {
        "count": len(indicator_cfg),
        "keys": list(indicator_cfg),
        "labels": [_INDICATOR_LABELS.get(key, key) for key in indicator_cfg],
    }

    try:
        specs = stocks.strategy_specs()
        features["strategies"] = {
            "total": len(specs),
            "enabled": sum(1 for spec in specs if spec.enabled),
            "active": sum(1 for spec in specs if spec.status == "active"),
            "categories": sorted({spec.category for spec in specs if spec.category}),
        }
    except Exception:  # noqa: BLE001 - 單一功能摘要失敗不影響總覽
        features["strategies"] = {"total": 0, "enabled": 0, "active": 0, "categories": []}

    try:
        pipeline_view = pipeline.payload()
        snapshot = pipeline_view.get("snapshot") or {}
        coverage = pipeline_view.get("coverage") or {}
        nodes = pipeline_view.get("nodes") or []
        current = pipeline_view.get("current_run")
        recent = pipeline_view.get("recent_runs") or []
        features["pipeline"] = {
            "generated_at": pipeline_view.get("generated_at"),
            "snapshot_id": snapshot.get("snapshot_id"),
            "snapshot_status": snapshot.get("status"),
            "clean_stocks": coverage.get("clean_full_stocks"),
            "universe_total": coverage.get("universe_total"),
            "current_run": (
                {
                    "pipeline": current.get("pipeline"),
                    "step": current.get("current_step"),
                }
                if isinstance(current, dict)
                else None
            ),
            "nodes_ok": sum(1 for node in nodes if node.get("status") == "ok"),
            "nodes_total": len(nodes),
            "latest_run_at": recent[0].get("started_at") if recent else None,
        }
    except Exception:  # noqa: BLE001
        features["pipeline"] = {
            "generated_at": None,
            "snapshot_id": None,
            "snapshot_status": None,
            "clean_stocks": None,
            "universe_total": None,
            "current_run": None,
            "nodes_ok": 0,
            "nodes_total": 0,
            "latest_run_at": None,
        }

    model_count = 0
    models_path = PROJECT_ROOT / "config" / "models.yaml"
    if models_path.is_file():
        try:
            models_raw = yaml.safe_load(models_path.read_text(encoding="utf-8"))
            if isinstance(models_raw, dict):
                model_count = len(models_raw.get("models") or [])
        except (OSError, yaml.YAMLError):
            model_count = 0
    version_info = _latest_data_version()
    gap_review: dict[str, Any] = {}
    gap_path = PROJECT_ROOT / "reports" / "data_quality" / "gap_review_summary.json"
    if gap_path.is_file():
        try:
            gap_payload = json.loads(gap_path.read_text(encoding="utf-8"))
            if isinstance(gap_payload, dict):
                gap_review = gap_payload
        except (OSError, json.JSONDecodeError):
            gap_review = {}
    model_coverage = version_info.get("coverage") or {}
    features["models"] = {
        "count": model_count,
        "snapshot_id": version_info.get("snapshot_id"),
        "snapshot_status": version_info.get("status"),
        "model_ready": bool(version_info.get("model_ready")),
        "open_flags": int((gap_review.get("by_decision") or {}).get("open", 0)),
        "clean_stocks": model_coverage.get("clean_full_stocks"),
        "universe_total": model_coverage.get("universe_total"),
    }
    features["risk"] = _risk_feature()

    pilot = research.get("pilot") or {}
    industries = None
    selected_as_of = None
    version = research.get("version")
    if version:
        stats_path = PROJECT_ROOT / "reports" / str(version) / "tables" / "universe_stats.csv"
        if stats_path.is_file():
            try:
                stats = pd.read_csv(
                    stats_path,
                    usecols=lambda name: name in {"industry", "selected_as_of"},
                )
                if "industry" in stats.columns:
                    industries = int(stats["industry"].dropna().nunique())
                if "selected_as_of" in stats.columns:
                    values = stats["selected_as_of"].dropna().astype(str)
                    selected_as_of = max(values) if len(values) else None
            except (OSError, ValueError, pd.errors.ParserError):
                pass
    features["universe"] = {
        "version": version,
        "universe": pilot.get("universe"),
        "current": pilot.get("current"),
        "delisted": pilot.get("delisted"),
        "industries": industries,
        "selected_as_of": selected_as_of,
        "candidates": candidates,
    }
    features["actions"] = {
        "total": len(actions),
        "available": sum(1 for item in actions if item.get("available")),
        "data_files": sum(1 for item in data if item.get("exists")),
        "data_total": len(data),
    }
    features["config"] = {
        "path": "config/main.yaml",
        "pending": len(pending),
        "pending_paths": pending[:5],
    }
    features["docs"] = {
        "count": sum(
            1 for item in DOCS.values() if (PROJECT_ROOT / item["path"]).is_file()
        ),
        "total": len(DOCS),
    }
    return features


@app.get("/api/overview")
def overview() -> dict[str, Any]:
    cfg = _load_config_or_500()
    questions_text = _read_text("docs/open_questions.md")
    tasks_text = _read_text("docs/TASKS.md")
    questions = parse_questions(questions_text)
    counts = _question_counts(questions)
    tasks = parse_tasks(tasks_text)
    data = data_status()
    pending = pending_config_paths(cfg)
    build_reason = _build_reason(cfg, data, pending)
    latest = manager.latest_by_action()
    actions = _action_payloads(cfg, data, pending, latest)
    open_questions = [item for item in questions if item["status"] != "RESOLVED"]

    clean_rows = [row for row in data if row["stage"] == "clean"]
    features_ready = any(row["key"] == "events" and row["exists"] for row in data)
    research = _research_block(cfg)
    features = _feature_summaries(cfg, data, pending, actions, research)
    if research["available"]:
        stage = {"code": "REPORT", "label": "研究報告已產生"}
    elif features_ready:
        stage = {"code": "FEATURES", "label": "特徵表已建立"}
    elif all(row["exists"] for row in clean_rows):
        stage = {"code": "CLEAN", "label": "清洗資料已就位"}
    else:
        stage = {"code": "SCAFFOLD", "label": "骨架完成 · 尚未接入資料"}

    return {
        "generated_at": _now_iso(),
        "project": {
            "name": cfg.get("project.name"),
            "seed": cfg.get("project.seed"),
            "title": "台股月營收驚喜 × 法人籌碼",
            "brand": portfolio.BRAND["name"],
            "root": str(PROJECT_ROOT),
        },
        "brand": portfolio.BRAND,
        "portfolio_summary": {
            "tracks": [
                {
                    "id": item["id"],
                    "title": item["title"],
                    "subtitle": item["subtitle"],
                    "tone": item["tone"],
                    "href": item["href"],
                }
                for item in portfolio.TRACKS
            ],
            "projects": [
                {
                    "id": item["id"],
                    "name": item["name"],
                    "kicker": item["kicker"],
                    "role": item["role"],
                    "summary": item["summary"],
                    "tone": item["tone"],
                }
                for item in portfolio.PROJECTS
            ],
        },
        "git": _git_info(),
        "stage": stage,
        "decisions": counts,
        "tasks": {
            "done": tasks["done"],
            "total": tasks["total"],
            "percent": tasks["percent"],
        },
        "data": data,
        "pending_config": pending,
        "actions": actions,
        "pipeline": _pipeline(questions, data, pending, build_reason, research["available"]),
        "open_questions": open_questions[:6],
        "last_runs": latest,
        "research": research,
        "features": features,
        "ingest_progress": _ingest_progress(cfg),
        "web": {
            "refresh_seconds": cfg.get("web.refresh_seconds", 2),
        },
    }


@app.get("/api/portfolio")
def portfolio_view() -> dict[str, Any]:
    """作品集、職能對照與工作方式。"""
    return portfolio.portfolio_payload()


@app.get("/api/platform")
def platform_view() -> dict[str, Any]:
    """端到端平台架構、分層與目前證據摘要。"""
    return platform.platform_payload()


@app.get("/api/ai-lab")
def ai_lab_view() -> dict[str, Any]:
    """離線 Graph RAG 示範、圖結構與可重算評測。"""
    return graph_rag_demo.demo_payload()


@app.get("/api/ai-lab/search")
def ai_lab_search(q: str = "", mode: str = "graph", k: int = 3) -> dict[str, Any]:
    """在離線示範語料上執行 baseline 或 graph 檢索。"""
    if mode not in {"baseline", "graph"}:
        raise HTTPException(status_code=400, detail="mode 必須是 baseline 或 graph")
    if not q.strip():
        raise HTTPException(status_code=400, detail="請輸入查詢字串")
    return graph_rag_demo.rank_documents(q.strip(), mode=mode, k=max(1, min(k, 10)))


@app.get("/api/ai-lab/graph.cypher")
def ai_lab_cypher() -> Response:
    """下載 Neo4j Cypher seed。"""
    return Response(
        graph_rag_demo.to_cypher(),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="quant_graph.cypher"'},
    )


@app.get("/api/bi")
def bi_view() -> dict[str, Any]:
    """Power BI-ready 星型模型 manifest、表格預覽與量值指南。"""
    return bi.bi_payload()


@app.get("/api/bi/download/{name}")
def bi_download(name: str) -> FileResponse:
    """下載單一 BI 匯出表（僅 manifest 白名單）。"""
    try:
        path = bi_export.table_path(name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="找不到 BI 資料表") from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="BI 資料表檔案不存在")
    return FileResponse(
        path,
        media_type="text/csv; charset=utf-8",
        filename=path.name,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/config")
def config_view() -> dict[str, Any]:
    cfg = _load_config_or_500()
    return {
        "path": "config/main.yaml",
        "raw": cfg.raw,
        "yaml": _read_text("config/main.yaml"),
        "pending": pending_config_paths(cfg),
    }


@app.get("/api/questions")
def questions_view() -> dict[str, Any]:
    items = parse_questions(_read_text("docs/open_questions.md"))
    return {"items": items, "counts": _question_counts(items)}


@app.get("/api/tasks")
def tasks_view() -> dict[str, Any]:
    return parse_tasks(_read_text("docs/TASKS.md"))


@app.get("/api/versions")
def versions_view() -> dict[str, Any]:
    cfg = _load_config_or_500()
    return {
        "items": versions.list_versions(cfg),
        "default": versions.default_version(cfg),
        "output": versions.output_version(cfg),
    }


@app.get("/api/universe")
def universe_view(version: str | None = None) -> dict[str, Any]:
    cfg = _load_config_or_500()
    try:
        resolved, directory = versions.resolve_for_read(cfg, version)
    except versions.VersionError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    path = directory / "tables" / "universe_stats.csv"
    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"版本 {resolved} 缺少 universe_stats.csv；請重跑該版本的主版本檢定",
        )
    frame = pd.read_csv(path, dtype={"stock_id": "string", "selected_as_of": "string"})
    rows = json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso"))
    industry_counts = (
        frame.groupby("industry").size().sort_values(ascending=False).rename("count").reset_index()
    )
    reason_counts = (
        frame.groupby("selection_reason")
        .size()
        .sort_values(ascending=False)
        .rename("count")
        .reset_index()
    )
    group_counts = frame.groupby("group").size().rename("count").reset_index()
    top = frame.sort_values("q5_contribution", ascending=False).head(10)
    summary = json.loads((directory / "research_summary.json").read_text(encoding="utf-8"))
    return {
        "available": True,
        "version": resolved,
        "frozen": versions.is_frozen(cfg, resolved),
        "versions": versions.list_versions(cfg),
        "selected_as_of": str(frame["selected_as_of"].mode().iloc[0]) if len(frame) else None,
        "rows": rows,
        "meta": {
            "universe": int(len(frame)),
            "current": int((frame["group"] == "current").sum()),
            "delisted": int((frame["group"] == "delisted").sum()),
            "industries": int(frame["industry"].nunique()),
            "q5_contribution_sum": float(frame["q5_contribution"].sum()),
            "q5_contribution_total": float(
                pd.read_csv(directory / "tables" / "monthly_portfolios.csv")["q5_gross"].sum()
            ),
            "report_generated_at": summary.get("generated_at"),
            "industry_counts": json.loads(industry_counts.to_json(orient="records")),
            "group_counts": json.loads(group_counts.to_json(orient="records")),
            "reason_counts": json.loads(reason_counts.to_json(orient="records")),
            "q5_top": json.loads(top.to_json(orient="records", force_ascii=False, date_format="iso")),
        },
    }


@app.get("/api/research")
def research_view(version: str | None = None) -> dict[str, Any]:
    cfg = _load_config_or_500()
    try:
        resolved, directory = versions.resolve_for_read(cfg, version)
    except versions.VersionError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        summary = json.loads(
            (directory / "research_summary.json").read_text(encoding="utf-8")
        )
    except (json.JSONDecodeError, OSError) as exc:
        raise HTTPException(status_code=500, detail=f"summary 讀取失敗：{exc}") from exc

    report_path = directory / "research_report.md"
    report_html = ""
    report_raw = ""
    if report_path.is_file():
        report_raw = report_path.read_text(encoding="utf-8")
        report_html = markdown.markdown(
            report_raw,
            extensions=["tables", "fenced_code", "sane_lists", "toc"],
            output_format="html5",
        )
        report_html = report_html.replace(
            'src="figures/', f'src="/reports/{resolved}/figures/'
        )
        report_html = report_html.replace(
            'src="./figures/', f'src="/reports/{resolved}/figures/'
        )
        report_html = report_html.replace(
            'href="reports/', f'href="/reports/{resolved}/'
        )
        report_html = report_html.replace(
            'href="./reports/', f'href="/reports/{resolved}/'
        )
    quality_path = directory / "data_quality.md"
    quality_html = ""
    if quality_path.is_file():
        quality_html = markdown.markdown(
            quality_path.read_text(encoding="utf-8"),
            extensions=["tables", "fenced_code", "sane_lists"],
            output_format="html5",
        )
    return {
        "available": True,
        "version": resolved,
        "frozen": versions.is_frozen(cfg, resolved),
        "versions": versions.list_versions(cfg),
        "summary": summary,
        "report_html": report_html,
        "report_raw": report_raw,
        "data_quality_html": quality_html,
        "report_url": f"/reports/{resolved}/research_report.md",
        "summary_url": f"/reports/{resolved}/research_summary.json",
        "tables_url": f"/reports/{resolved}/tables",
        "figures_url": f"/reports/{resolved}/figures",
    }


@app.get("/api/docs")
def docs_index() -> dict[str, Any]:
    return {
        "items": [
            {"key": key, "title": value["title"], "path": value["path"]}
            for key, value in DOCS.items()
        ]
    }


@app.get("/api/docs/{key}")
def doc_view(key: str) -> dict[str, Any]:
    if key not in DOCS:
        raise HTTPException(status_code=404, detail="未知文件")
    raw = _read_text(DOCS[key]["path"])
    html = markdown.markdown(
        raw,
        extensions=["tables", "fenced_code", "sane_lists", "toc"],
        output_format="html5",
    )
    return {"key": key, "title": DOCS[key]["title"], "path": DOCS[key]["path"], "raw": raw, "html": html}


@app.get("/api/runs")
def runs(limit: int = 12) -> dict[str, Any]:
    return {
        "items": manager.list_recent(limit=max(1, min(limit, 50))),
        "active": manager.active(),
    }


@app.get("/api/runs/{job_id}")
def run_detail(job_id: str) -> dict[str, Any]:
    job = manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="找不到這次執行")
    return job.snapshot(include_output=True)


@app.post("/api/history/update", status_code=202)
def start_history_update(limit: int = 55) -> dict[str, Any]:
    """啟動白名單的完整宇宙更新；limit=100000 代表全部待更新。"""
    if limit < 1 or limit > 100000:
        raise HTTPException(status_code=400, detail="limit 必須介於 1–100000")
    spec = ACTIONS["history_update"]
    command = [*spec.command[:-1], str(limit)]
    try:
        job = manager.start(spec, command=command)
    except JobBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return job.snapshot()


@app.post("/api/runs", status_code=202)
def start_run(payload: RunRequest) -> dict[str, Any]:
    cfg = _load_config_or_500()
    spec = ACTIONS.get(payload.action)
    if spec is None:
        raise HTTPException(status_code=404, detail="未知動作")
    data = data_status()
    pending = pending_config_paths(cfg)
    latest = manager.latest_by_action()
    available = {
        item["key"]: item for item in _action_payloads(cfg, data, pending, latest)
    }[spec.key]
    if not available["available"]:
        raise HTTPException(status_code=409, detail=available["reason"] or "此動作目前不可執行")
    try:
        job = manager.start(spec)
    except JobBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return job.snapshot()


def run() -> None:
    """啟動控制台（僅限 loopback）。"""
    cfg = load_config()
    host = str(cfg.get("web.host", "127.0.0.1"))
    port = int(cfg.get("web.port", 8787))
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit(
            "控制台只允許綁定 loopback（127.0.0.1／localhost）；"
            "需要遠端存取請使用 SSH tunnel。"
        )
    auth: AdminAuth = app.state.auth
    redirect = urllib.parse.urlsplit(auth.redirect_uri)
    if auth.configured and (redirect.hostname != host or redirect.port != port):
        raise SystemExit(
            "auth.google.redirect_uri 必須與 web.host／web.port 完全一致"
            f"（目前為 {auth.redirect_uri}，預期 http://{host}:{port}/auth/callback）；"
            "否則 Google callback 與 session cookie 會失效。"
        )
    print(f"量化智研 Quant Intelligence → http://{host}:{port}")
    print(
        "Google OAuth："
        + ("已設定" if auth.configured else "未設定（只會顯示登入設定頁，不提供資料）")
    )
    print(f"管理者 allowlist：{len(auth.admin_emails)} 個帳號；session 持久化於 {auth.session_store}")
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    run()
