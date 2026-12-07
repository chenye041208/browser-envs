---
name: browser-envs
description: 管理按项目隔离的浏览器实例。需要给不同项目各自一份登录态、或要让 MCP 客户端连浏览器时使用：检查依赖、注册数据目录、启动固定端口服务、创建实例并拿到 MCP 地址。
---

# 浏览器实例服务（benv）

每个实例 = 一份独立 Chrome profile。所有实例共用本机一个固定端口，靠地址末段区分：

```
http://127.0.0.1:8930/<实例ID>
```

实例 ID 是随机生成的，不可改、不可读；名称和备注只是给人看的标签。

## 什么时候用

- 要给某个项目单独一份浏览器登录态
- 客户端（Claude Code / Cursor 等）需要连浏览器，但不想让登录态互相污染
- 排查「连不上 MCP」「登录态串了」

## 五步

> 命令都在项目根目录执行（`python -m benv ...`）。
> 也可以先 `pip install -e .`，之后直接用 `benv check` / `benv init` / `benv serve`。

### 1. 检查依赖

```powershell
python -m benv check
```

逐项检查 Python（3.10+）、Node（20+）、`@playwright/mcp`（0.0.86）、Chrome、注册状态。
缺什么会连安装命令一起打印出来。**这一步没过就不要往下走。**

### 2. 注册

```powershell
python -m benv init --home D:\data\browser-envs
```

只问一件事：浏览器数据放哪。会建目录、写 `config.json`（监听 `127.0.0.1:8930`）、登记指针文件。

### 3. 启动服务

```powershell
python -m benv serve
```

前台常驻，Ctrl+C 停。服务不在跑，所有客户端都连不上。
要给客户端用、又不想占着一个终端，按下面「按需启动与停止」后台起。

### 4. 建实例

打开 `http://127.0.0.1:8930/`，填名称和备注，点新建；或走接口：

```powershell
curl.exe -X POST http://127.0.0.1:8930/api/instances ^
  -H "content-type: application/json" ^
  -d "{\"name\":\"CRM 后台\",\"note\":\"客户系统\"}"
```

返回里带 `id` 和 `url`。

### 5. 配客户端

把那一条地址贴进客户端的 MCP 配置：

```json
{"mcpServers":{"browser":{"url":"http://127.0.0.1:8930/ag7k2m9p4x1t"}}}
```

之后正常用。实例没启动时，第一次请求会自动拉起（约 1 秒），空闲 30 分钟自动回收。

## 按需启动与停止

服务没有装成开机自启：用之前先确认它在不在，不在就起，用完可以停。

```powershell
curl.exe -s -o NUL -w "%{http_code}" http://127.0.0.1:8930/api/health
```

- `200`：在跑，直接用
- 连不上（`000`）：在技能目录后台起一个，不弹窗口，输出进数据目录日志

```powershell
Start-Process pythonw -ArgumentList '-B','-m','benv','serve' -WorkingDirectory <技能目录>
```

- 想看前台输出、调试就用 `python -m benv serve`，Ctrl+C 停
- 停服务：`Get-NetTCPConnection -LocalPort 8930 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }`
- 日志：`<数据目录>\logs\serve.out.log`、`serve.err.log`
- 重启机器或退出登录后不会自己回来，按上面重新起

## 排障

| 现象 | 先看什么 |
| --- | --- |
| 客户端连接被拒 | 服务在不在跑：`python -m benv check` |
| 浏览器起不来 | `<数据目录>\logs\<实例ID>\*.err.log` |
| 启动就退出、报版本不符 | 装 `config.json` 里要求的 `@playwright/mcp`，或把 `mcpVersion` 改成已安装版本 |
| 端口被占 | 换端口要同时改 `config.json` 与客户端地址 |
| 登录态不对 | 确认地址里的是这个项目的实例 ID，不是别的 |

## 命令行

| 命令 | 作用 |
| --- | --- |
| `python -m benv check [--json]` | 依赖与注册自检 |
| `python -m benv init --home <目录>` | 注册 |
| `python -m benv serve` | 启动服务 |
| `python -m benv status [--json]` | 看配置与实例 |

实例的增删改在管理页或 `/api/instances` 上做。

## 数据在哪

```
<数据目录>/
├── config.json            运行参数，可手改（改完重启 serve）
├── instances.json         实例清单，程序维护，不要手改
├── profiles/<实例ID>/     Chrome profile（登录态在这）
├── output/<实例ID>/       快照等产物
├── logs/
└── state/
```

删实例会连 profile 一起删，不可恢复。

## 可调参数

全在 `<数据目录>/config.json`，用 `python -m benv config` 可以看当前值和说明。
改之前先看一眼 `python -m benv config` 里的校验结果；改错了服务会拒绝启动并指出哪个键不对。
只认下表这些键和 `version`（文件格式版本，固定 1）；多写或拼错的键会拒绝启动，不会被悄悄忽略。

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `host` | `127.0.0.1` | 监听地址，改 `0.0.0.0` 才对局域网开放 |
| `port` | `8930` | 对外端口，所有实例共用 |
| `browser` | `chrome` | 当前只允许 chrome |
| `internalPortStart` / `internalPortEnd` | `19000` / `19099` | 子进程内部端口段，不能与 `port` 重叠 |
| `idleMinutes` | `30` | 实例空闲多久回收，`0` 不回收 |
| `browserIdleMinutes` | `10` | 浏览器空闲多久自关，`0` 不关 |
| `mcpVersion` | `0.0.86` | 服务要求的 @playwright/mcp 版本；启动时校验，不符拒绝启动 |

`mcpVersion` 不会自动装版本：改之前先确认本机全局装的就是这个版本（`python -m benv check` 会报），
或者直接改成已安装的版本。

决策依据见 `docs/ADR/archive/002/ADR.md`。

## 注意

- **一个实例同一时间只服务一条在用会话**：第二个客户端连得上，但真正操作浏览器时会报 `Browser is already in use`。浏览器空闲 10 分钟会自己关掉，之后别的客户端就能接管；要并发就给两个项目各开一个实例、各配一条地址。
- 服务默认只监听 `127.0.0.1`；要让别的机器连，改 `config.json` 里的 `host`，并自行处理防火墙。

## 来源与更新

发布地址（public 仓库的 Release 附件，包内是 `browser-envs/` 目录）：

```
https://github.com/chenye041208/browser-envs/releases/download/v0.1.1/benv-skill-0.1.1.zip
```

解压到 skills 目录即可；数据在数据目录里，换包不影响实例与登录态。
升级时把地址里的 `v0.1.1` 与文件名一起换成新版本。
