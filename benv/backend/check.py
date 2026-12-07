"""依赖自检：Python / Node / @playwright/mcp / Chrome / 注册状态。

只做检查，不做安装；安装命令放在 hint 里交给调用方（智能体或人）。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import MCP_VERSION, find_home

MIN_PYTHON = (3, 10)
MIN_NODE = 20

# pythonw 这类没有控制台的启动方式下，子进程默认会弹一个控制台窗口；统一隐藏掉
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


@dataclass
class Result:
    name: str
    ok: bool
    current: str
    required: str
    hint: str = ""


def _run(cmd: list[str], timeout: int = 20) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            creationflags=CREATE_NO_WINDOW,
        )
        return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return -1, "", str(exc)


def find_node() -> Path | None:
    exe = shutil.which("node")
    return Path(exe) if exe else None


def _global_roots() -> list[Path]:
    roots: list[Path] = []

    def push(p: Path | None) -> None:
        if p and p not in roots:
            roots.append(p)

    node = find_node()
    if node:
        push(node.parent / "node_modules")
    appdata = os.environ.get("APPDATA")
    if appdata:
        push(Path(appdata) / "npm" / "node_modules")
    npm = shutil.which("npm")
    if npm:
        code, out, _ = _run([npm, "root", "-g"])
        if code == 0 and out:
            push(Path(out))
    return roots


def find_mcp_cli() -> Path | None:
    for root in _global_roots():
        candidate = root / "@playwright" / "mcp" / "cli.js"
        if candidate.exists():
            return candidate
    return None


def mcp_package_dir() -> Path | None:
    cli = find_mcp_cli()
    return cli.parent if cli else None


def mcp_version_of(pkg_dir: Path | None) -> str | None:
    if not pkg_dir:
        return None
    manifest = pkg_dir / "package.json"
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return str(data.get("version") or "") or None


def find_chrome() -> Path | None:
    candidates = [
        Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


# ---------------------------------------------------------------- 检查项

def check_python() -> Result:
    info = sys.version_info
    current = f"{info.major}.{info.minor}.{info.micro}"
    ok = (info.major, info.minor) >= MIN_PYTHON
    return Result(
        name="Python",
        ok=ok,
        current=current,
        required=f">= {MIN_PYTHON[0]}.{MIN_PYTHON[1]}",
        hint="" if ok else "安装 Python 3.10+：https://www.python.org/downloads/",
    )


def check_node() -> Result:
    node = find_node()
    if not node:
        return Result(
            name="Node",
            ok=False,
            current="未安装",
            required=f">= {MIN_NODE}",
            hint="winget install OpenJS.NodeJS.LTS",
        )
    code, out, err = _run([str(node), "--version"], timeout=15)
    raw = out or err
    version = raw.lstrip("v").split(".")[0] if raw else ""
    try:
        major = int(version)
    except ValueError:
        major = 0
    ok = code == 0 and major >= MIN_NODE
    return Result(
        name="Node",
        ok=ok,
        current=raw or f"无法执行 {node}",
        required=f">= {MIN_NODE}",
        hint="" if ok else "升级 Node：winget install OpenJS.NodeJS.LTS",
    )


def check_mcp(required: str = MCP_VERSION) -> Result:
    cli = find_mcp_cli()
    if not cli:
        return Result(
            name="@playwright/mcp",
            ok=False,
            current="未安装",
            required=required,
            hint=f"npm i -g @playwright/mcp@{required}",
        )
    version = mcp_version_of(cli.parent) or "未知"
    ok = version == required
    return Result(
        name="@playwright/mcp",
        ok=ok,
        current=f"{version}（{cli}）",
        required=required,
        hint="" if ok else f"npm i -g @playwright/mcp@{required}",
    )


def check_chrome() -> Result:
    chrome = find_chrome()
    return Result(
        name="Chrome",
        ok=chrome is not None,
        current=str(chrome) if chrome else "未安装",
        required="系统已安装",
        hint="" if chrome else "安装 Chrome：https://www.google.com/chrome/",
    )


def check_registry() -> Result:
    home = find_home()
    if not home:
        return Result(
            name="注册",
            ok=False,
            current="未注册",
            required="已注册",
            hint="python -m benv init --home <数据目录>",
        )
    if not (home / "config.json").exists():
        return Result(
            name="注册",
            ok=False,
            current=f"{home} 缺少 config.json",
            required="已注册",
            hint=f"python -m benv init --home {home}",
        )
    return Result(name="注册", ok=True, current=str(home), required="已注册")


def run_all(mcp_version: str | None = None) -> list[Result]:
    required = mcp_version or MCP_VERSION
    return [check_python(), check_node(), check_mcp(required), check_chrome(), check_registry()]


def all_ok(results: list[Result]) -> bool:
    return all(r.ok for r in results)
