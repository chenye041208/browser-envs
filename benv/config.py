"""配置：数据目录、监听地址、端口、MCP 版本。

数据目录由用户在注册时指定；平时靠一个指针文件找回，也可以用 BENV_HOME 覆盖
（测试与多实例部署时用得上）。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8930
MCP_VERSION = "0.0.86"
PORT_RANGE = (19000, 19099)
IDLE_MINUTES = 30          # 整个实例（子进程）空闲多久回收
BROWSER_IDLE_MINUTES = 10  # 浏览器空闲多久自动关闭，下次调用自动重开


def pointer_file() -> Path:
    """记录数据目录位置的指针文件。"""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / "benv" / "home.txt"


def find_home() -> Path | None:
    """找到已注册的数据目录；没注册过返回 None。"""
    env = os.environ.get("BENV_HOME")
    if env:
        return Path(env).expanduser()
    ptr = pointer_file()
    try:
        text = ptr.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return Path(text) if text else None


@dataclass
class Config:
    home: Path
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    mcp_version: str = MCP_VERSION
    idle_minutes: float = IDLE_MINUTES
    browser_idle_minutes: float = BROWSER_IDLE_MINUTES

    @property
    def path(self) -> Path:
        return self.home / "config.json"

    @property
    def registry_path(self) -> Path:
        return self.home / "instances.json"

    @property
    def profiles_dir(self) -> Path:
        return self.home / "profiles"

    @property
    def logs_dir(self) -> Path:
        return self.home / "logs"

    @property
    def state_dir(self) -> Path:
        return self.home / "state"

    @property
    def children_dir(self) -> Path:
        return self.state_dir / "children"

    @property
    def server_file(self) -> Path:
        return self.state_dir / "server.json"

    def mcp_url(self, instance_id: str) -> str:
        return f"http://{self.host}:{self.port}/{instance_id}"

    def ensure_dirs(self) -> None:
        for d in (self.home, self.profiles_dir, self.logs_dir, self.state_dir, self.children_dir):
            d.mkdir(parents=True, exist_ok=True)

    def save(self) -> None:
        payload = {
            "version": 1,
            "home": str(self.home),
            "host": self.host,
            "port": self.port,
            "mcpVersion": self.mcp_version,
            "idleMinutes": self.idle_minutes,
            "browserIdleMinutes": self.browser_idle_minutes,
        }
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, home: Path | None = None) -> "Config":
        root = Path(home) if home else find_home()
        if root is None:
            raise NotRegistered("还没有注册：先运行 python -m benv init")
        data_path = root / "config.json"
        if not data_path.exists():
            raise NotRegistered(f"{data_path} 不存在：数据目录不完整，重新运行 init")
        data = json.loads(data_path.read_text(encoding="utf-8"))
        return cls(
            home=root,
            host=str(data.get("host", DEFAULT_HOST)),
            port=int(data.get("port", DEFAULT_PORT)),
            mcp_version=str(data.get("mcpVersion", MCP_VERSION)),
            idle_minutes=float(data.get("idleMinutes", IDLE_MINUTES)),
            browser_idle_minutes=float(data.get("browserIdleMinutes", BROWSER_IDLE_MINUTES)),
        )


class NotRegistered(RuntimeError):
    """尚未注册。"""
