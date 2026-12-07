"""命令行入口：check / init / serve / status。"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from .. import __version__
from . import check, config
from .children import ChildManager
from .registry import Registry
from .server import BenvServer


def _attach_log_streams() -> None:
    """pythonw 这类没有控制台的启动方式下 sys.stdout/stderr 是 None，print 会直接崩；
    接到数据目录的日志，后台起服务时启动信息和报错都能查到。"""
    try:
        home = config.find_home()
    except (config.NotRegistered, config.ConfigError):
        home = None
    base = Path(home) if home else Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "benv"
    log_dir = base / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        if sys.stdout is None:
            sys.stdout = open(log_dir / "serve.out.log", "a", encoding="utf-8", buffering=1)
        if sys.stderr is None:
            sys.stderr = open(log_dir / "serve.err.log", "a", encoding="utf-8", buffering=1)
    except OSError:
        pass


def _force_utf8() -> None:
    """Windows 控制台默认 GBK，中文和 ✓ 会直接报错；统一成 UTF-8。"""
    if sys.stdout is None or sys.stderr is None:
        _attach_log_streams()
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except Exception:
            pass


def _report_load_error(exc: Exception) -> None:
    if isinstance(exc, config.ConfigError):
        print("配置文件有问题：", file=sys.stderr)
        for problem in exc.problems:
            print(f"  - {problem}", file=sys.stderr)
        print("改完再试；参数说明见 python -m benv config 或 docs/ADR/archive/002/ADR.md", file=sys.stderr)
    else:
        print(str(exc), file=sys.stderr)


def _print_check(results: list[check.Result]) -> None:
    width = max(len(r.name) for r in results) + 2
    print("环境自检\n")
    for item in results:
        mark = "✓" if item.ok else "✗"
        line = f"  {mark} {item.name.ljust(width)} {item.current}"
        if not item.ok:
            line += f"   需要 {item.required}"
        print(line)
    broken = [r for r in results if not r.ok]
    if broken:
        print("\n需要处理：")
        for item in broken:
            if item.hint:
                print(f"  - {item.name}：{item.hint}")


def cmd_check(args: argparse.Namespace) -> int:
    cfg: config.Config | None = None
    try:
        cfg = config.Config.load()
    except config.NotRegistered:
        pass  # 未注册时按代码里的默认版本检查，注册状态那一项会报出来
    except config.ConfigError as exc:
        _report_load_error(exc)
        return 1
    results = check.run_all(cfg.mcp_version if cfg else None)
    if args.json:
        payload = [
            {
                "name": r.name,
                "ok": r.ok,
                "current": r.current,
                "required": r.required,
                "hint": r.hint,
            }
            for r in results
        ]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_check(results)
    return 0 if check.all_ok(results) else 1


def cmd_init(args: argparse.Namespace) -> int:
    home = Path(args.home).expanduser().resolve()

    results = check.run_all()
    ready = [r for r in results if r.name != "注册"]
    if not check.all_ok(ready):
        print("依赖检查没通过，先补齐再注册：\n")
        _print_check(results)
        return 1

    if (home / "config.json").exists() and not args.force:
        print(f"已经注册过：{home}\n要重来加 --force")
        return 1

    cfg = config.Config(home=home)
    cfg.ensure_dirs()
    cfg.save()

    registry_path = cfg.registry_path
    if not registry_path.exists():
        Registry(path=registry_path).save()

    if not os.environ.get("BENV_HOME"):
        pointer = config.pointer_file()
        pointer.parent.mkdir(parents=True, exist_ok=True)
        pointer.write_text(str(home), encoding="utf-8")

    print(f"已注册：{home}")
    print(f"  配置  {cfg.path}")
    print(f"  监听  {cfg.host}:{cfg.port}")
    print(f"  MCP   {cfg.mcp_version}")
    print(f"  实例  0 个")
    print(f"\n下一步：python -m benv serve")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    try:
        cfg = config.Config.load()
    except (config.NotRegistered, config.ConfigError) as exc:
        _report_load_error(exc)
        return 1

    node = check.find_node()
    mcp_cli = check.find_mcp_cli()
    missing = [name for name, value in (("Node", node), ("@playwright/mcp", mcp_cli)) if not value]
    if missing:
        print(f"缺少依赖：{'、'.join(missing)}；先运行 python -m benv check", file=sys.stderr)
        return 1

    # config 里的 mcpVersion 是「要求版本」：子进程跑的是全局安装的那份，
    # 版本不符直接拒绝启动，避免用错版本跑起来。
    installed = check.mcp_version_of(mcp_cli.parent)
    if installed != cfg.mcp_version:
        print(
            f"@playwright/mcp 版本不符：config 要求 {cfg.mcp_version}，已安装 {installed or '未知'}",
            file=sys.stderr,
        )
        print(f"  安装要求版本：npm i -g @playwright/mcp@{cfg.mcp_version}", file=sys.stderr)
        print(f"  或把 {cfg.path} 里的 mcpVersion 改成 {installed or '已安装版本'}", file=sys.stderr)
        return 1

    manager = ChildManager(cfg, node, mcp_cli)
    server = BenvServer(cfg, manager)
    try:
        asyncio.run(server.run())
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    try:
        cfg = config.Config.load()
    except (config.NotRegistered, config.ConfigError) as exc:
        _report_load_error(exc)
        return 1
    registry = Registry.load(cfg.registry_path)
    data = {
        "home": str(cfg.home),
        "listen": f"{cfg.host}:{cfg.port}",
        "mcpVersion": cfg.mcp_version,
        "instances": [
            {"id": i.id, "name": i.name, "note": i.note, "url": cfg.mcp_url(i.id)}
            for i in registry.values()
        ],
    }
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    print(f"数据目录 {cfg.home}")
    print(f"监听     {cfg.host}:{cfg.port}")
    print(f"实例     {len(registry)} 个")
    for inst in registry.values():
        label = inst.name or "（未命名）"
        print(f"  - {inst.id}  {label}  {cfg.mcp_url(inst.id)}")
    return 0


def cmd_config(args: argparse.Namespace) -> int:
    try:
        cfg = config.Config.load()
    except (config.NotRegistered, config.ConfigError) as exc:
        _report_load_error(exc)
        return 1

    effective = cfg.to_dict()
    if args.json:
        print(
            json.dumps(
                {"path": str(cfg.path), "valid": True, "config": effective},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    print(f"配置文件 {cfg.path}")
    print("校验     通过\n")

    rows = [
        (key, str(effective.get(key, "")), note)
        for key, note in config.PARAM_DOCS.items()
        if key != "home"
    ]
    key_width = max(len(r[0]) for r in rows) + 2
    value_width = max(len(r[1]) for r in rows) + 2
    print(f"{'键'.ljust(key_width)}{'当前值'.ljust(value_width)}说明")
    for key, value, note in rows:
        print(f"{key.ljust(key_width)}{value.ljust(value_width)}{note}")
    print("\n改完需要重启 serve 才生效")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="benv", description="浏览器实例服务")
    parser.add_argument("--version", action="version", version=f"benv {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="检查依赖与注册状态")
    p_check.add_argument("--json", action="store_true")
    p_check.set_defaults(func=cmd_check)

    p_init = sub.add_parser("init", help="注册：指定数据目录并初始化")
    p_init.add_argument("--home", required=True, help="浏览器数据放在哪个目录")
    p_init.add_argument("--force", action="store_true")
    p_init.set_defaults(func=cmd_init)

    p_serve = sub.add_parser("serve", help="启动服务")
    p_serve.add_argument("--foreground", action="store_true")
    p_serve.set_defaults(func=cmd_serve)

    p_status = sub.add_parser("status", help="查看配置与实例")
    p_status.add_argument("--json", action="store_true")
    p_status.set_defaults(func=cmd_status)

    p_config = sub.add_parser("config", help="查看可调参数与当前值")
    p_config.add_argument("--json", action="store_true")
    p_config.set_defaults(func=cmd_config)

    return parser


def main(argv: list[str] | None = None) -> int:
    _force_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
