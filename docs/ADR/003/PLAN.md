# 开发方案 003

对应决策：[ADR.md](ADR.md)。这里只写本机怎么验证、验证了什么、哪些还差条件。

## 本机可做 / 需要条件

| 项 | 内容 | 状态 | 证据 |
| --- | --- | --- | --- |
| M1 版本与元数据 | 版本三处对齐；`package-data` 补 `frontend/css/*`、`frontend/js/*` | 完成 | `pkgdata_check.py` 11/11 |
| M2 打包 | 按 ADR 第 3 条生成 `dist/benv-skill-0.1.0.zip`，验收 22 个文件 | 完成 | `build_release.py` 12/12 |
| M3 分发包实跑 | 解压成独立 skill 目录，跑 check → init → serve → 管理页 → 实例 → MCP → 删除 | 完成 | `runtime_check.py` 50/50 |
| M4 tag + Release 附件 | 推 `v0.1.0` 触发 workflow：版本校验 → 打包 → 22 文件验收 → 挂附件 | 完成 | [run 47800662498](https://github.com/chenye041208/browser-envs/actions/runs/47800662498) |
| M5 SKILL.md 下载地址 | 写入 `chenye041208/browser-envs` 的具体地址 | 完成 | `SKILL.md`「来源与更新」 |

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

**发布自动化（`.github/workflows/release.yml`）**

推 `v*` tag 触发，四步：检出被打 tag 的提交 → 三处版本对齐（tag / `pyproject.toml` / `benv/__init__.py`）
→ 按 ADR 第 3 条 `git archive` 打包 → 按 ADR 第 1 条验收 22 个文件 → 挂同名 Release。
CI 只跑 git 与 python3，不装 Node / 浏览器；包内容清单用 `git ls-tree` 从提交树推出来，不另维护一份。

`v0.1.0` 试跑：五步全绿，推 tag 到附件可下载约 9 秒（[run 47800662498](https://github.com/chenye041208/browser-envs/actions/runs/47800662498)）。

`v0.1.1` 复验：同一 workflow 再跑一次全绿（[run 47806051091](https://github.com/chenye041208/browser-envs/actions/runs/47806051091)），
附件 `benv-skill-0.1.1.zip` 54 751 字节；匿名下载后与 tag `v0.1.1` 逐字节比对一致，装进全局库后从该目录起服务，health 5/5。

**Release 附件（匿名下载，6/6 通过）**

- 不带任何登录态 `GET .../releases/download/v0.1.0/benv-skill-0.1.0.zip` → 200，53 816 字节。
- 条目清单与 `git ls-tree v0.1.0 SKILL.md pyproject.toml benv` 完全一致：22 个文件 + 6 个目录条目。
- 每个条目字节与 `git show v0.1.0:<path>` 一致；无 `__pycache__`、`.pyc`、`docs/`、`tests/`、`.agents/`。
- sha256 `a4997497…4726` 与 GitHub 记录的 asset digest 相同。
- 用这份下载件解压成 skill 目录重跑完整流程：50/50（脚本同上，换的是下载件）。

## 例外与边界

- **打包前置条件已真跑**：提交后工作区干净，`git archive HEAD` 在本仓直接跑通（先本地、后 CI 各一次），
  隔离临时仓只是提交前的那一轮验证。
- **`git archive` 会按工作区规则做行尾转换**：隔离仓一开始漏了 `.gitattributes`，全局 `core.autocrlf=true`
  就把 CRLF 打进了包；补上本仓的 `* text=auto eol=lf` 后与工作区字节一致。这条已写回 ADR 的「约束」。
- **本机 pip 路径走不通**：Python 3.13 的 `tempfile` 给临时目录加了低完整性标签，DSH 沙箱下
  `bdist_wheel` 建临时目录后写入被拒，`pip wheel` / `pip install` 无法完成；因此安装形态改用
  `build_py`（不建临时目录）验证 `package-data`，没有真的 `pip install`。
- **MCP 只验证到 `initialize` + `tools/list`**：没有做真实页面导航；浏览器链路已由
  [ADR-004 的真机验证](../004/PLAN.md)覆盖，本轮只证明分发包里的代码能拉起子进程并转发。
- **验证脚本不入库**：在 `.tmp-003/`，被 `.gitignore` 的 `.tmp-*/` 覆盖，做法与 ADR-004 的 `verify_all.py` 一致。
- **CI 与本地环境不同**：runner 上 `core.autocrlf` 为 false，`.gitattributes` 的 `eol=lf` 同时生效，
  包内仍是 LF；workflow 的验收会挡住清单漂移，但 CI 不跑真机 MCP（那部分靠本机 50/50 的验证）。
- 服务是被 terminate 停的，`state/server.json` 有残留；下次 `serve` 会覆盖，子进程登记由 `clean_stale` 清理。

## 进度

| 模块 | 状态 | 证据 |
| --- | --- | --- |
| M1 | 完成 | `package-data` 覆盖 css/js；版本三处一致 |
| M2 | 完成 | 12/12；`dist/benv-skill-0.1.0.zip` 22 个文件 |
| M3 | 完成 | 50/50；解压后即可跑通全流程 |
| M4 | 完成 | 推 tag 触发 workflow 全绿，Release 附件匿名可下载 |
| M5 | 完成 | `SKILL.md` 已写具体下载地址 |
