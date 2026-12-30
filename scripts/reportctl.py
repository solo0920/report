#!/usr/bin/env python3
"""本機研究控制台與 Demo 的狀態／生命週期 CLI（schema 1.0）。

`reportctl` 是 menu bar app、Shell 腳本與人工操作共用的唯一入口。輸出欄位刻意
維持穩定，讓原生 macOS menu bar app 可以只依賴 `--json` 介面。

設計原則：
- 只使用 Python 標準函式庫；若 `.venv` 不在，仍可用系統 Python 讀取狀態。
- 不讀取 `.env` 的值；只檢查 LaunchAgent 是否存在與是否被停用。
- 不持有 web process；start／stop／restart 一律委派 `up.sh`／`down.sh`／
  `restart.sh`，避免 CLI 與既有腳本各自 spawn／kill。
- 狀態的 `phase` 代表「結果能不能用」，不是程式有沒有啟動：
  `healthy`、`starting`、`unhealthy`、`stopped`。

指令：
    reportctl status --json
    reportctl start web|demo [--json] [--wait|--no-wait]
    reportctl stop web|demo [--json]
    reportctl restart web|demo [--json] [--wait|--no-wait]
    reportctl logs --service web|demo --tail 200
    reportctl login web on|off [--json]
    reportctl diagnostics --json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
ROOT = Path(__file__).resolve().parents[1]
RUN_DIR = ROOT / ".run"
DOMAIN = f"gui/{os.getuid()}"
MENUBAR_LABEL = "com.report.menubar"
WEB_LOGIN_LABEL = "com.report.web"
MENUBAR_PLIST = Path.home() / "Library" / "LaunchAgents" / f"{MENUBAR_LABEL}.plist"
WEB_LOGIN_PLIST = Path.home() / "Library" / "LaunchAgents" / f"{WEB_LOGIN_LABEL}.plist"
MENUBAR_LOG = Path.home() / "Library" / "Logs" / "report-menubar.log"
WEB_LOG = RUN_DIR / "console.log"
DEMO_LOG = RUN_DIR / "demo.log"
WEB_PID = RUN_DIR / "console.pid"
DEMO_PID = RUN_DIR / "demo.pid"
LSOF = shutil.which("lsof") or "/usr/sbin/lsof"
LANG_MARKERS = {"web": "src.web.app", "demo": "src.web.demo_app"}
STARTUP_WINDOW_SECONDS = {"web": 120, "demo": 240}
DATA_STALE_HOURS = 48.0
DATA_FILES = (
    "daily_prices.parquet",
    "monthly_revenue.parquet",
    "institutional_flows.parquet",
    "daily_valuation.parquet",
    "security_master.parquet",
)
NOISE_MARKERS = (
    "timeout graceful shutdown exceeded",
    "Cancel ",
    "Shutting down",
    "Waiting for connections to close",
    "Application shutdown complete",
    "Finished server process",
    "Traceback (most recent call last)",
)


class ControlError(RuntimeError):
    """CLI 可預期的操作錯誤。"""


def _run(
    command: list[str],
    *,
    timeout: float = 3.0,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """執行外部指令；失敗時回傳 returncode 127，不向外拋例外。"""
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
            cwd=ROOT,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(command, 127, "", str(exc))


def _http_json(url: str, timeout: float = 1.5) -> tuple[int, Any]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
            try:
                return int(response.status), json.loads(body)
            except json.JSONDecodeError:
                return int(response.status), None
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            return int(exc.code), json.loads(body)
        except json.JSONDecodeError:
            return int(exc.code), None
    except (urllib.error.URLError, OSError, ValueError):
        return 0, None


_REDACTIONS = (
    (
        re.compile(
            r"(?i)\b(token|password|passwd|secret|client_secret|api[_-]?key|cookie)"
            r"\s*[=:]\s*\S+"
        ),
        r"\1=<redacted>",
    ),
    (re.compile(r"postgresql(?:\+\w+)?://[^\s\"']+"), "<redacted-database-url>"),
    (
        re.compile(r"(?i)(authorization|x-api-key|set-cookie)\s*:\s*\S+"),
        r"\1: <redacted>",
    ),
    (re.compile(r"ya29\.[A-Za-z0-9._-]+"), "<redacted-google-token>"),
)


def _redact(text: str | None) -> str | None:
    """移除日誌中可能出現的憑證；diagnostics 絕不輸出 `.env` 值。"""
    if not text:
        return text
    value = str(text)
    for pattern, replacement in _REDACTIONS:
        value = pattern.sub(replacement, value)
    return value


def _load_yaml(path: Path) -> dict[str, Any]:
    """讀取 YAML；沒有 PyYAML 時以最小解析器取得連接埠。"""
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError:
        return {}
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _section_port(path: Path, section: str, default: int) -> int:
    """讀取 `section.port`；PyYAML 不可用時仍可解析兩層 YAML。"""
    payload = _load_yaml(path)
    if payload:
        node = payload.get(section)
        if isinstance(node, dict):
            try:
                return int(node.get("port", default))
            except (TypeError, ValueError):
                return default
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return default
    in_section = False
    for line in lines:
        if line.startswith(f"{section}:"):
            in_section = True
            continue
        if in_section:
            if line and not line[0].isspace():
                break
            match = re.match(r"\s+port:\s*(\d+)", line)
            if match:
                return int(match.group(1))
    return default


def _ports() -> tuple[int, int]:
    web = _section_port(ROOT / "config" / "main.yaml", "web", 8787)
    demo = _section_port(ROOT / "config" / "demo.yaml", "demo", 8788)
    return web, demo


def _launchctl_status(label: str) -> dict[str, Any] | None:
    result = _run(["/bin/launchctl", "print", f"{DOMAIN}/{label}"], timeout=2)
    if result.returncode != 0:
        return None
    text = result.stdout or ""

    def field(pattern: str) -> str | None:
        match = re.search(pattern, text, re.MULTILINE)
        return match.group(1).strip() if match else None

    state = field(r"^\s*state = (.+)$")
    pid_text = field(r"^\s*pid = (\d+)$")
    exit_text = field(r"^\s*last exit code = (.+)$")
    runs_text = field(r"^\s*runs = (\d+)$")
    return {
        "state": state or "unknown",
        "pid": int(pid_text) if pid_text else None,
        "last_exit_code": (
            int(exit_text)
            if exit_text and re.fullmatch(r"-?\d+", exit_text)
            else None
        ),
        "runs": int(runs_text) if runs_text else None,
    }


def _launchctl_disabled(label: str) -> bool:
    result = _run(["/bin/launchctl", "print-disabled", DOMAIN], timeout=2)
    if result.returncode != 0:
        return False
    return (
        re.search(rf'"{re.escape(label)}"\s*=>\s*disabled', result.stdout or "")
        is not None
    )


def _listener_pid(port: int) -> int | None:
    result = _run([LSOF, "-nP", f"-tiTCP:{port}", "-sTCP:LISTEN"], timeout=2)
    if result.returncode != 0:
        return None
    for line in (result.stdout or "").splitlines():
        line = line.strip()
        if line.isdigit():
            return int(line)
    return None


def _read_pid(path: Path) -> int | None:
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return int(text) if text.isdigit() else None


def _process_command(pid: int) -> str:
    result = _run(["/bin/ps", "-p", str(pid), "-o", "command="], timeout=2)
    return (result.stdout or "").strip() if result.returncode == 0 else ""


def _is_our_process(pid: int | None, marker: str) -> bool:
    if pid is None or pid <= 0:
        return False
    return marker in _process_command(pid)


def _process_uptime(pid: int | None) -> str | None:
    if pid is None:
        return None
    result = _run(["/bin/ps", "-o", "etime=", "-p", str(pid)], timeout=2)
    text = (result.stdout or "").strip()
    return text or None


def _uptime_seconds(value: str | None) -> int | None:
    if not value:
        return None
    text = str(value).strip()
    days = 0
    if "-" in text:
        day_text, _, text = text.partition("-")
        try:
            days = int(day_text)
        except ValueError:
            return None
    parts = text.split(":")
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return None
    if len(numbers) == 2:
        hours, minutes, seconds = 0, numbers[0], numbers[1]
    elif len(numbers) == 3:
        hours, minutes, seconds = numbers
    else:
        return None
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def _phase_for(
    *,
    healthy: bool,
    running: bool,
    uptime_seconds: int | None,
    startup_window: int,
) -> str:
    """回傳服務 phase；啟動窗口內尚未通過健康檢查時標為 `starting`。"""
    if healthy:
        return "healthy"
    if not running:
        return "stopped"
    if uptime_seconds is None or uptime_seconds < startup_window:
        return "starting"
    return "unhealthy"


def _health_web(port: int) -> tuple[bool, str | None]:
    code, payload = _http_json(
        f"http://127.0.0.1:{port}/api/auth/me", timeout=1.5
    )
    if (
        code == 200
        and isinstance(payload, dict)
        and "authenticated" in payload
    ):
        detail = "signed in" if payload.get("authenticated") else "login required"
        return True, detail
    if code:
        return False, f"HTTP {code}"
    return False, "health check failed"


def _health_demo(port: int) -> tuple[bool, str | None]:
    code, payload = _http_json(f"http://127.0.0.1:{port}/api/meta", timeout=1.5)
    if code == 200 and isinstance(payload, dict) and payload.get("version"):
        return True, str(payload.get("version"))
    if code:
        return False, f"HTTP {code}"
    return False, "health check failed"


def _service_status(
    *,
    name: str,
    port: int,
    pid_path: Path,
    health: tuple[bool, str | None],
    startup_window: int,
    log_path: Path,
) -> dict[str, Any]:
    marker = LANG_MARKERS[name]
    healthy, detail = health
    pid = _read_pid(pid_path)
    if not _is_our_process(pid, marker):
        pid = None
    listener = _listener_pid(port)
    owns_listener = _is_our_process(listener, marker)
    if pid is None and owns_listener:
        pid = listener
    running = pid is not None
    uptime = _process_uptime(pid)
    uptime_seconds = _uptime_seconds(uptime)
    phase = _phase_for(
        healthy=healthy,
        running=running,
        uptime_seconds=uptime_seconds,
        startup_window=startup_window,
    )
    if listener is not None and not owns_listener and not healthy:
        phase = "unhealthy"
        detail = f"port occupied by pid {listener}"
    return {
        "state": "running" if running else ("port-conflict" if listener else "stopped"),
        "phase": phase,
        "port": port,
        "pid": pid,
        "uptime": uptime,
        "uptime_seconds": uptime_seconds,
        "healthy": healthy,
        "health_detail": detail,
        "log_file": str(log_path),
    }


def _web_status(port: int) -> dict[str, Any]:
    status = _service_status(
        name="web",
        port=port,
        pid_path=WEB_PID,
        health=_health_web(port),
        startup_window=STARTUP_WINDOW_SECONDS["web"],
        log_path=WEB_LOG,
    )
    launchd = _launchctl_status(WEB_LOGIN_LABEL)
    status.update(
        {
            "installed": WEB_LOGIN_PLIST.exists(),
            "loaded": launchd is not None,
            "mode": "login-agent" if WEB_LOGIN_PLIST.exists() else "script",
            "login_enabled": WEB_LOGIN_PLIST.exists()
            and not _launchctl_disabled(WEB_LOGIN_LABEL),
            "last_exit_code": launchd.get("last_exit_code") if launchd else None,
            "runs": launchd.get("runs") if launchd else None,
        }
    )
    return status


def _demo_status(port: int) -> dict[str, Any]:
    status = _service_status(
        name="demo",
        port=port,
        pid_path=DEMO_PID,
        health=_health_demo(port),
        startup_window=STARTUP_WINDOW_SECONDS["demo"],
        log_path=DEMO_LOG,
    )
    status.update(
        {
            "installed": True,
            "loaded": False,
            "mode": "script",
            "login_enabled": None,
            "last_exit_code": None,
            "runs": None,
        }
    )
    return status


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _tail_lines(path: Path, max_bytes: int = 96 * 1024) -> list[str]:
    try:
        with path.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - max_bytes))
            data = handle.read()
        return data.decode("utf-8", "replace").splitlines()
    except OSError:
        return []


def _last_error() -> tuple[str | None, str | None]:
    """從 web／demo 日誌找最近一筆錯誤；回傳 (service, message)。"""
    for name, path in (("web", WEB_LOG), ("demo", DEMO_LOG)):
        lines = _tail_lines(path)
        for line in reversed(lines):
            if any(marker in line for marker in NOISE_MARKERS):
                continue
            if re.search(r"\b(ERROR|CRITICAL|FATAL|Exception|Error:)\b", line):
                return name, _redact(line.strip()[:300])
    return None, None


def _pipeline_status() -> dict[str, Any]:
    current_path = RUN_DIR / "executions" / "current.json"
    payload: dict[str, Any] = {}
    if current_path.is_file():
        try:
            loaded = json.loads(current_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = {}
        if isinstance(loaded, dict):
            payload = loaded
    if not payload:
        index_path = RUN_DIR / "executions" / "index.jsonl"
        lines = _tail_lines(index_path, max_bytes=512 * 1024)
        for line in reversed(lines):
            try:
                candidate = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(candidate, dict):
                payload = candidate
                break
    run_id = payload.get("run_id")
    if run_id:
        run_path = RUN_DIR / "executions" / str(run_id) / "run.json"
        try:
            run_payload = json.loads(run_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            run_payload = None
        if isinstance(run_payload, dict):
            # current.json 只保留執行中的精簡欄位；run.json 有 ended_at 等完整欄位。
            merged = dict(run_payload)
            merged.update(payload)
            payload = merged
    status = str(payload.get("status") or "none")
    now = datetime.now(UTC)
    age_seconds: int | None = None
    reference = payload.get("ended_at") or payload.get("started_at")
    parsed = _parse_timestamp(reference)
    if parsed is not None:
        age_seconds = max(0, int((now - parsed).total_seconds()))
    phase = {
        "running": "processing",
        "succeeded": "healthy",
        "failed": "failed",
    }.get(status, "idle")
    return {
        "state": status,
        "phase": phase,
        "pipeline": payload.get("pipeline"),
        "status": status if payload else None,
        "run_id": payload.get("run_id"),
        "current_step": payload.get("current_step"),
        "started_at": payload.get("started_at"),
        "ended_at": payload.get("ended_at"),
        "age_seconds": age_seconds,
        "recent_failures": _recent_failures(),
    }


def _recent_failures() -> int:
    path = RUN_DIR / "executions" / "index.jsonl"
    lines = _tail_lines(path, max_bytes=1024 * 1024)
    cutoff = datetime.now(UTC).timestamp() - 24 * 3600
    failures = 0
    for line in reversed(lines[-500:]):
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict) or payload.get("status") != "failed":
            continue
        parsed = _parse_timestamp(payload.get("ended_at") or payload.get("started_at"))
        if parsed is not None and parsed.timestamp() >= cutoff:
            failures += 1
    return failures


def _data_status() -> dict[str, Any]:
    clean = ROOT / "data" / "clean_full"
    missing: list[str] = []
    newest: float | None = None
    for name in DATA_FILES:
        path = clean / name
        if not path.is_file():
            missing.append(name)
            continue
        try:
            modified = path.stat().st_mtime
        except OSError:
            missing.append(name)
            continue
        newest = modified if newest is None else max(newest, modified)
    if newest is None:
        return {
            "state": "missing",
            "phase": "missing",
            "last_modified": None,
            "age_hours": None,
            "stale": True,
            "stale_after_hours": DATA_STALE_HOURS,
            "files_present": 0,
            "files_total": len(DATA_FILES),
            "missing": missing,
        }
    last_modified = datetime.fromtimestamp(newest, tz=UTC)
    age_hours = max(
        0.0,
        (datetime.now(UTC) - last_modified).total_seconds() / 3600.0,
    )
    stale = age_hours > DATA_STALE_HOURS
    return {
        "state": "ready" if not missing else "partial",
        "phase": "stale" if stale else ("healthy" if not missing else "unhealthy"),
        "last_modified": last_modified.isoformat(timespec="seconds"),
        "age_hours": round(age_hours, 2),
        "stale": stale,
        "stale_after_hours": DATA_STALE_HOURS,
        "files_present": len(DATA_FILES) - len(missing),
        "files_total": len(DATA_FILES),
        "missing": missing,
    }


def _demo_config() -> dict[str, Any]:
    payload = _load_yaml(ROOT / "config" / "demo.yaml")
    demo = payload.get("demo", payload)
    return demo if isinstance(demo, dict) else {}


def _bundle_status() -> dict[str, Any]:
    config = _demo_config()
    version = str(config.get("bundle_version", "pilot_v1_method"))
    root = Path(str(config.get("bundle_root", "reports/demo")))
    path = (ROOT / root / version) if not root.is_absolute() else (root / version)
    manifest_path = path / "MANIFEST.json"
    manifest: dict[str, Any] = {}
    error: str | None = None
    if not manifest_path.is_file():
        error = "MANIFEST.json 不存在"
    else:
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = loaded if isinstance(loaded, dict) else {}
        except (OSError, json.JSONDecodeError) as exc:
            error = f"MANIFEST.json 讀取失敗：{exc}"
    files = manifest.get("files") if isinstance(manifest.get("files"), dict) else {}
    missing: list[str] = []
    corrupt: list[str] = []
    for name, expected in files.items():
        target = path / str(name)
        if not target.is_file():
            missing.append(str(name))
            continue
        try:
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
        except OSError:
            missing.append(str(name))
            continue
        if isinstance(expected, str) and digest != expected:
            corrupt.append(str(name))
    ready = bool(files) and not missing and not corrupt and error is None
    if error is None and not files:
        error = "MANIFEST.json 沒有檔案清單"
    if error is None and missing:
        error = f"缺少 {len(missing)} 個 bundle 檔案"
    if error is None and corrupt:
        error = f"{len(corrupt)} 個 bundle 檔案雜湊不符"
    return {
        "ready": ready,
        "version": version,
        "path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
        "files": int(manifest.get("n_files") or len(files)),
        "generated_at": manifest.get("generated_at"),
        "data_as_of": manifest.get("data_as_of"),
        "error": error,
    }


def collect_status() -> dict[str, Any]:
    """收集完整狀態；menu bar app 只讀這個 JSON。"""
    web_port, demo_port = _ports()
    web = _web_status(web_port)
    demo = _demo_status(demo_port)
    pipeline = _pipeline_status()
    data = _data_status()
    bundle = _bundle_status()

    if web["phase"] == "starting":
        overall = "starting"
    elif web["phase"] in {"unhealthy", "stopped"}:
        overall = "down"
    elif demo["phase"] == "starting":
        overall = "starting"
    elif (
        demo["phase"] == "unhealthy"
        or pipeline["state"] == "failed"
        or data["phase"] in {"stale", "missing"}
        or not bundle["ready"]
    ):
        overall = "degraded"
    else:
        overall = "ok"

    error_service, last_error = _last_error()
    return {
        "schema_version": SCHEMA_VERSION,
        "overall": overall,
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "web": web,
        "demo": demo,
        "pipeline": pipeline,
        "data": data,
        "bundle": bundle,
        "log_file": str(WEB_LOG),
        "last_error": last_error,
        "last_error_service": error_service,
    }


def _human_status(status: dict[str, Any]) -> str:
    web = status["web"]
    demo = status["demo"]
    pipeline = status["pipeline"]
    data = status["data"]

    def bits(service: dict[str, Any]) -> str:
        parts = [service.get("phase") or service.get("state") or "unknown"]
        if service.get("pid"):
            parts.append(f"pid {service['pid']}")
        if service.get("uptime"):
            parts.append(f"up {service['uptime']}")
        return " · ".join(parts)

    lines = [
        f"Report: {status['overall']}",
        f"Web: {bits(web)}",
        f"Demo: {bits(demo)}",
        f"Pipeline: {pipeline.get('pipeline') or '—'} · {pipeline.get('state') or 'none'}",
        f"Data: {data.get('phase')} · {data.get('files_present')}/{data.get('files_total')}",
        f"Bundle: {status['bundle'].get('version')} · ready={status['bundle'].get('ready')}",
        f"Checked: {status['checked_at']}",
    ]
    if status.get("last_error"):
        lines.append(
            f"Last error ({status.get('last_error_service')}): {status['last_error']}"
        )
    return "\n".join(lines)


def collect_diagnostics() -> dict[str, Any]:
    """狀態加上系統資訊；不輸出環境變數值或 `.env` 內容。"""
    web = _launchctl_status(WEB_LOGIN_LABEL)
    menubar = _launchctl_status(MENUBAR_LABEL)
    versions: dict[str, str | None] = {}
    for name, command in (
        ("python", [sys.executable, "--version"]),
        ("uv", ["uv", "--version"]),
        ("swiftc", ["swiftc", "--version"]),
        ("lsof", [LSOF, "-v"]),
    ):
        result = _run(command, timeout=3)
        output = (result.stdout or result.stderr or "").strip().splitlines()
        versions[name] = output[0] if output else None
    status = collect_status()
    return {
        **status,
        "system": {
            "platform": platform.platform(),
            "mac_ver": platform.mac_ver()[0],
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "paths": {
            "repo": str(ROOT),
            "web_log": str(WEB_LOG),
            "demo_log": str(DEMO_LOG),
            "menubar_log": str(MENUBAR_LOG),
            "web_pid": str(WEB_PID),
            "demo_pid": str(DEMO_PID),
            "menubar_plist": str(MENUBAR_PLIST),
            "web_login_plist": str(WEB_LOGIN_PLIST),
        },
        "environment": {
            "web_login_installed": WEB_LOGIN_PLIST.exists(),
            "demo_bundle_ready": status["bundle"]["ready"],
            "ports": {
                "web": status["web"]["port"],
                "demo": status["demo"]["port"],
            },
        },
        "launchd": {
            "menubar": _public_launchd(menubar),
            "web_login": _public_launchd(web),
            "menubar_disabled": _launchctl_disabled(MENUBAR_LABEL),
            "web_login_disabled": _launchctl_disabled(WEB_LOGIN_LABEL),
        },
        "versions": versions,
    }


def _public_launchd(value: dict[str, Any] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    return {
        "state": value.get("state"),
        "pid": value.get("pid"),
        "last_exit_code": value.get("last_exit_code"),
        "runs": value.get("runs"),
    }


def _wait_service(name: str, timeout: float) -> dict[str, Any] | None:
    web_port, demo_port = _ports()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = (
            _web_status(web_port) if name == "web" else _demo_status(demo_port)
        )
        if status["healthy"]:
            return status
        time.sleep(0.25)
    return None


def _run_script(name: str, timeout: float = 180.0) -> None:
    script = ROOT / name
    if not script.is_file():
        raise ControlError(f"找不到 {script}")
    result = _run(["/bin/bash", str(script)], timeout=timeout)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise ControlError(detail or f"{name} 失敗（exit {result.returncode}）")


def _start_web(wait: bool) -> dict[str, Any]:
    web_port, _ = _ports()
    before = _web_status(web_port)
    if before["healthy"]:
        return {"service": "web", "status": "already_running", "healthy": True}
    _run_script("up.sh")
    status = _wait_service("web", 90) if wait else None
    if status is None:
        return {
            "service": "web",
            "status": "timeout" if wait else "started",
            "healthy": False,
            "detail": "web 尚未通過健康檢查",
        }
    return {
        "service": "web",
        "status": "started",
        "healthy": True,
        "pid": status.get("pid"),
        "port": status.get("port"),
    }


def _stop_web() -> dict[str, Any]:
    _run_script("down.sh")
    return {"service": "web", "status": "stopped", "healthy": False}


def _restart_web(wait: bool) -> dict[str, Any]:
    _run_script("restart.sh")
    status = _wait_service("web", 90) if wait else None
    if status is None:
        return {
            "service": "web",
            "status": "timeout" if wait else "restarted",
            "healthy": False,
            "detail": "web 尚未通過健康檢查",
        }
    return {
        "service": "web",
        "status": "restarted",
        "healthy": True,
        "pid": status.get("pid"),
        "port": status.get("port"),
    }


def _python_executable() -> str:
    candidate = ROOT / ".venv" / "bin" / "python"
    if candidate.is_file():
        return str(candidate)
    return sys.executable


def _demo_environment() -> dict[str, str]:
    """Demo 只拿到執行所需的最小環境；不繼承 FinMind／Google 等金鑰。"""
    allowed = {
        "HOME",
        "LANG",
        "LC_ALL",
        "LOGNAME",
        "PATH",
        "SHELL",
        "TMPDIR",
        "USER",
    }
    environment = {key: value for key, value in os.environ.items() if key in allowed}
    environment.setdefault("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")
    return environment


def _start_demo(wait: bool) -> dict[str, Any]:
    _, demo_port = _ports()
    before = _demo_status(demo_port)
    if before["healthy"]:
        return {"service": "demo", "status": "already_running", "healthy": True}
    if before["state"] == "running":
        status = _wait_service("demo", 60) if wait else None
        if status is not None:
            return {
                "service": "demo",
                "status": "started",
                "healthy": True,
                "pid": status.get("pid"),
                "port": status.get("port"),
            }
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    log_handle = DEMO_LOG.open("ab")
    process = subprocess.Popen(  # noqa: S603 - 固定入口，參數不來自使用者
        [_python_executable(), "-m", "src.web.demo_app"],
        cwd=ROOT,
        env=_demo_environment(),
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    log_handle.close()
    DEMO_PID.write_text(str(process.pid), encoding="utf-8")
    status = _wait_service("demo", 90) if wait else None
    if status is None:
        return {
            "service": "demo",
            "status": "timeout" if wait else "started",
            "healthy": False,
            "pid": process.pid,
            "detail": "demo 尚未通過健康檢查",
        }
    return {
        "service": "demo",
        "status": "started",
        "healthy": True,
        "pid": status.get("pid"),
        "port": status.get("port"),
    }


def _stop_demo() -> dict[str, Any]:
    _, demo_port = _ports()
    status = _demo_status(demo_port)
    pid = status.get("pid")
    if pid is None:
        DEMO_PID.unlink(missing_ok=True)
        return {"service": "demo", "status": "already_stopped", "healthy": False}
    try:
        os.kill(int(pid), 15)
    except OSError as exc:
        raise ControlError(f"無法停止 demo pid {pid}：{exc}") from exc
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if not _is_our_process(int(pid), LANG_MARKERS["demo"]):
            break
        time.sleep(0.25)
    if _is_our_process(int(pid), LANG_MARKERS["demo"]):
        try:
            os.kill(int(pid), 9)
        except OSError:
            pass
    DEMO_PID.unlink(missing_ok=True)
    return {"service": "demo", "status": "stopped", "healthy": False}


def _restart_demo(wait: bool) -> dict[str, Any]:
    _stop_demo()
    return _start_demo(wait=wait)


def _set_login_enabled(enabled: bool) -> dict[str, Any]:
    if not WEB_LOGIN_PLIST.is_file():
        return {
            "status": "failed",
            "enabled": False,
            "detail": "找不到 com.report.web LaunchAgent；請先執行 deploy_report_menubar_macos.sh",
        }
    result = _run(
        ["/bin/launchctl", "enable" if enabled else "disable", f"{DOMAIN}/{WEB_LOGIN_LABEL}"],
        timeout=5,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        return {
            "status": "failed",
            "enabled": not enabled,
            "detail": detail or "launchctl 失敗",
        }
    return {
        "status": "enabled" if enabled else "disabled",
        "enabled": enabled,
        "label": WEB_LOGIN_LABEL,
    }


def _command_status(args: argparse.Namespace) -> int:
    status = collect_status()
    if args.json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
    else:
        print(_human_status(status))
    return 0


def _command_diagnostics(args: argparse.Namespace) -> int:
    diagnostics = collect_diagnostics()
    if args.json:
        print(json.dumps(diagnostics, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(diagnostics, ensure_ascii=False, indent=2))
    return 0


def _command_logs(args: argparse.Namespace) -> int:
    path = WEB_LOG if args.service == "web" else DEMO_LOG
    lines = _tail_lines(path)
    if not lines:
        print(f"（沒有日誌：{path}）", file=sys.stderr)
        return 1
    tail = lines[-max(1, int(args.tail)) :]
    print(_redact("\n".join(tail)))
    return 0


def _command_login(args: argparse.Namespace) -> int:
    result = _set_login_enabled(args.state == "on")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result.get("status", "unknown"))
        if result.get("detail"):
            print(result["detail"], file=sys.stderr)
    return 0 if result.get("status") != "failed" else 1


def _command_action(action: str, args: argparse.Namespace) -> int:
    target = args.target
    if action == "start":
        result = _start_web(args.wait) if target == "web" else _start_demo(args.wait)
    elif action == "stop":
        result = _stop_web() if target == "web" else _stop_demo()
    else:
        result = _restart_web(args.wait) if target == "web" else _restart_demo(args.wait)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result.get("status", "unknown"))
        if result.get("detail"):
            print(result["detail"], file=sys.stderr)
    return 0 if result.get("status") != "failed" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Report 研究控制台狀態與生命週期控制。"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    status_parser = subparsers.add_parser("status", help="顯示系統狀態")
    status_parser.add_argument("--json", action="store_true", help="JSON 輸出")
    status_parser.set_defaults(handler=_command_status)

    for action in ("start", "stop", "restart"):
        action_parser = subparsers.add_parser(action, help=f"{action} 服務")
        action_parser.add_argument(
            "target",
            nargs="?",
            default="web",
            choices=["web", "demo"],
            help="服務：web（預設）或 demo",
        )
        action_parser.add_argument("--json", action="store_true", help="JSON 輸出")
        action_parser.add_argument(
            "--wait",
            dest="wait",
            action="store_true",
            default=True,
            help="等待健康檢查（預設）",
        )
        action_parser.add_argument(
            "--no-wait",
            dest="wait",
            action="store_false",
            help="送出後立即返回",
        )
        action_parser.set_defaults(
            handler=lambda args, action=action: _command_action(action, args)
        )

    logs_parser = subparsers.add_parser("logs", help="輸出服務日誌")
    logs_parser.add_argument(
        "--service",
        choices=["web", "demo"],
        default="web",
        help="要讀取的日誌",
    )
    logs_parser.add_argument("--tail", type=int, default=200, help="最後 N 行")
    logs_parser.set_defaults(handler=_command_logs)

    login_parser = subparsers.add_parser("login", help="設定登入時是否啟動 web")
    login_parser.add_argument("target", choices=["web"])
    login_parser.add_argument("state", choices=["on", "off"])
    login_parser.add_argument("--json", action="store_true", help="JSON 輸出")
    login_parser.set_defaults(handler=_command_login)

    diagnostics_parser = subparsers.add_parser(
        "diagnostics", help="輸出已去識別化的診斷資訊"
    )
    diagnostics_parser.add_argument("--json", action="store_true", help="JSON 輸出")
    diagnostics_parser.set_defaults(handler=_command_diagnostics)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except KeyboardInterrupt:
        return 130
    except ControlError as exc:
        print(f"reportctl: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover - defensive CLI boundary
        print(f"reportctl: {exc.__class__.__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
