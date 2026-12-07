"""探针：并发对服务发 MCP initialize，验证按实例 ID 路由与并发隔离。

用法：python tests/probe.py http://127.0.0.1:8930/<id1> http://127.0.0.1:8930/<id2>
"""
from __future__ import annotations

import concurrent.futures
import json
import sys
import time
import urllib.error
import urllib.request

PAYLOAD = json.dumps(
    {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "benv-probe", "version": "1.0.0"},
        },
    }
).encode("utf-8")


def probe(url: str) -> dict:
    started = time.time()
    request = urllib.request.Request(
        url,
        data=PAYLOAD,
        method="POST",
        headers={
            "content-type": "application/json",
            "accept": "application/json, text/event-stream",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            text = response.read().decode("utf-8", "replace")
            return {
                "url": url,
                "status": response.status,
                "ms": int((time.time() - started) * 1000),
                "body": text[:300],
            }
    except urllib.error.HTTPError as exc:
        return {
            "url": url,
            "status": exc.code,
            "ms": int((time.time() - started) * 1000),
            "body": exc.read().decode("utf-8", "replace")[:300],
        }
    except Exception as exc:  # 连接失败等
        return {"url": url, "error": str(exc), "ms": int((time.time() - started) * 1000)}


def main(argv: list[str]) -> int:
    if not argv:
        print("用法：python tests/probe.py <url> [<url> ...]")
        return 2
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(argv)) as pool:
        results = list(pool.map(probe, argv))
    for item in results:
        print(json.dumps(item, ensure_ascii=False, indent=2))
    return 0 if all(r.get("status") == 200 for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
