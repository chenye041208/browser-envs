"""子进程：按实例拉起 @playwright/mcp，负责端口分配、就绪判定、停止。

一个实例 = 一个子进程 = 一个 Chrome profile。
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .config import Config

READY_TIMEOUT = 25.0
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


class ChildError(RuntimeError):
    """子进程拉不起来。"""


class Child:
    def __init__(self, instance_id: str, port: int, proc: asyncio.subprocess.Process) -> None:
        self.instance_id = instance_id
        self.port = port
        self.proc = proc
        self.started_at = time.time()
        self.last_used = time.time()
        self.in_flight = 0

    @property
    def alive(self) -> bool:
        return self.proc.returncode is None

    def touch(self) -> None:
        self.last_used = time.time()

    def snapshot(self) -> dict:
        return {
            "instanceId": self.instance_id,
            "pid": self.proc.pid,
            "port": self.port,
            "running": self.alive,
            "inFlight": self.in_flight,
            "startedAt": _iso(self.started_at),
            "lastUsed": _iso(self.last_used),
        }


def _iso(ts: float) -> str:
    from datetime import datetime

    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


class ChildManager:
    def __init__(self, config: Config, node: Path, mcp_cli: Path) -> None:
        self.config = config
        self.node = node
        self.mcp_cli = mcp_cli
        self._children: dict[str, Child] = {}
        self._reserved: set[int] = set()
        self._locks: dict[str, asyncio.Lock] = {}

    # ------------------------------------------------------------ 查询

    def get(self, instance_id: str) -> Child | None:
        child = self._children.get(instance_id)
        return child if child and child.alive else None

    def snapshot(self) -> dict[str, dict]:
        return {iid: c.snapshot() for iid, c in self._children.items()}

    # ------------------------------------------------------------ 启停

    async def ensure(self, instance_id: str, profile: Path) -> Child:
        existing = self.get(instance_id)
        if existing:
            existing.touch()
            return existing

        lock = self._locks.setdefault(instance_id, asyncio.Lock())
        async with lock:
            existing = self.get(instance_id)
            if existing:
                existing.touch()
                return existing
            child = await self._start(instance_id, profile)
            self._children[instance_id] = child
            return child

    async def _pick_port(self) -> int:
        start = self.config.internal_port_start
        end = self.config.internal_port_end
        used = {c.port for c in self._children.values()}
        for port in range(start, end + 1):
            if port in used or port in self._reserved:
                continue
            # 先占位再异步探测，避免并发时两个实例选中同一端口
            self._reserved.add(port)
            if await _port_open(port):
                self._reserved.discard(port)
                continue
            return port
        raise ChildError(f"内部端口段 {start}-{end} 已用完")

    async def _start(self, instance_id: str, profile: Path) -> Child:
        port = await self._pick_port()
        try:
            log_dir = self.config.logs_dir / instance_id
            log_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            out_path = log_dir / f"{stamp}.out.log"
            err_path = log_dir / f"{stamp}.err.log"

            # 快照等产物落在数据目录里，不污染启动时的工作目录
            output_dir = self.config.home / "output" / instance_id
            output_dir.mkdir(parents=True, exist_ok=True)

            # 浏览器空闲多久自动关闭：关掉后实例不会被别的客户端占着，
            # 下次工具调用会自动重开，登录态在 profile 里不受影响
            browser_idle_ms = int(max(0.0, self.config.browser_idle_minutes) * 60000)

            profile.mkdir(parents=True, exist_ok=True)
            with out_path.open("ab") as out, err_path.open("ab") as err:
                proc = await asyncio.create_subprocess_exec(
                    str(self.node),
                    str(self.mcp_cli),
                    "--port", str(port),
                    "--host", "127.0.0.1",
                    "--browser", self.config.browser,
                    "--user-data-dir", str(profile),
                    "--output-dir", str(output_dir),
                    "--idle-timeout", str(browser_idle_ms),
                    # 不加 --shared-browser-context：一个实例同一时间只服务一条在用会话。
                    # 第二个客户端真正操作浏览器时会收到 "Browser is already in use"，
                    # 要等前一个停掉实例或空闲回收后才轮得到它。
                    stdout=out,
                    stderr=err,
                    creationflags=CREATE_NO_WINDOW,
                )

            self._write_state(instance_id, proc.pid, port)
            self._reserved.discard(port)

            ready = await self._wait_ready(proc, port)
            if not ready:
                await self._kill(proc)
                raise ChildError(
                    f"[{instance_id}] 子进程未就绪，日志 {log_dir}"
                )

            child = Child(instance_id, port, proc)
            self._children[instance_id] = child
            return child
        except BaseException:
            self._reserved.discard(port)
            raise

    async def _wait_ready(self, proc: asyncio.subprocess.Process, port: int) -> bool:
        deadline = time.monotonic() + READY_TIMEOUT
        while time.monotonic() < deadline:
            if proc.returncode is not None:
                return False
            if await _port_open(port):
                return True
            await asyncio.sleep(0.1)
        return False

    async def stop(self, instance_id: str) -> bool:
        child = self._children.pop(instance_id, None)
        if not child:
            return False
        await self._kill(child.proc)
        self._clear_state(instance_id)
        return True

    async def stop_all(self) -> None:
        for instance_id in list(self._children):
            await self.stop(instance_id)

    async def reap_idle(self) -> int:
        """回收长时间没有请求的子进程。"""
        if self.config.idle_minutes <= 0:
            return 0
        cutoff = time.time() - self.config.idle_minutes * 60
        reaped = 0
        for instance_id, child in list(self._children.items()):
            if child.in_flight > 0 or child.last_used >= cutoff:
                continue
            await self.stop(instance_id)
            reaped += 1
        return reaped

    async def _kill(self, proc: asyncio.subprocess.Process) -> None:
        if proc.returncode is not None:
            return
        if sys.platform == "win32":
            await asyncio.to_thread(
                subprocess.run,
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                creationflags=CREATE_NO_WINDOW,
            )
        else:
            proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=10)
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except ProcessLookupError:
                pass

    # ------------------------------------------------------------ 状态文件

    def _write_state(self, instance_id: str, pid: int, port: int) -> None:
        self.config.children_dir.mkdir(parents=True, exist_ok=True)
        payload = {"instanceId": instance_id, "pid": pid, "port": port}
        (self.config.children_dir / f"{instance_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    def _clear_state(self, instance_id: str) -> None:
        try:
            (self.config.children_dir / f"{instance_id}.json").unlink()
        except OSError:
            pass

    def clean_stale(self) -> None:
        """清掉上次异常退出留下的子进程。"""
        if not self.config.children_dir.exists():
            return
        for path in self.config.children_dir.glob("*.json"):
            try:
                meta = json.loads(path.read_text(encoding="utf-8"))
                pid = int(meta.get("pid", 0))
            except (OSError, ValueError, json.JSONDecodeError):
                pid = 0
            if pid:
                _kill_pid(pid)
            try:
                path.unlink()
            except OSError:
                pass


def _kill_pid(pid: int) -> None:
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
        )
    else:
        try:
            os.kill(pid, 15)
        except OSError:
            pass


async def _port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.3) -> bool:
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )
    except (OSError, asyncio.TimeoutError):
        return False
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass
    return True
