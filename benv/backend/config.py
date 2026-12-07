"""运行配置：数据目录、监听地址、端口、空闲阈值。

配置写在 `<数据目录>/config.json`，`init` 时生成全部键与默认值；
加载即校验，不合法直接拒绝，不静默回退默认值。见 docs/ADR/archive/002/ADR.md。
不认识的键（多半是拼错）同样拒绝，避免写错的键被悄悄忽略。
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

CONFIG_VERSION = 1  # 配置文件格式版本，不是可调参数
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8930
DEFAULT_INTERNAL_PORT_START = 19000
DEFAULT_INTERNAL_PORT_END = 19099
DEFAULT_BROWSER = "chrome"
MCP_VERSION = "0.0.86"
IDLE_MINUTES = 30          # 整个实例（子进程）空闲多久回收
BROWSER_IDLE_MINUTES = 10  # 浏览器空闲多久自动关闭，下次调用自动重开

ALLOWED_BROWSERS = ("chrome",)
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+")

# 参数说明：给 `benv config` 和文档共用
PARAM_DOCS: dict[str, str] = {
    "version": "配置文件格式版本，程序写入，不要改",
    "host": "监听地址；改成 0.0.0.0 才对局域网开放",
    "port": "对外端口，所有实例共用",
    "browser": "浏览器，当前只允许 chrome",
    "internalPortStart": "子进程内部端口段起点",
    "internalPortEnd": "子进程内部端口段终点",
    "idleMinutes": "实例空闲多久回收，0 为不回收",
    "browserIdleMinutes": "浏览器空闲多久自关，0 为不关",
    "mcpVersion": "服务要求的 @playwright/mcp 版本；启动时校验，不符拒绝启动",
    "home": "数据目录，init 写入，不建议手改",
}

# 白名单：配置里只允许这些键，其余（含拼错的）一律拒绝
ALLOWED_KEYS = frozenset(PARAM_DOCS)


class ConfigError(RuntimeError):
    """配置不合法。带上逐条问题，拒绝启动。"""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("；".join(problems))


class NotRegistered(RuntimeError):
    """尚未注册。"""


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
    browser: str = DEFAULT_BROWSER
    internal_port_start: int = DEFAULT_INTERNAL_PORT_START
    internal_port_end: int = DEFAULT_INTERNAL_PORT_END
    idle_minutes: float = IDLE_MINUTES
    browser_idle_minutes: float = BROWSER_IDLE_MINUTES
    mcp_version: str = MCP_VERSION

    # ------------------------------------------------------------ 路径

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

    # ------------------------------------------------------------ 读写

    def to_dict(self) -> dict:
        return {
            "version": CONFIG_VERSION,
            "home": str(self.home),
            "host": self.host,
            "port": self.port,
            "browser": self.browser,
            "internalPortStart": self.internal_port_start,
            "internalPortEnd": self.internal_port_end,
            "idleMinutes": _tidy_number(self.idle_minutes),
            "browserIdleMinutes": _tidy_number(self.browser_idle_minutes),
            "mcpVersion": self.mcp_version,
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    @classmethod
    def load(cls, home: Path | None = None) -> "Config":
        root = Path(home) if home else find_home()
        if root is None:
            raise NotRegistered("还没有注册：先运行 python -m benv init")
        config_path = root / "config.json"
        if not config_path.exists():
            raise NotRegistered(f"{config_path} 不存在：数据目录不完整，重新运行 init")
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError([f"{config_path} 读不出来：{exc}"]) from exc
        if not isinstance(data, dict):
            raise ConfigError([f"{config_path} 顶层必须是对象"])

        problems: list[str] = []

        unknown = sorted(set(data) - ALLOWED_KEYS)
        if unknown:
            problems.append(
                f"不认识的键：{'、'.join(unknown)}；"
                f"允许的键：{'、'.join(sorted(ALLOWED_KEYS))}"
            )
        if _as_int(data, "version", CONFIG_VERSION, problems) != CONFIG_VERSION:
            problems.append(
                f"配置版本 {data.get('version')!r} 不是本程序支持的 {CONFIG_VERSION}；"
                "用对应版本的 benv，或重新 init"
            )

        cfg = cls(
            home=root,
            host=_as_text(data, "host", DEFAULT_HOST, problems),
            port=_as_int(data, "port", DEFAULT_PORT, problems),
            browser=_as_text(data, "browser", DEFAULT_BROWSER, problems),
            internal_port_start=_as_int(
                data, "internalPortStart", DEFAULT_INTERNAL_PORT_START, problems
            ),
            internal_port_end=_as_int(
                data, "internalPortEnd", DEFAULT_INTERNAL_PORT_END, problems
            ),
            idle_minutes=_as_float(data, "idleMinutes", IDLE_MINUTES, problems),
            browser_idle_minutes=_as_float(
                data, "browserIdleMinutes", BROWSER_IDLE_MINUTES, problems
            ),
            mcp_version=_as_text(data, "mcpVersion", MCP_VERSION, problems),
        )
        problems.extend(cfg.validate())
        if problems:
            raise ConfigError(problems)
        return cfg

    # ------------------------------------------------------------ 校验

    def validate(self) -> list[str]:
        problems: list[str] = []

        if not self.host.strip():
            problems.append("host 不能为空（本机用 127.0.0.1，局域网用 0.0.0.0）")

        if not 1 <= self.port <= 65535:
            problems.append(f"port 必须是 1-65535，当前 {self.port}")

        if self.browser not in ALLOWED_BROWSERS:
            allowed = "、".join(ALLOWED_BROWSERS)
            problems.append(f"browser 只允许 {allowed}，当前 {self.browser!r}")

        if not 1024 <= self.internal_port_start < self.internal_port_end <= 65535:
            problems.append(
                "internalPortStart / internalPortEnd 必须满足 1024 <= 起点 < 终点 <= 65535，"
                f"当前 {self.internal_port_start}-{self.internal_port_end}"
            )
        elif self.internal_port_start <= self.port <= self.internal_port_end:
            problems.append(
                f"port {self.port} 落在内部端口段 "
                f"{self.internal_port_start}-{self.internal_port_end} 里，两者不能重叠"
            )

        if self.idle_minutes < 0:
            problems.append(f"idleMinutes 不能为负，当前 {self.idle_minutes}")
        if self.browser_idle_minutes < 0:
            problems.append(f"browserIdleMinutes 不能为负，当前 {self.browser_idle_minutes}")

        if not VERSION_RE.match(self.mcp_version):
            problems.append(f"mcpVersion 应形如 0.0.86，当前 {self.mcp_version!r}")

        return problems


# ---------------------------------------------------------------- 取值助手


def _tidy_number(value: float):
    """整数就别写成 30.0，配置文件是给人改的。"""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _as_text(data: dict, key: str, default: str, problems: list[str]) -> str:
    value = data.get(key, default)
    if isinstance(value, str):
        return value.strip()
    problems.append(f"{key} 应该是字符串，当前 {type(value).__name__}")
    return default


def _as_int(data: dict, key: str, default: int, problems: list[str]) -> int:
    value = data.get(key, default)
    if isinstance(value, bool):  # bool 是 int 的子类，单独挡掉
        problems.append(f"{key} 应该是整数，当前是布尔值")
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    problems.append(f"{key} 应该是整数，当前 {value!r}")
    return default


def _as_float(data: dict, key: str, default: float, problems: list[str]) -> float:
    value = data.get(key, default)
    if isinstance(value, bool):
        problems.append(f"{key} 应该是数字，当前是布尔值")
        return default
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        problems.append(f"{key} 应该是数字，当前 {value!r}")
        return default
