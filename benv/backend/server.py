"""固定端口服务：管理页、管理接口、实例转发。

路由：
    /                        管理页
    /css/<文件>、/js/<文件>   管理页样式与脚本（只认这两个目录与对应扩展名）
    /api/*                   管理接口
    /<实例ID>[/...]          该实例的 MCP 服务
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit

from .. import __version__
from . import check, ids
from .children import ChildError, ChildManager
from .config import Config
from .proxy import ProxyError, relay
from .registry import Instance, Registry

MAX_BODY = 8 * 1024 * 1024
WEB_DIR = Path(__file__).resolve().parent.parent / "frontend"
ASSET_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
}
ASSET_DIRS = {"css": ".css", "js": ".js"}
ASSET_NAME = re.compile(r"^[A-Za-z0-9_-]+$")

REASONS = {
    200: "OK",
    201: "Created",
    204: "No Content",
    400: "Bad Request",
    404: "Not Found",
    405: "Method Not Allowed",
    409: "Conflict",
    500: "Internal Server Error",
    502: "Bad Gateway",
}


class BenvServer:
    def __init__(self, config: Config, manager: ChildManager) -> None:
        self.config = config
        self.manager = manager
        self._server: asyncio.AbstractServer | None = None

    # ------------------------------------------------------------ 生命周期

    async def run(self) -> None:
        self.manager.clean_stale()
        self._server = await asyncio.start_server(
            self._handle, self.config.host, self.config.port
        )
        self.config.ensure_dirs()
        (self.config.server_file).write_text(
            json.dumps(
                {"host": self.config.host, "port": self.config.port, "version": __version__},
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        print(f"benv 服务已启动：http://{self.config.host}:{self.config.port}")
        print(f"  管理页  http://{self.config.host}:{self.config.port}/")
        print(f"  实例    http://{self.config.host}:{self.config.port}/<实例ID>")

        reaper = asyncio.create_task(self._reap_loop())
        try:
            async with self._server:
                await self._server.serve_forever()
        except asyncio.CancelledError:
            pass
        finally:
            reaper.cancel()
            await self.manager.stop_all()
            try:
                self.config.server_file.unlink()
            except OSError:
                pass

    async def _reap_loop(self) -> None:
        # 测试时可以调小节奏，生产默认 30 秒一跳
        interval = float(os.environ.get("BENV_REAP_INTERVAL", "30"))
        while True:
            await asyncio.sleep(max(0.5, interval))
            try:
                await self.manager.reap_idle()
            except Exception as exc:  # 回收失败不能拖垮服务
                print(f"回收失败：{exc}")

    # ------------------------------------------------------------ 请求分发

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = await _read_request(reader)
            if request is None:
                return
            method, target, headers, body = request
            split = urlsplit(target)
            path = split.path
            query = f"?{split.query}" if split.query else ""

            if path in ("/", "/index.html"):
                return await self._send_file(writer, WEB_DIR / "index.html", ASSET_TYPES[".html"])
            asset = _static_asset(path)
            if asset:
                return await self._send_file(writer, *asset)
            if path.startswith("/api/"):
                return await self._api(method, path, query, body, writer)

            instance_id = path.lstrip("/").split("/")[0]
            if ids.is_valid(instance_id):
                return await self._proxy(method, path, query, headers, body, instance_id, writer)

            return _send_json(writer, 404, {"error": "not_found", "path": path})
        except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError):
            pass
        except Exception as exc:  # 兜底：不能让一条坏请求拖垮服务
            try:
                _send_json(writer, 500, {"error": "internal", "message": str(exc)})
            except Exception:
                pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    # ------------------------------------------------------------ 静态与管理页

    async def _send_file(self, writer: asyncio.StreamWriter, path: Path, content_type: str) -> None:
        if not path.is_file():
            return _send_json(writer, 404, {"error": "not_found", "message": f"{path.name} 还没生成"})
        data = path.read_bytes()
        _write_head(writer, 200, content_type, len(data))
        writer.write(data)
        await writer.drain()

    # ------------------------------------------------------------ 管理接口

    async def _api(
        self,
        method: str,
        path: str,
        query: str,
        body: bytes,
        writer: asyncio.StreamWriter,
    ) -> None:
        registry = Registry.load(self.config.registry_path)
        parts = [p for p in path[len("/api/"):].split("/") if p]

        if parts == ["health"] and method == "GET":
            return _send_json(writer, 200, self._health(registry))

        if parts == ["instances"]:
            if method == "GET":
                return _send_json(writer, 200, {"instances": self._instance_list(registry)})
            if method == "POST":
                return await self._create_instance(registry, body, writer)
            return _send_json(writer, 405, {"error": "method_not_allowed"})

        if len(parts) == 2 and parts[0] == "instances":
            instance_id = parts[1]
            instance = registry.get(instance_id)
            if not instance:
                return _send_json(writer, 404, {"error": "not_found", "id": instance_id})
            if method == "DELETE":
                return await self._delete_instance(registry, instance_id, writer)
            if method == "PATCH":
                return self._update_instance(registry, instance_id, body, writer)
            if method == "GET":
                return _send_json(writer, 200, self._instance_view(registry, instance))
            return _send_json(writer, 405, {"error": "method_not_allowed"})

        if len(parts) == 3 and parts[0] == "instances" and method == "POST":
            instance_id, action = parts[1], parts[2]
            instance = registry.get(instance_id)
            if not instance:
                return _send_json(writer, 404, {"error": "not_found", "id": instance_id})
            if action == "start":
                try:
                    child = await self.manager.ensure(instance_id, Path(instance.profile))
                except ChildError as exc:
                    return _send_json(writer, 502, {"error": "child_failed", "message": str(exc)})
                return _send_json(writer, 200, {"ok": True, "port": child.port})
            if action == "stop":
                stopped = await self.manager.stop(instance_id)
                return _send_json(writer, 200, {"ok": True, "stopped": stopped})
            return _send_json(writer, 404, {"error": "unknown_action", "action": action})

        return _send_json(writer, 404, {"error": "not_found", "path": path})

    def _health(self, registry: Registry) -> dict:
        results = check.run_all(self.config.mcp_version)
        return {
            "ok": True,
            "home": str(self.config.home),
            "listen": f"{self.config.host}:{self.config.port}",
            "mcpVersion": self.config.mcp_version,
            "instances": len(registry),
            "running": len(self.manager.snapshot()),
            "checks": [
                {"name": r.name, "ok": r.ok, "current": r.current, "required": r.required}
                for r in results
            ],
        }

    def _instance_view(self, registry: Registry, instance) -> dict:
        running = self.manager.snapshot().get(instance.id)
        return {
            "id": instance.id,
            "name": instance.name,
            "note": instance.note,
            "url": self.config.mcp_url(instance.id),
            "createdAt": instance.created_at,
            "running": bool(running and running["running"]),
            "port": running["port"] if running else None,
            "pid": running["pid"] if running else None,
            "lastUsed": running["lastUsed"] if running else None,
        }

    def _instance_list(self, registry: Registry) -> list[dict]:
        return [self._instance_view(registry, inst) for inst in registry.values()]

    async def _create_instance(
        self, registry: Registry, body: bytes, writer: asyncio.StreamWriter
    ) -> None:
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _send_json(writer, 400, {"error": "invalid_json"})
        name = str(payload.get("name", "")).strip()
        note = str(payload.get("note", "")).strip()
        if not name:
            return _send_json(writer, 400, {"error": "name_required"})

        next_id = ids.new_id(set(registry.instances))
        profile = self.config.profiles_dir / next_id
        registry.instances[next_id] = Instance(
            id=next_id, name=name, note=note, profile=str(profile), created_at=_now()
        )
        profile.mkdir(parents=True, exist_ok=True)
        registry.save()
        return _send_json(writer, 201, self._instance_view(registry, registry.get(next_id)))

    def _update_instance(
        self, registry: Registry, instance_id: str, body: bytes, writer: asyncio.StreamWriter
    ) -> None:
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _send_json(writer, 400, {"error": "invalid_json"})
        name = payload.get("name")
        note = payload.get("note")
        if name is not None:
            name = str(name).strip()
            if not name:
                return _send_json(writer, 400, {"error": "name_required"})
        if note is not None:
            note = str(note).strip()
        inst = registry.update(
            instance_id,
            name=None if name is None else name,
            note=None if note is None else note,
        )
        if not inst:
            return _send_json(writer, 404, {"error": "not_found", "id": instance_id})
        return _send_json(writer, 200, self._instance_view(registry, inst))

    async def _delete_instance(
        self, registry: Registry, instance_id: str, writer: asyncio.StreamWriter
    ) -> None:
        instance = registry.get(instance_id)
        if not instance:
            return _send_json(writer, 404, {"error": "not_found", "id": instance_id})
        await self.manager.stop(instance_id)
        profile = Path(instance.profile).resolve()
        root = self.config.profiles_dir.resolve()
        # 只删实例自己的 profile；profiles/ 是共享根目录，连父目录删会清空所有实例的登录态
        if profile != root and root in profile.parents and profile.is_dir():
            shutil.rmtree(profile, ignore_errors=True)
        registry.remove(instance_id)
        return _send_json(writer, 200, {"ok": True, "deleted": instance_id})

    # ------------------------------------------------------------ 转发

    async def _proxy(
        self,
        method: str,
        path: str,
        query: str,
        headers: dict[str, str],
        body: bytes,
        instance_id: str,
        writer: asyncio.StreamWriter,
    ) -> None:
        registry = Registry.load(self.config.registry_path)
        instance = registry.get(instance_id)
        if not instance:
            return _send_json(writer, 404, {"error": "unknown_instance", "id": instance_id})

        try:
            child = await self.manager.ensure(instance_id, Path(instance.profile))
        except ChildError as exc:
            return _send_json(writer, 502, {"error": "child_failed", "message": str(exc)})

        remainder = path[len(instance_id) + 1:] or ""
        upstream_path = "/mcp" + remainder + query
        if body and "content-length" not in headers:
            headers["content-length"] = str(len(body))

        child.in_flight += 1
        child.touch()
        sent = False
        try:
            sent = await relay(
                writer,
                method=method,
                path=upstream_path,
                headers=headers,
                body=body,
                host="127.0.0.1",
                port=child.port,
            )
        except ProxyError as exc:
            if not sent and not writer.is_closing():
                _send_json(writer, 502, {"error": "proxy_failed", "message": str(exc)})
        finally:
            child.in_flight = max(0, child.in_flight - 1)
            child.touch()


# ---------------------------------------------------------------- HTTP 原语


def _static_asset(path: str) -> tuple[Path, str] | None:
    """把 /css/<名>.css、/js/<名>.js 映射到 frontend 下；不认目录穿越、点开头或其它扩展名。"""
    parts = path.lstrip("/").split("/")
    if len(parts) != 2:
        return None
    folder, filename = parts
    suffix = ASSET_DIRS.get(folder)
    if suffix is None or not filename.endswith(suffix):
        return None
    if not ASSET_NAME.match(filename[: -len(suffix)]):
        return None
    target = WEB_DIR / folder / filename
    if not target.is_file():
        return None
    return target, ASSET_TYPES[suffix]


async def _read_request(
    reader: asyncio.StreamReader,
) -> tuple[str, str, dict[str, str], bytes] | None:
    line = await reader.readline()
    if not line:
        return None
    try:
        method, target, _version = line.decode("latin-1").strip().split(" ", 2)
    except ValueError:
        return None

    headers: dict[str, str] = {}
    raw: list[bytes] = []
    while True:
        line = await reader.readline()
        if line in (b"\r\n", b"\n", b""):
            break
        raw.append(line)
        name, _, value = line.decode("latin-1").partition(":")
        headers[name.strip().lower()] = value.strip()

    body = b""
    if "content-length" in headers:
        try:
            length = int(headers["content-length"])
        except ValueError:
            length = 0
        if 0 < length <= MAX_BODY:
            body = await reader.readexactly(length)
    elif "chunked" in headers.get("transfer-encoding", "").lower():
        body = await _read_chunked(reader)

    return method.upper(), target, headers, body


async def _read_chunked(reader: asyncio.StreamReader) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        size_line = await reader.readline()
        if not size_line:
            break
        try:
            size = int(size_line.split(b";")[0].strip(), 16)
        except ValueError:
            break
        if size == 0:
            while True:
                trailer = await reader.readline()
                if trailer in (b"\r\n", b"\n", b""):
                    break
            break
        total += size
        if total > MAX_BODY:
            break
        chunks.append(await reader.readexactly(size))
        await reader.readline()  # 结束的 CRLF
    return b"".join(chunks)


def _write_head(writer: asyncio.StreamWriter, status: int, content_type: str, length: int) -> None:
    reason = REASONS.get(status, "OK")
    head = (
        f"HTTP/1.1 {status} {reason}\r\n"
        f"Content-Type: {content_type}\r\n"
        f"Content-Length: {length}\r\n"
        "Connection: close\r\n"
        "\r\n"
    )
    writer.write(head.encode("latin-1"))


def _send_json(writer: asyncio.StreamWriter, status: int, payload: object) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    _write_head(writer, status, "application/json; charset=utf-8", len(data))
    writer.write(data)


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
