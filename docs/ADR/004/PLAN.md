# 开发方案 004

对应决策：[ADR.md](ADR.md)。这里只写怎么实现、验证了什么、哪些地方有例外。

## 模块与顺序

| 模块 | 内容 | 执行 | 状态 |
| --- | --- | --- | --- |
| M1 后端前置 | 删除只删实例自己的 profile；静态资源改成 `css/`、`js/` 两条目录规则；两个回归脚本 | 主会话 | 完成 |
| M2 前端 | `benv/frontend/` 九个文件，替换临时页 | coder-frontend | 完成 |
| M3 集成验证 | 真实服务 + 真实浏览器跑主流程与异常态 | 主会话 | 完成 |
| M4 文档 | ADR-003 / ADR-004 / README 同步 | 主会话 | 完成 |

## 前端文件

单文件「非空非注释行」≤ 350；`index.html` 在 `benv/frontend/` 根下，CSS 与 JS 分到 `css/`、`js/` 两个子目录。

| 文件 | 职责 | 行数 |
| --- | --- | --- |
| `index.html` | 骨架、内联 SVG sprite、四个样式表、`type=module` 入口 | 312 |
| `css/tokens.css` | 设计 token、reset、基础排版、图标、焦点、动效关键帧、减少动效 | 236 |
| `css/layout.css` | 外壳、页头、自检提示条、列表容器头、页脚与页头/页脚响应式 | 198 |
| `css/list.css` | 列表头、行、状态、地址、最近请求、行内详情、骨架、空态、错误态与列表响应式 | 253 |
| `css/controls.css` | 按钮、弹窗与表单、校验、删除确认、成功态、自检列表、toast 与弹窗响应式 | 248 |
| `js/app.js` | 状态、轮询、刷新、错误重试、事件分发、渲染调度、自检时机 | 346 |
| `js/api.js` | fetch 封装、超时、错误码转中文 | 88 |
| `js/ui.js` | 转义、时间、地址与客户端配置、日志目录、行/详情增量渲染、toast、剪贴板 | 263 |
| `js/dialogs.js` | 原生 `<dialog>` 焦点与进退场；新建、编辑、删除、自检四个弹窗 | 300 |

## 页面约定（实现口径）

- 列表每 5 秒 `GET /api/instances`；页面隐藏暂停、恢复立即刷新；轮询只改数据，不重建行、不丢展开与焦点。
- `/api/health` 只在页面加载、手动刷新、启动失败后、自检弹窗「重新检查」时请求；轮询不带 health。
- 地址按当前访问地址生成（`0.0.0.0` 回落 `127.0.0.1`），API 的 `url` 只作兜底展示；客户端配置为 `{"mcpServers":{"browser":{"url":"<地址>"}}}`。
- 整体自检状态按 `checks.every(ok)`；不使用恒为 true 的 `health.ok`，也不使用 health 的实例计数。
- 启动最长等 25 秒以上，失败就地给日志目录；删除必须勾选确认，勾选前按钮不可用。
- 八类状态：loading、empty、error+retry、disabled+原因、submitting+防重、result 实做；filter-empty（本轮无筛选）与 no-permission（本机无鉴权）不适用，页面不伪造。
- 用户数据只经 `textContent` 输出；状态不只靠颜色；`prefers-reduced-motion` 下无位移与缩放动画。

## 验证记录

**静态检查**

- 四个 JS 模块逐个 `node --check`：exit 0。
- 文件行数：见上表，全部 ≤ 350；注释 ≤ 100 行。
- `css/layout.css` / `css/list.css` / `css/controls.css` 里 `#hex`、`rgb()`、`hsl()`、`px` 字面量：0 命中（值都在 `css/tokens.css`）。
- `python -m py_compile benv/backend/server.py`：通过。

**回归脚本**

- `python tests/test_delete_instance.py`：删 A 后 B 的 profile 与登记仍在、A 的日志目录保留、越界 profile 不删、删未知返回 404。
- `python tests/test_static_assets.py`：只认 `frontend/css/*.css` 与 `frontend/js/*.js`，拒绝目录穿越、点开头与其它扩展名。

**真机验证**

`.tmp-004/verify_all.py`（本机临时脚本，未入库；目录被 `.gitignore` 的 `.tmp-*/` 覆盖）：自己起临时服务（端口 18930、数据目录 `.tmp-004/home`），用 Playwright 驱动系统 Chrome（无头）跑 84 项检查，结果 84/84 通过；截图在 [evidence/](evidence/)。

覆盖：loading 骨架与计数文案、空态与自检 5/5、新建校验与防重、成功态两个复制（剪贴板内容核对）、新行高亮与焦点、5 秒轮询且不带 health、行不重建/展开与焦点不丢、详情字段与配置、改名、真实启动（拉起 Chrome、端口与 PID、最近请求）、启动中连点只发一次请求、启动失败就地给日志目录并补一次自检、停止、双实例删除（确认勾选、磁盘 profile 只剩 B、日志保留）、停服后保留列表并提示、恢复后重试、首次加载失败面板与重试、820/390/720 无横向溢出、390 卡内详情与弹窗、Tab 顺序与视觉一致、Enter/Esc 与焦点归还、减少动效、正文与弹窗文本对比度 ≥ 4.5、无页面脚本错误与控制台错误。

截图：`01-empty-1440`、`02-create-success`、`03-detail-1440`、`04-running-1440`、`05-error-1440`、`05b-initial-error-1440`、`06-820`、`07-390`、`08-zoom200`、`09-390-detail`、`10-390-dialog`、`11-start-failed-1440`、`12-loading-1440`。

## 例外与边界

- `benv/backend/server.py` 约 378 行（既有 357 行已超上限，本轮为 css/js 静态目录规则净增约 21 行）。
  本轮不拆，避免把改动面扩大到转发与 HTTP 原语；升级路径是把请求读取与响应原语拆到独立模块。
- 对比度：`--ink-3` / `--ink-4` 比 demo 调深（`#71717a → #5f5f68`，`#a1a1aa → #6b6b74`），
  否则小字号正文在浅底上只有 4.4 / 2.6；其余 token 与 demo 一致。
- 820 档地址列改为整列换行（demo 的固定列宽在 820 会横向溢出），行高随地址增高，不再用省略号截断。
- 720 档面板副标题改成纵向堆叠而不是隐藏（三档不增删块）；「最近请求」前缀在窄档显示。
- 200% 缩放用 720px CSS 视口等价验证（1440 屏放大 200% 后的视口宽度），未改浏览器缩放档位。
- 启停进行中只禁用会改状态的操作（启停、重命名、删除），复制地址/配置仍可用。
- 不新增接口、字段、路由前缀与构建步骤；页面不做权限、鉴权、CSRF。
- 回归脚本直接 `python tests/...` 跑（本机 pytest 的 `tmp_path` 在沙箱下会被临时目录权限挡住）；
  脚本保留 `test_*` 命名，装了 pytest 也能收集。
- 本机 Web 宿主没有可控制的侧边栏浏览器，真机验证用 Playwright 驱动系统 Chrome（无头）；
  验证「启动」时实例会短暂拉起一个可见 Chrome 窗口，验证脚本结束前会停掉实例与服务。

## 进度

| 模块 | 状态 | 证据 |
| --- | --- | --- |
| M1 | 完成 | 删除只删 `profile` 本目录；两个回归脚本通过；静态路由白名单测试通过 |
| M2 | 完成 | 九个文件交付，行数、语法、token 自检通过（见上） |
| M3 | 完成 | `verify_all.py` 84/84；截图见 [evidence/](evidence/) |
| M4 | 完成 | ADR-003 交付 22 个文件；ADR-004 实现说明与变更记录；README 索引 |
