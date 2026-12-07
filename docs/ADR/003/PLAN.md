# 开发方案 003

对应决策：[ADR.md](ADR.md)。这里只写本机怎么验证、验证了什么、哪些还差条件。

## 本机可做 / 需要条件

| 项 | 内容 | 状态 | 证据 |
| --- | --- | --- | --- |
| M1 版本与元数据 | 版本三处对齐；`package-data` 补 `frontend/css/*`、`frontend/js/*` | 完成 | `pkgdata_check.py` 11/11 |
| M2 打包 | 按 ADR 第 3 条生成 `dist/benv-skill-0.1.0.zip`，验收 22 个文件 | 完成 | `build_release.py` 12/12 |
| M3 分发包实跑 | 解压成独立 skill 目录，跑 check → init → serve → 管理页 → 实例 → MCP → 删除 | 完成 | `runtime_check.py` 50/50 |
| M4 tag + Release 附件 | 先提交、再打 `v0.1.0`；附件需要 public 仓库 | 未做 | 卡在仓库 owner/name（见 ADR「待定」） |
| M5 SKILL.md 下载地址 | 依赖 M4 | 未做 | 同上 |

## 验证记录

**打包（`python .tmp-003/build_release.py`，12/12 通过）**

- 版本：`pyproject.toml` 0.1.0 = `benv/__init__.py` 0.1.0 = `python -m benv --version`。
- 22 个交付文件都在工作区；`benv/` 下没有清单外文件。
- 本机工作区还有未提交改动，`git archive` 只打已提交内容，所以把 22 个文件复制到隔离临时仓提交，
  再在其中执行 ADR 第 3 条原文命令（`git archive --format=zip --prefix=browser-envs/ ...`）。
  临时仓归档前 `git status --porcelain` 为空，与真实发布的前置条件一致。
- 产物 `dist/benv-skill-0.1.0.zip`，53 607 字节；内层 22 个文件 + 6 个目录条目，前缀 `browser-envs/`。
- 无 `__pycache__`、`.pyc`、`docs/`、`tests/`、`.agents/`；包内字节与工作区逐个一致。

**分发包实跑（`python .tmp-003/runtime_check.py`，50/50 通过）**

解压到 `.tmp-003/skills/browser-envs`，命令 `cwd` 只在该目录内，`LOCALAPPDATA` 改到临时目录，
不碰本机真实注册（本机原本未注册）：

- `python -m benv --version` → `benv 0.1.0`；`check` 依赖 4 项全过、未注册返回 1。
- `init --home <临时目录>` 成功，注册指针写进 `LOCALAPPDATA\benv\home.txt`；`check` 5/5 返回 0。
- `serve`（改临时 `config.json` 端口 18932）正常启动并写 `state/server.json`。
- `GET /` 返回管理页 HTML，引用 `css/*.css` 与 `js/*.js`；8 个静态资源全部 200，
  `Content-Type` 正确，字节与包内文件一致（4 个 CSS + 4 个 JS）。
- 非白名单路径 404：`/js/nope.js`、`/css/nope.css`、`/favicon.ico`、`/js/../benv/backend/server.py`。
- `GET /api/health` → 5 项自检全过、计数 0；空名称建实例 400 `name_required`。
- 建实例 201，ID 12 位、地址 `http://127.0.0.1:18932/<ID>`、profile 目录已建；列表 / 改名为预期。
- `start` 拉起子进程（内部端口 19000）；`MCP initialize` 走通代理（Playwright 1.66.0-alpha-2026-11-18），
  `tools/list` 25 个工具（说明「包 → 服务 → 子进程」这条链在分发包里是通的）。
- `stop` / `DELETE` 成功，profile 随实例删除，列表回到空；未知实例 ID 返回 404 `unknown_instance`。
- 停服后端口释放，`state/children` 无遗留登记，`serve` 日志有启动横幅。

**安装形态（`python .tmp-003/pkgdata_check.py`，11/11 通过）**

按 `pyproject.toml` 里真实的 `packages` / `package-data` 跑 `build_py`，把产物当安装目录：

- `packages = ["benv", "benv.backend"]`，`package-data` 为 `frontend/*`、`frontend/css/*`、`frontend/js/*`。
- 安装目录里 9 个前端文件（1 个 HTML + 4 个 CSS + 4 个 JS）与 11 个 `.py` 都在。
- 用安装目录起服务，`GET /` 与管理页 CSS/JS 均 200（`SKILL.md` 提到的 pip 安装形态不会白屏）。

**回归**

- `python tests/test_static_assets.py`、`python tests/test_delete_instance.py`：均通过（本轮只改打包元数据）。

## 例外与边界

- **真实 `git archive` 未在本仓执行**：本机工作区未提交，产物由隔离临时仓生成，内容等价，
  但「打包前 `git status --porcelain` 必须为空」这条前置条件还没有被真跑过一次。
- **`git archive` 会按工作区规则做行尾转换**：隔离仓一开始漏了 `.gitattributes`，全局 `core.autocrlf=true`
  就把 CRLF 打进了包；补上本仓的 `* text=auto eol=lf` 后与工作区字节一致。这条已写回 ADR 的「约束」。
- **本机 pip 路径走不通**：Python 3.13 的 `tempfile` 给临时目录加了低完整性标签，DSH 沙箱下
  `bdist_wheel` 建临时目录后写入被拒，`pip wheel` / `pip install` 无法完成；因此安装形态改用
  `build_py`（不建临时目录）验证 `package-data`，没有真的 `pip install`。
- **MCP 只验证到 `initialize` + `tools/list`**：没有做真实页面导航；浏览器链路已由
  [ADR-004 的真机验证](../004/PLAN.md)覆盖，本轮只证明分发包里的代码能拉起子进程并转发。
- **验证脚本不入库**：在 `.tmp-003/`，被 `.gitignore` 的 `.tmp-*/` 覆盖，做法与 ADR-004 的 `verify_all.py` 一致。
- 服务是被 terminate 停的，`state/server.json` 有残留；下次 `serve` 会覆盖，子进程登记由 `clean_stale` 清理。

## 进度

| 模块 | 状态 | 证据 |
| --- | --- | --- |
| M1 | 完成 | `package-data` 覆盖 css/js；版本三处一致 |
| M2 | 完成 | 12/12；`dist/benv-skill-0.1.0.zip` 22 个文件 |
| M3 | 完成 | 50/50；解压后即可跑通全流程 |
| M4 | 未做 | 需提交 + tag + public 仓库 + 上传附件 |
| M5 | 未做 | 依赖 M4 的真实地址 |
