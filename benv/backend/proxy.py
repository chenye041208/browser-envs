"""把请求原样转发给子进程，把响应原样流回来。

刻意不解析 MCP 消息：只处理 HTTP 分帧（content-length / chunked / 直到关闭），
这样 SSE 与 streamable HTTP 都能原样通过。
"""
from __future__ import annotations

import asyncio

HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}


class ProxyError(RuntimeError):
    """转发失败。"""


async def relay(
    writer: asyncio.StreamWriter,
    *,
    method: str,
    path: str,
    headers: dict[str, str],
    body: bytes,
    host: str,
    port: int,
) -> bool:
    """把一条请求转发到子进程，响应流回客户端。

    返回是否已经写出响应头：为 False 时调用方还能补一个 JSON 错误响应。
    """
    try:
        up_reader, up_writer = await asyncio.open_connection(host, port)
    except OSError as exc:
        raise ProxyError(f"连不上子进程 {host}:{port}：{exc}") from exc

    sent_headers = False
    try:
        request = _build_request(method, path, headers, host, port)
        up_writer.write(request)
        if body:
            up_writer.write(body)
        await up_writer.drain()

        status_line = await up_reader.readline()
        if not status_line:
            raise ProxyError("子进程没有返回响应")

        raw_headers: list[bytes] = []
        content_length: int | None = None
        chunked = False
        while True:
            line = await up_reader.readline()
            if line in (b"\r\n", b"\n", b""):
                break
            raw_headers.append(line)
            name, _, value = line.decode("latin-1").partition(":")
            lower = name.strip().lower()
            if lower == "content-length":
                try:
                    content_length = int(value.strip())
                except ValueError:
                    content_length = None
            elif lower == "transfer-encoding" and "chunked" in value.lower():
                chunked = True

        writer.write(status_line)
        for line in raw_headers:
            name = line.decode("latin-1").partition(":")[0].strip().lower()
            if name == "connection":
                continue
            writer.write(line)
        writer.write(b"Connection: close\r\n\r\n")
        await writer.drain()
        sent_headers = True

        if chunked:
            await _relay_chunked(up_reader, writer)
        elif content_length is not None:
            await _relay_length(up_reader, writer, content_length)
        else:
            await _relay_until_eof(up_reader, writer)
        await writer.drain()
        return sent_headers
    finally:
        up_writer.close()
        try:
            await up_writer.wait_closed()
        except OSError:
            pass


def _build_request(method: str, path: str, headers: dict[str, str], host: str, port: int) -> bytes:
    lines = [f"{method} {path} HTTP/1.1\r\n"]
    for key, value in headers.items():
        lower = key.lower()
        if lower in HOP_BY_HOP or lower == "host":
            continue
        lines.append(f"{key}: {value}\r\n")
    lines.append(f"Host: {host}:{port}\r\n")
    lines.append("Connection: close\r\n")
    lines.append("\r\n")
    return "".join(lines).encode("latin-1", "replace")


async def _relay_length(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, length: int
) -> None:
    remaining = length
    while remaining > 0:
        chunk = await reader.read(min(65536, remaining))
        if not chunk:
            break
        remaining -= len(chunk)
        writer.write(chunk)
        await writer.drain()


async def _relay_until_eof(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while True:
        chunk = await reader.read(65536)
        if not chunk:
            return
        writer.write(chunk)
        await writer.drain()


async def _relay_chunked(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """原样转发 chunked 分帧：不解码内容，只按帧搬运。"""
    while True:
        size_line = await reader.readline()
        if not size_line:
            return
        writer.write(size_line)
        try:
            size = int(size_line.split(b";")[0].strip(), 16)
        except ValueError:
            await writer.drain()
            return
        if size == 0:
            while True:
                trailer = await reader.readline()
                if not trailer:
                    break
                writer.write(trailer)
                if trailer in (b"\r\n", b"\n"):
                    break
            await writer.drain()
            return
        payload = await reader.readexactly(size + 2)  # 数据 + CRLF
        writer.write(payload)
        await writer.drain()
