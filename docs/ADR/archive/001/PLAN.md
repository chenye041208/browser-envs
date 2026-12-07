# 开发方案 001

对应决策：[ADR](ADR.md)。方案只写「怎么实现」，不再重复「为什么」。

## 技术选型

| 项 | 选择 | 理由 |
| --- | --- | --- |
| 运行时 | Python 3.10+ | [ADR](ADR.md) 第 4 节 |
| HTTP 服务 | 标准库 `asyncio` 自写 | 零第三方依赖，装得上；转发是字节级操作 |
| 转发 | `asyncio.open_connection` 双向透传 | 天然支持 chunked 与 SSE，不解析 MCP 内容 |
| 浏览器侧 | `@playwright/mcp@0.0.86` 子进程 | [ADR](ADR.md) 第 3 节 |
| 管理页 | 单文件 HTML + 原生 JS | 无构建、无打包 |
| 配置与登记 | JSON 文件 | 规模小，可人手改、可 diff |

**待确认的备选**：用 `FastAPI + uvicorn + httpx` 代替标准库。代码量能少三分之一，
但多 4 个 pip 依赖，安装环节多几个失败点；且 SKILL 的目标是「装得上比写得爽更重要」。

## 仓库结构

```
benv/
├── SKILL.md                 # 给智能体的说明：何时用、自检、注册、排障
├── pyproject.toml           # 仅声明元数据与入口，不做安装分发
├── benv/
│   ├── __main__.py          # python -m benv
│   ├── cli.py               # check / init / serve / status
│   ├── config.py            # 配置读写与默认值
│   ├── registry.py          # 实例登记表
│   ├── ids.py               # 随机 ID 生成与保留前缀
│   ├── check.py             # 依赖自检
│   ├── server.py            # 固定端口服务：路由分发
│   ├── proxy.py             # 到子进程的转发
│   ├── children.py          # 子进程生命周期（拉起、回收、清理）
│   └── web/
│       ├── index.html
│       └── app.js
└── tests/                   # 端到端脚本（用真进程与真 HTTP）
```

## 数据与状态

```
<数据目录>/
├── config.json          # 监听地址、端口、mcp 版本、数据目录
├── instances.json       # 登记表：id / 名称 / 备注 / profile 路径 / 创建时间
├── profiles/<id>/       # 每个实例的 Chrome profile
├── logs/<id>/
├── logs/server.log
└── state/
    ├── server.json      # 服务进程信息
    └── children/<id>.json
```

```json
{
  "version": 1,
  "instances": {
    "k7m2p9x4q1ta": {
      "id": "k7m2p9x4q1ta",
      "name": "CRM 后台",
      "note": "客户系统，登录态单独存",
      "profile": "<数据目录>/profiles/k7m2p9x4q1ta",
      "createdAt": "2026-12-07T09:00:00+08:00"
    }
  }
}
```

## 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/` | 管理页 |
| GET | `/api/instances` | 实例列表 + 运行状态 |
| POST | `/api/instances` | 新建，body 给名称和备注，返回 id 与 MCP 地址 |
| PATCH | `/api/instances/<id>` | 改名称 / 备注 |
| DELETE | `/api/instances/<id>` | 删除（连 profile） |
| POST | `/api/instances/<id>/start` | 预热启动 |
| POST | `/api/instances/<id>/stop` | 停止 |
| GET | `/api/health` | 依赖、版本、运行状态 |
| ANY | `/<id>[/...]` | MCP 转发到该实例的子进程 |

## CLI

| 命令 | 作用 |
| --- | --- |
| `python -m benv check` | 自检：Python / Node / MCP / Chrome / 注册状态 |
| `python -m benv init` | 注册：问数据目录，写配置，建目录 |
| `python -m benv serve [--foreground]` | 启动服务 |
| `python -m benv status` | 打印服务与实例状态 |

## 关键流程

1. **自检**：逐项检查，输出「当前版本 / 需要版本 / 安装命令」，全通过才允许注册。
2. **注册**：只问数据目录；写入 `config.json`（监听 `127.0.0.1`、端口 `8930`、MCP 版本 `0.0.86`）。
3. **启动**：绑定监听地址，起最小 HTTP 服务，写 `state/server.json`。
4. **懒启动**：收到 `/<id>` 请求 → 查登记表 → 该实例没有子进程就拉起（内部端口 19000–19099，
   占位后异步探测，就绪判定与子进程退出竞速）→ 转发。
5. **回收**：子进程空闲 N 分钟且无在途请求 → 结束；下次请求重拉。

## 里程碑

| 阶段 | 内容 | 验收 |
| --- | --- | --- |
| M1 | 自检 + 注册 + 配置/登记表 | 缺依赖能准确报出；注册只问数据目录 |
| M2 | 服务骨架 + 转发 + 懒启动 | 两个实例并发 `initialize` 都通，profile 不同 |
| M3 | 实例 API + 管理页 | 页面能建、改名、删，列表状态准确 |
| M4 | 生命周期：回收、日志、异常清理 | 停掉再访问能重拉；服务重启不留孤儿进程 |
| M5 | SKILL.md + 端到端验收 | 冷启动全流程一次跑通 |

## 验收标准

1. 空环境下自检准确指出缺什么，并给出安装命令。
2. 注册只需要用户给一个数据目录。
3. 两个实例的地址并发请求都能启动，且 `--user-data-dir` 不同。
4. 管理页能创建、改名、删除实例，列表显示运行状态与占用。
5. 实例停止后再次请求自动重拉，响应在数秒内返回。
6. 删除实例后，`profiles/<id>` 与 `instances.json` 都不残留。
7. 服务被强制结束后重启，不残留旧子进程。

## 进度

| 阶段 | 状态 | 证据 |
| --- | --- | --- |
| M1 | 完成 | 未注册时自检准确报缺、退出码 1；`init` 只问数据目录；`status` 回读配置与实例 |
| M2 | 完成 | 两个实例并发 `initialize` 均 200；内部端口 19000/19001 不撞；子进程 `--user-data-dir` 各自独立 |
| M3 | 接口完成 | 建 / 改 / 删 / 启停已验证；页面是临时版，待按 `blockfirst-ui` 重做 |
| M4 | 完成 | 4s 空闲阈值下 8s 后子进程被回收；强杀服务留下孤儿，重启服务后清理干净 |
| M5 | 进行中 | `SKILL.md` 与 `pyproject.toml` 已写；端到端一次跑通待做 |

**核心链路已验证**：`browser_navigate` 真的拉起 Chrome 并加载页面（标题 `Example Domain`），
profile 落在 `profiles/<实例ID>`；两个不同地址各自独立（两个子进程、两份 profile、各一份 Chrome）。

**并发语义**：一个实例同一时间只服务一条在用会话。第二个客户端能握手，但真正操作浏览器时收到
`Browser is already in use`；停掉实例后即可接管。要并发就开两个实例。

## 风险

- **手写 HTTP**：keep-alive、chunked、请求体读取是主要翻车点，需要按「转发字节、不改写内容」的方式实现并单独验 SSE。
- **端口竞态**：并发首请求可能让两个实例选中同一内部端口（此前踩过），端口必须先占位再探测。
- **路由冲突**：随机 ID 必须与 `/api`、静态资源前缀隔离。
- **Windows 进程树**：结束子进程要连带其下的 Chrome，用 `taskkill /T /F`。
- **管理页与 MCP 同端口**：页面请求不得被当成实例 ID，反之亦然。
