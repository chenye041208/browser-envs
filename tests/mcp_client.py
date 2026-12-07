"""最小的 MCP 客户端：initialize → initialized → tools/list → tools/call。

用来验证「服务 → 子进程 → Chrome」这条链真的能跑，而不只是握手成功。

用法：
    python tests/mcp_client.py <实例地址>                      # 只列工具
    python tests/mcp_client.py <实例地址> browser_navigate '{"url":"https://example.com"}'
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

SESSION_HEADER = "mcp-session-id"


def _force_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass


class McpClient:
    def __init__(self, url: str, timeout: int = 120) -> None:
        self.url = url
        self.timeout = timeout
        self.session_id: str | None = None
        self._next_id = 0

    # ------------------------------------------------------------ 传输

    def _post(self, payload: dict) -> tuple[int, dict[str, str], str]:
        self._next_id += 1
        payload.setdefault("id", self._next_id)
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "content-type": "application/json",
            "accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers[SESSION_HEADER] = self.session_id
        request = urllib.request.Request(self.url, data=data, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read().decode("utf-8", "replace")
                reply_headers = {k.lower(): v for k, v in response.headers.items()}
                status = response.status
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            reply_headers = {k.lower(): v for k, v in exc.headers.items()}
            status = exc.code
        if SESSION_HEADER in reply_headers:
            self.session_id = reply_headers[SESSION_HEADER]
        return status, reply_headers, body

    def _notify(self, method: str) -> None:
        payload = {"jsonrpc": "2.0", "method": method}
        data = json.dumps(payload).encode("utf-8")
        headers = {"content-type": "application/json"}
        if self.session_id:
            headers[SESSION_HEADER] = self.session_id
        request = urllib.request.Request(self.url, data=data, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout):
                pass
        except urllib.error.HTTPError:
            pass

    # ------------------------------------------------------------ 协议

    def connect(self) -> dict:
        status, _headers, body = self._post(
            {
                "jsonrpc": "2.0",
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "benv-mcp-client", "version": "1.0.0"},
                },
            }
        )
        result = parse_body(body)
        if status != 200 or "result" not in result:
            raise RuntimeError(f"initialize 失败（HTTP {status}）：{body[:400]}")
        self._notify("notifications/initialized")
        return result["result"]

    def list_tools(self) -> list[dict]:
        status, _headers, body = self._post({"jsonrpc": "2.0", "method": "tools/list"})
        result = parse_body(body)
        if "result" not in result:
            raise RuntimeError(f"tools/list 失败（HTTP {status}）：{body[:400]}")
        return result["result"].get("tools", [])

    def call_tool(self, name: str, arguments: dict) -> dict:
        status, _headers, body = self._post(
            {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": name, "arguments": arguments}}
        )
        result = parse_body(body)
        if "result" not in result:
            raise RuntimeError(f"tools/call 失败（HTTP {status}）：{body[:400]}")
        return result["result"]


def parse_body(body: str) -> dict:
    """MCP 的响应可能是纯 JSON，也可能是 SSE 帧。"""
    text = body.strip()
    if not text:
        return {}
    if text.startswith("{"):
        return json.loads(text)
    for block in text.split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data:"):
                payload = line[5:].strip()
                if payload:
                    return json.loads(payload)
    raise ValueError(f"看不懂的响应：{text[:300]}")


def main(argv: list[str]) -> int:
    _force_utf8()
    if not argv:
        print("用法：python tests/mcp_client.py <url> [tool] [json-args] [tool] [json-args] ...")
        return 2
    url = argv[0]
    calls: list[tuple[str, dict]] = []
    rest = argv[1:]
    index = 0
    while index < len(rest):
        name = rest[index]
        arguments = json.loads(rest[index + 1]) if index + 1 < len(rest) else {}
        calls.append((name, arguments))
        index += 2

    client = McpClient(url)
    info = client.connect()
    print(f"initialize ok：{info.get('serverInfo', {}).get('name')} {info.get('serverInfo', {}).get('version')}")
    print(f"session：{client.session_id}")

    tools = client.list_tools()
    print(f"tools：{len(tools)} 个，例如 {[t['name'] for t in tools[:5]]}")

    for name, arguments in calls:
        result = client.call_tool(name, arguments)
        text = json.dumps(result, ensure_ascii=False)
        print(f"{name} → {text[:400]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
