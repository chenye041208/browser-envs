"""回归：删除一个实例只删它自己的 profile，不碰共享的 profiles 根目录。

用法：python tests/test_delete_instance.py
（函数名也叫 test_*，装了 pytest 时 `python -m pytest tests/test_delete_instance.py` 同样能跑。）
"""
from __future__ import annotations

import asyncio
import json
import shutil
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from benv.backend.config import Config  # noqa: E402
from benv.backend.registry import Instance, Registry  # noqa: E402
from benv.backend.server import BenvServer  # noqa: E402

CREATED_AT = "2026-12-07T00:00:00+08:00"


class FakeWriter:
    """接住 _send_json 写出的字节，按 HTTP 报文取出状态与 JSON。"""

    def __init__(self) -> None:
        self.chunks: list[bytes] = []

    def write(self, data: bytes) -> None:
        self.chunks.append(data)

    async def drain(self) -> None:
        return None

    def is_closing(self) -> bool:
        return False

    def response(self) -> tuple[int, dict]:
        raw = b"".join(self.chunks)
        head, _, body = raw.partition(b"\r\n\r\n")
        return int(head.split(b" ")[1]), json.loads(body.decode("utf-8"))


class FakeManager:
    def __init__(self) -> None:
        self.stopped: list[str] = []

    async def stop(self, instance_id: str) -> bool:
        self.stopped.append(instance_id)
        return False


def _fresh_home() -> Path:
    base = ROOT / ".tmp-tests"
    base.mkdir(exist_ok=True)
    home = base / f"delete-{uuid.uuid4().hex[:10]}"
    home.mkdir()
    return home


def _make_server(home: Path) -> tuple[BenvServer, Registry, FakeManager]:
    config = Config(home=home)
    config.ensure_dirs()
    registry = Registry(path=config.registry_path)
    for instance_id, name in (("aaaaaaaaaaaa", "A"), ("bbbbbbbbbbbb", "B")):
        profile = config.profiles_dir / instance_id
        profile.mkdir(parents=True)
        (profile / "Cookies").write_text("login-state", encoding="utf-8")
        registry.instances[instance_id] = Instance(
            id=instance_id,
            name=name,
            note="",
            profile=str(profile),
            created_at=CREATED_AT,
        )
    registry.save()
    manager = FakeManager()
    return BenvServer(config, manager), registry, manager


def _delete(server: BenvServer, registry: Registry, instance_id: str) -> FakeWriter:
    writer = FakeWriter()
    asyncio.run(
        asyncio.wait_for(server._delete_instance(registry, instance_id, writer), timeout=5)
    )
    return writer


def test_delete_keeps_other_profiles() -> None:
    home = _fresh_home()
    try:
        server, registry, manager = _make_server(home)
        logs = server.config.logs_dir / "aaaaaaaaaaaa"
        logs.mkdir(parents=True)
        (logs / "run.log").write_text("log", encoding="utf-8")

        status, payload = _delete(server, registry, "aaaaaaaaaaaa").response()

        assert status == 200
        assert payload == {"ok": True, "deleted": "aaaaaaaaaaaa"}
        assert manager.stopped == ["aaaaaaaaaaaa"]
        assert not (server.config.profiles_dir / "aaaaaaaaaaaa").exists()
        b_profile = server.config.profiles_dir / "bbbbbbbbbbbb" / "Cookies"
        assert b_profile.read_text(encoding="utf-8") == "login-state"
        assert set(registry.instances) == {"bbbbbbbbbbbb"}
        saved = json.loads(server.config.registry_path.read_text(encoding="utf-8"))
        assert set(saved["instances"]) == {"bbbbbbbbbbbb"}
        assert (logs / "run.log").exists()
    finally:
        shutil.rmtree(home, ignore_errors=True)


def test_delete_skips_profile_outside_profiles_root() -> None:
    home = _fresh_home()
    try:
        server, registry, _ = _make_server(home)
        outside = home / "outside"
        outside.mkdir()
        (outside / "keep.txt").write_text("keep", encoding="utf-8")
        registry.instances["cccccccccccc"] = Instance(
            id="cccccccccccc",
            name="C",
            note="",
            profile=str(outside),
            created_at=CREATED_AT,
        )

        status, _ = _delete(server, registry, "cccccccccccc").response()

        assert status == 200
        assert (outside / "keep.txt").exists()
        assert "cccccccccccc" not in registry.instances
    finally:
        shutil.rmtree(home, ignore_errors=True)


def test_delete_unknown_instance_is_404() -> None:
    home = _fresh_home()
    try:
        server, registry, manager = _make_server(home)

        status, payload = _delete(server, registry, "zzzzzzzzzzzz").response()

        assert status == 404
        assert payload["error"] == "not_found"
        assert manager.stopped == []
        assert (server.config.profiles_dir / "aaaaaaaaaaaa").exists()
    finally:
        shutil.rmtree(home, ignore_errors=True)


def main() -> int:
    for test in (
        test_delete_keeps_other_profiles,
        test_delete_skips_profile_outside_profiles_root,
        test_delete_unknown_instance_is_404,
    ):
        test()
        print(f"ok  {test.__name__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
