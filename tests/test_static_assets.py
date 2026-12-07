"""静态资源路由：只认 frontend/css/*.css 与 frontend/js/*.js，不认目录穿越与其它文件。

用法：python tests/test_static_assets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benv.backend import server  # noqa: E402


def test_serves_css_and_js() -> None:
    css, css_type = server._static_asset("/css/tokens.css")
    assert css == server.WEB_DIR / "css" / "tokens.css"
    assert css_type.startswith("text/css")

    script, script_type = server._static_asset("/js/app.js")
    assert script == server.WEB_DIR / "js" / "app.js"
    assert script_type.startswith("application/javascript")


def test_rejects_other_paths() -> None:
    for path in (
        "/",
        "/index.html",
        "/app.js",
        "/js/../css/tokens.css",
        "/../benv/backend/server.py",
        "/css/app.js",
        "/js/tokens.css",
        "/css/nested/tokens.css",
        "/js/..%2fapp.js",
        "/js/.hidden.js",
        "/css/.hidden.css",
        "/js/app",
        "/api/health",
        "/favicon.ico",
    ):
        assert server._static_asset(path) is None, path


def main() -> int:
    test_serves_css_and_js()
    test_rejects_other_paths()
    print("ok  test_serves_css_and_js")
    print("ok  test_rejects_other_paths")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
