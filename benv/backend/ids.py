"""实例 ID：随机、唯一、不可读。"""
from __future__ import annotations

import re
import secrets

# 去掉容易看错的 l / o / 0 / 1
ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"
ID_LENGTH = 12
ID_PATTERN = re.compile(r"^[%s]{%d}$" % (ALPHABET, ID_LENGTH))

# 保留：这些路径归管理页和接口，不能当实例 ID 用
RESERVED = frozenset({"api", "static", "app.js", "index.html", "favicon.ico", "health"})


def new_id(taken: set[str] | None = None) -> str:
    """生成一个未被占用的随机 ID。"""
    taken = taken or set()
    while True:
        candidate = "".join(secrets.choice(ALPHABET) for _ in range(ID_LENGTH))
        if candidate not in taken and candidate not in RESERVED:
            return candidate


def is_valid(instance_id: str) -> bool:
    return bool(ID_PATTERN.match(instance_id)) and instance_id not in RESERVED
