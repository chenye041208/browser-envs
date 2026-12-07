# browser-envs（benv）

按项目隔离的浏览器实例服务：每个实例 = 一份独立 Chrome profile，所有实例共用一个固定端口，
靠地址末段区分——

```
http://127.0.0.1:8930/<实例ID>
```

实例 ID 随机生成，不可改、不可读；名称和备注只是给人看的标签。
服务是用 Python 标准库写的，不需要 pip、不需要 venv；浏览器由 `@playwright/mcp` 子进程驱动，
只用本机已装的 Chrome。

## 什么时候用

- 要给某个项目单独一份浏览器登录态，不想和别的项目串
- MCP 客户端（Claude Code / Cursor 等）要连浏览器，一个项目配一条地址
- 排查「连不上 MCP」「登录态串了」

## 下载

skill 包发布在 Release 附件里，解压得到的 `browser-envs/` 目录就是一个可整体放置的 skill：

```
https://github.com/chenye041208/browser-envs/releases/download/v0.1.1/benv-skill-0.1.1.zip
```

最新版本见 [Releases](https://github.com/chenye041208/browser-envs/releases)。
包内固定 22 个文件（`SKILL.md`、`pyproject.toml`、`benv/`），不含 `docs/`、`tests/`、`.agents/`。

## 五步

命令都在解压后的目录里执行（`python -m benv ...`）：

1. **检查依赖**：`python -m benv check` — 逐项检查 Python、Node、`@playwright/mcp`、Chrome、注册状态
2. **注册**：`python -m benv init --home D:\data\browser-envs` — 只问数据放哪，然后写 `config.json`
3. **启动服务**：`python -m benv serve` — 前台常驻，Ctrl+C 停；不想占终端就 `Start-Process pythonw -ArgumentList '-B','-m','benv','serve'` 后台起（不弹窗，日志在数据目录）
4. **建实例**：打开 `http://127.0.0.1:8930/`，填名称和备注；或 `POST /api/instances`
5. **配客户端**：把 `http://127.0.0.1:8930/<实例ID>` 贴进客户端 MCP 配置

```json
{"mcpServers":{"browser":{"url":"http://127.0.0.1:8930/ag7k2m9p4x1t"}}}
```

实例没启动时第一次请求会自动拉起（约 1 秒）；实例空闲 30 分钟回收，浏览器空闲 10 分钟自关。
一个实例同一时间只服务一条在用会话，要并发就给两个项目各开一个实例。

完整的命令、排障、配置参数说明见 [SKILL.md](SKILL.md)。

## 依赖

| 依赖 | 要求 | 说明 |
| --- | --- | --- |
| Python | 3.10+ | 纯标准库，`dependencies = []` |
| Node | 20+ | 用来跑 `@playwright/mcp` |
| `@playwright/mcp` | 0.0.86 | `npm i -g @playwright/mcp@0.0.86`；服务启动时校验版本，不符拒绝启动 |
| Chrome | 系统已安装 | 只用本机 Chrome，不下载浏览器 |

## 开发

```powershell
python -m benv check                                  # 依赖自检
python tests/test_static_assets.py                    # 静态资源路由白名单
python tests/test_delete_instance.py                  # 删除只删自己的 profile
```

发布：版本号在 `pyproject.toml`、`benv/__init__.py` 两处对齐后打 `v*` tag，推上去由
[`.github/workflows/release.yml`](.github/workflows/release.yml) 校验版本、按 `git archive` 打包、
验收 22 个文件并挂到同名 Release。机制见 [ADR-003](docs/ADR/003/ADR.md)。

## 文档

| 文档 | 内容 |
| --- | --- |
| [SKILL.md](SKILL.md) | 给使用方智能体的完整说明：五步、排障、命令行、数据目录、可调参数 |
| [docs/ADR/](docs/ADR/README.md) | 决策记录与索引（001–004） |
| `<数据目录>/config.json` | 运行参数，用 `python -m benv config` 看当前值与说明 |
