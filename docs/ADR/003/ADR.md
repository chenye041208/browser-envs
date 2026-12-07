# ADR 003：版本发布与 SKILL 分发

- 状态：草案
- 日期：2026-12-07

## 背景

这个 SKILL 要交付到别的机器上，由那边的智能体装好、跑起来。使用者该拿到的是**一条地址**：
下载、解压、`python -m benv check`，不用 pip、不用 venv。

但仓库里同时住着交付物和开发物：

- 交付需要：`SKILL.md`、`pyproject.toml`、`benv/`（根 2 个入口文件 + `backend/` 下 9 个模块 + `frontend/` 下 9 个静态文件），共 22 个文件
- 只需要留在仓库里：`docs/`、`tests/`、`.agents/`、`.gitignore`、`.gitattributes`

这带来两个具体障碍：

1. GitHub 的自动归档（`/archive/refs/tags/<tag>.zip`）只能导出整个仓库，无法按子集生成。
2. `benv/__pycache__/` 下有 `cpython-313` 的 `.pyc`，记录了绝对路径和解释器版本，
   进分发包会在换机器或换 Python 版本时加载到不匹配的字节码。

## 决策

1. **发布物是一个 zip 附件**，内容固定为 22 个文件：`SKILL.md`、`pyproject.toml`、
   `benv/` 根 2 个入口文件、`benv/backend/` 下 9 个模块、`benv/frontend/` 下 9 个静态文件
   （`index.html`、`css/` 下 `tokens.css`、`layout.css`、`list.css`、`controls.css`，
   `js/` 下 `app.js`、`api.js`、`ui.js`、`dialogs.js`）。
   静态资源不能省——服务端要靠它渲染管理页，缺了 `serve` 起来是白屏。
2. **版本用 Git tag 标识**，形如 `v0.1.0`，语义化版本。
   `0.x` 阶段 MINOR 位可承载破坏性改动、PATCH 只修缺陷；
   升到 `1.0.0` 的含义是 CLI 参数与配置文件格式稳定。
3. **附件由 `git archive` 裁剪生成**，固定加一层 `browser-envs/` 前缀：

   ```powershell
   git status --porcelain   # 必须为空：git archive 只打已提交内容
   git archive --format=zip --prefix=browser-envs/ -o dist/benv-skill-0.1.0.zip HEAD SKILL.md pyproject.toml benv
   tar -tf dist/benv-skill-0.1.0.zip   # 验收：应只剩 22 个文件
   ```

   选 `git archive` 而不是 `Compress-Archive` 的实质理由：前者按提交树打包，
   被 `.gitignore` 排除的 `__pycache__/` 天然进不来；后者抓磁盘，要靠人工清理，漏一次就发出带旧字节码的包。
   输出到 `dist/` 是因为它已在 `.gitignore` 里，不会污染 `git status`。
4. **产物名固定为 `benv-skill-<版本>.zip`，内层目录固定为 `browser-envs/`**。
   内层目录与仓库名解耦，仓库改名不影响包的内部结构；
   外层加这一层是为了让解压结果本身就是一个可整体放置的 skill 目录，而不是散落 22 个文件。
5. **下载地址形态**：

   ```
   https://github.com/<OWNER>/<REPO>/releases/download/v0.1.0/benv-skill-0.1.0.zip
   ```

   地址里的 tag 一旦推送即冻结，之后改主分支、改写历史都不影响它指向的树。
6. **仓库必须 public**。私有仓库的归档与附件地址都需要登录态，
   别人粘到浏览器里只会得到 404——"一个地址直接下载"在私有仓库上不成立，没有第二种办法。
7. **不走 PyPI**。本项目 `dependencies = []`、纯标准库，解压即可运行；
   PyPI 只增加一个不可逆环节（同版本号不可重传）和对账号的依赖，对"下载即用"没有增益。

## 备选方案

- **整仓自动归档**：零配置，但会把 `docs/`、`tests/`、`.agents/` 一起给出，无法裁剪。否决。
- **发 PyPI**：要维护账号、要在 TestPyPI 演练、要担心 wheel 里 `benv/frontend/*` 没打进去；
  分发给的是"要装 SKILL 的人"，不是"要 import benv 的人"。否决。
- **用 `dist` 分支只放交付物**：地址可用，但内容要与主分支人工同步，分支与 tag 容易错位。否决。
- **`Compress-Archive` 直接打磁盘**：需手工排除 `__pycache__`，且产物随磁盘状态漂移。否决。
- **不加外层目录、直接平铺**：解压会把文件散在当前目录，使用者的 skills 目录里多出 22 个条目。否决。

## 后果

**好处**

- 使用者拿到一条地址，不用 pip、不用 venv、不用管 Python 依赖。
- 地址被 tag 冻结，指向确定的树；发布物与源码提交严格一一对应。
- 打包只依赖 git 本身，没有构建步骤，本地手工发和在 CI 里发是同一条命令。

**代价**

- 每发一版要手工跑一次打包并上传附件；tag 与附件是两个动作，可能只做了其中一个。
- 版本号出现在三个独立位置：tag、附件文件名、`pyproject.toml` 与 `benv/__init__.py`，需人工对齐。
- 仓库名进入下载地址，仓库一旦改名，旧地址失效。

**约束**

- 打包前工作区必须干净；`git archive` 只打已提交内容，未提交的改动不会进包。
- tag 必须与 `pyproject.toml`、`benv/__init__.py` 的版本号一致。
- 分发包内不得出现 `__pycache__/`、`.pyc`、运行数据目录，或任何凭据。
- 包内行尾由 `.gitattributes` 决定：`git archive` 按工作区规则做行尾转换，本仓的 `text=auto eol=lf`
  保证包里是 LF；去掉这条规则后，`core.autocrlf=true` 的机器会把 CRLF 打进包。
- 新增交付所需文件时（例如以后加 `scripts/`），必须同步改本文第 3 条的打包路径清单，否则新文件不会进包。

## 待定

- **仓库名与 owner**：未定。定下来之前无法写出要放进 `SKILL.md` 的具体下载地址。
- **是否在 0.1.0 首次发布时就自动化**（tag 触发 workflow 生成并挂载附件），还是先手工发一版、
  看清流程后再决定。倾向后者：先手工，等第二个使用者出现再上 workflow。
- **版本号是否收敛为单一来源**：用 `dynamic = ["version"]` + `[tool.setuptools.dynamic]`
  让 `pyproject.toml` 从 `benv/__init__.py` 读取，消除两处不同步的风险。

## 变更记录

- 2026-12-07 初稿：确定以 Release 附件作为唯一分发形态；明确 15 个文件的范围、public 仓库前提，
  以及与 PyPI、整仓归档、dist 分支的取舍。
- 2026-12-07 目录整理：`benv/` 下分 `backend/`（9 个模块）与 `frontend/`（3 个静态文件），
  发布物 15 → 16 个文件（backend 多一个 `__init__.py`）。
- 2026-12-07 随 ADR-004 拆分前端：`frontend/` 由 3 个静态文件拆为 9 个（`index.html`、
  4 个 CSS、4 个 JS 模块），发布物 16 → 22 个文件；打包命令与路径清单不变。
- 2026-12-07 前端资源分目录：CSS 移入 `frontend/css/`、JS 移入 `frontend/js/`，`index.html` 留在
  根目录；文件数与打包命令不变，静态路由改为只认 `css/*.css` 与 `js/*.js`。
- 2026-12-07 本机验证（证据见 [PLAN.md](PLAN.md)）：隔离仓生成 `dist/benv-skill-0.1.0.zip`，
  22 个文件、`browser-envs/` 前缀、无 `__pycache__`；解压后 check/init/serve/管理页/MCP 全通。
  同时把 `package-data` 补成 `frontend/*`、`frontend/css/*`、`frontend/js/*`（否则 pip 安装形态管理页白屏），
  并把「包内行尾随 `.gitattributes`」写进约束。tag 与 Release 附件未做，仓库 owner/name 仍待定。
