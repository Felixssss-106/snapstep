# SnapStep 界面改版设计交接（B + C 融合方案）

> 给负责后端的 agent。这份文档自成一体，不需要先看预览页也能开工。
> 设计预览在 `design/shadcn/`，交接日期 2026-12-13。

## 1. 一句话结论

SnapStep 保持**纯托盘应用，不做主窗口**。录制的入口是托盘菜单 + 右上角一个可交互的悬浮胶囊；停止录制后进入**文档式整理窗口**（左胶片条选步骤，右边直接在文档里改文字和打码）；导出完成后用右下角 toast 收尾；设置以**对话框**直接开在桌面上。

这是把第一轮方向 B（专注：无主窗口、胶囊 + 托盘、胶片条）和方向 C（文档感：教程文档就是产品）融合后的结果，视觉按 shadcn/ui 当前默认预设 Nova 重做。主窗口方案（`home.html` / `editor.html` / `settings.html` / `desktop.html` 及其截图）已作废，文件还留在磁盘上，但不属于本次交付。

## 2. 范围

**在范围内**

- 托盘菜单、悬浮胶囊、备注弹层
- 文档式整理窗口
- 导出完成的 toast
- 设置对话框（四页签）

**不在范围内**

- 主窗口 / 首页 / 教程列表页
- 录制器、导出器、AI 文案、隐私打码等既有逻辑的算法改造（除非第 6 节明确要求）
- 浅色 / 深色以外的主题

## 3. 流程与状态

```
待机 ──开始录制──▶ 录制中 ⇄ 已暂停
                      │  （暂停期间可开备注弹层，输入时自动暂停）
                      ▼ 停止录制
                 文档式整理窗口 ──完成并导出──▶ 导出完成 toast
                      │  └──跳过整理──▶ 直接导出
                      ▼
                    待机
```

三个桌面状态（预览页 `bc-desktop.html` 用 `?state=rec|idle|done` 切换）：

| 状态 | 桌面上有什么 | 托盘菜单 |
|---|---|---|
| 录制中 | 右上角胶囊 | 顶部一行状态说明；暂停 / 备注可用 |
| 待机 | 什么都没有 | 顶部只有产品名；暂停 / 备注不显示 |
| 导出完成 | 右下角 toast | 菜单和胶囊都已收起 |

## 4. 设计令牌（Nova 预设）

数值取自 shadcn-ui/ui 仓库的 `apps/v4/registry/themes.ts`（neutral 主题）与 `apps/v4/registry/styles/style-nova.css`。预览里的等价 CSS 在 `design/shadcn/assets/shadcn.css`，落地时照抄成 QSS 变量即可。

**颜色（浅色 / 深色，oklch）**

| 令牌 | 浅色 | 深色 | 用途 |
|---|---|---|---|
| background | oklch(1 0 0) | oklch(.145 0 0) | 窗口底色 |
| foreground | oklch(.145 0 0) | oklch(.985 0 0) | 正文 |
| card | oklch(1 0 0) | oklch(.205 0 0) | 文档页 |
| popover | oklch(1 0 0) | oklch(.205 0 0) | 菜单 / 弹层 / toast |
| primary | oklch(.205 0 0) | oklch(.922 0 0) | 主按钮、步骤序号 |
| primary-foreground | oklch(.985 0 0) | oklch(.205 0 0) | 主按钮文字 |
| muted | oklch(.97 0 0) | oklch(.269 0 0) | 次要底色、选中态 |
| muted-foreground | oklch(.556 0 0) | oklch(.708 0 0) | 说明文字 |
| border / input | oklch(.922 0 0) | oklch(1 0 0 / 10%) | 边线、输入框 |
| ring | oklch(.708 0 0) | oklch(.556 0 0) | 聚焦环 |
| destructive | oklch(.577 .245 27.325) | oklch(.704 .191 22.216) | 危险操作 |

**品牌色（两个主题共用）**

- 录制红 `#F53F3F`：录制圆点、步骤序号标记、导出模板里的标记圈。
- 图标蓝 `#2F6FED`：应用图标底色（待机态）。

**尺寸**

- 圆角基准 `--radius: 0.625rem`（10px）。按钮 / 输入 8px（`--r-md`），卡片 / 对话框 14px（`--r-xl`），小圆角 6px（`--r-sm`）。
- 控件高度：默认 32px，sm 28px，xs 24px，lg 36px。
- 聚焦环：3px，`color-mix(ring 50%, transparent)`。
- Switch：32 × 18.4px，滑块 16px。
- 字体：Nova 预设用 Geist，本机未安装，回退 Segoe UI / 微软雅黑；等宽用 Geist Mono，回退 Cascadia Mono / Consolas。
- 图标：Lucide（ISC），预览里已取好 43 个真实路径（`assets/icons.js`）。

**未核实**：toast 宽度 356px 取自 Sonner 的默认值，shadcn 仓库文件里没有写这个数，落地时按实际观感定即可。

## 5. 逐屏规格

尺寸单位 px。圆角、字号、颜色一律查第 4 节的令牌。

### 5.1 桌面：悬浮胶囊（录制中 / 已暂停）

位置：屏幕右上角，距右 16、距上 16。形状：胶囊（圆角 999px），高 40，底色 popover，1px 细环 + shadow-lg，内容不换行。

从左到右：

1. 状态圆点 8px，录制红 `#F53F3F`，外圈 3px 的 22% 透明红晕；已暂停时换成 muted-foreground，无晕。
2. 已暂停时在圆点后加文字「已暂停」（13px，500 字重）。
3. 计时 `02:14`（等宽字体，13px，500 字重）。
4. 步数 `7 步`（12px，muted-foreground）。
5. 竖分隔线（1 × 16px，border 色）。
6. 三个图标按钮（28 × 28，ghost）：暂停 / 继续、添加备注、停止。停止用 destructive（浅红底 + 红字）。

按钮的 tooltip 文案：暂停录制（Ctrl+Alt+P）／继续录制（Ctrl+Alt+P）／添加备注（Ctrl+Alt+N）／停止录制（Ctrl+Alt+S）。

胶囊要可拖动，拖动后记住位置。**现状是点击穿透的纯文字标签**（`tray.py` 的 `Overlay`，`Qt.WindowTransparentForInput`），改成可交互后要自行处理拖动与点击穿透的取舍。

### 5.2 桌面：备注弹层

从胶囊的「添加备注」按钮下方弹出，宽 320。内容：

- 标题「添加备注」（14px，500 字重）
- 多行输入框，占位文字「备注会作为独立步骤插入教程。」
- 说明「输入期间录制自动暂停，关闭后继续。」（12px，muted-foreground）
- 右下角按钮：取消（ghost，sm）／添加（primary，sm）

**现状**用 `QInputDialog.getMultiLineText`（`tray.py:275`），逻辑（自动暂停 → 输入 → 插入 → 恢复）可以原样保留，只换外观。

### 5.3 桌面：托盘菜单

宽 232，圆角 8，底色 popover，1px 细环 + shadow-md，内边距 4；条目高 28，圆角 6，hover 用 accent；快捷键文字 12px、muted-foreground、右对齐。

**9 个菜单项全部保留，顺序不变**：

| # | 条目 | 待机 | 录制中 | 备注 |
|---|---|---|---|---|
| 1 | 开始录制 / 停止录制 | 显示「开始录制」 | 显示「停止录制」 | 文案切换，现状已有 |
| 2 | 暂停录制 / 继续录制 | 不显示 | 显示 | 现状是禁用，设计改成隐藏 |
| 3 | 添加备注… | 不显示 | 显示 | 同上 |
| — | 分隔线 | | | |
| 4 | 最近的教程 ▸ | 显示 | 显示 | **新增**，见下 |
| — | 分隔线 | | | |
| 5 | 设置… | 显示 | 显示 | 录制中点击提示「录制中，请先停止再修改设置」，现状已有 |
| 6 | 检查更新 | 显示 | 显示 | |
| 7 | 更新提示 | 有新版本才显示 | 同 | 现状是 QLabel 富文本，设计改成一行说明 + 链接 |
| — | 分隔线 | | | |
| 8 | 退出 | 显示 | 显示 | |

功能一项不少：原「打开会话文件夹」「导出上次会话」移进「最近的教程」子菜单，两个动作在子菜单里仍然可达。顶级条目因此从 9 条减到 8 条（录制中）/ 6 条（待机）；这两个数字都把「更新提示」算在内，而它只在有新版本时才出现，没有新版本时再各减 1 条。

菜单顶部一行状态说明：录制中显示 `SnapStep · 正在录制 02:14`，待机只显示 `SnapStep`（12px，muted-foreground）。

**新增：快捷键提示**。录制相关条目右侧显示快捷键（Ctrl+Alt+S / Ctrl+Alt+P / Ctrl+Alt+N）。现状菜单项不带快捷键文字，但三个快捷键本身已存在（`config.hotkey` / `pause_hotkey` / `note_hotkey`），提示文字应从配置读取，不要写死。

**新增：「最近的教程」子菜单**。宽 264，从父菜单左侧展开，条目高 40，左边 44px 缩略图，右边两行：标题（13px）+ 「3 步 · 今天 10:24」（12px，muted-foreground）。子菜单末尾是分隔线 + 「打开会话文件夹」+「导出上次会话」。预览里画了 3 条，落地时取最近 3 个会话。

### 5.4 桌面：导出完成 toast

位置：右下角，距右 16、距任务栏 16。宽 356，圆角 10，底色 popover，1px border，阴影 `0 4px 12px rgb(0 0 0 / .1)`，内边距 16。

- 左侧 `circle-check` 图标
- 标题「教程已导出」（13px，500 字重）
- 一行说明：文件名 · 导出目录，例如 `guide.html · D:\教程\SnapStep-20261213-102400`
- 两个按钮：打开文件夹（outline，sm）／关闭（ghost，sm）

几秒后自动淡出。**现状**用 `QSystemTrayIcon.showMessage` 系统气泡（`tray.py` 的 `_stop_recording` / `_export_last`），改成自绘 toast。

### 5.5 文档式整理窗口

窗口 1200 × 760，圆角 10，底色 background。结构自上而下：

**标题栏**（高 40）：图标 + `发布新文章 — SnapStep` + 最小化 / 最大化 / 关闭。

**工具条**（高 48，底边 1px border）：

- 左侧：文档名「发布新文章」（14px，500 字重）+ 元信息「3 步 · 今天 10:24 录制」（12px，muted-foreground）
- 右侧：跳过整理（ghost）／完成并导出（primary，带 download 图标）

**主体**（左右两栏，没有右侧属性栏）：

**左：胶片条**，宽 208，右边 1px border，内边距 8 / 6。

- 顶部一行：左「步骤」，右步数（12px，muted-foreground）
- 每条：缩略图 56px（圆角 6）+ 左上角序号圆点（16px，primary 底色，白字 10px）+ 标题（13px）+ 第二行说明（12px，muted-foreground）
- 选中态用 muted 底色，不加描边
- 底部**不放**任何按钮

**右：文档页**，宽 640，圆角 14，底色 card，1px 细环 + shadow-sm，内边距 24 / 32。内容自上而下：

1. 元信息行 `2026-12-13 10:24 · SnapStep v0.2.2`（12px，muted-foreground）
2. 文档标题 `发布新文章`（20px，600 字重）
3. 导语 `本文介绍如何在后台发布一篇新文章。`（14px，muted-foreground）
4. 步骤块，从上到下依次排列，可滚动

**步骤块（编辑态，即当前选中的那一步）**：

- 标题行：序号圆点（20px，primary 底色）+ 标题输入框（32 高，聚焦态 3px 环）+ 右侧三个图标按钮（上移 / 下移 / 删除这一步，28 × 28 ghost）
- 控件名称行：标签「控件名称」（12px，muted-foreground，宽 56）+ 只读输入框（28 高，宽 220）
- 说明行：多行文本框（14px）
- 截图：宽 576（16:9），圆角 8，1px 细环；拖动框选时画虚线选区
- 打码工具条：浮在截图右上角（距边 8），底色 popover，圆角 8，1px 细环 + shadow-md，内边距 4，从左到右：替换截图…（ghost sm）／补拍截图（ghost sm）／模式下拉「高斯模糊」／打码选区（primary sm）／撤销（ghost 图标）

**步骤块（非编辑态）**：只有一行序号 + 标题（15px，600 字重），其余内容折叠或随滚动出现。

**与现有代码的对应关系**（`src/snapstep/ui/session_editor.py`）：三个输入框仍是步骤标题 / 控件名称 / 步骤说明；上移 / 下移 / 删除步骤、替换截图… / 补拍截图 / 打码模式（高斯模糊、纯色遮挡）/ 打码选区 / 撤销截图修改、完成并导出 / 跳过整理，这些按钮**一个不增不减**，只是换了位置和外观。隐私模式（`allow_capture=False`）下截图相关按钮照旧禁用。

**设计里新增、代码里没有的**：

- 文档页的标题、导语、日期与版本行
- 胶片条第二行说明（「输入文字」「点击下拉框」「点击按钮」），需要由 `step.action` 和 `step.typed_runs` 派生
- 窗口从 920 × 650 放大到 1200 × 760

### 5.6 设置对话框

从托盘「设置…」直接打开，居中，宽 560（Nova 默认 384px 放不下设置行，这里放宽），圆角 14，底色 popover，1px 细环 + shadow-lg，内边距 16。遮罩：`rgb(0 0 0 / .1)` + 2px 模糊。

- 标题「设置」（16px）+ 说明「配置保存在 ~/.snapstep/config.json，录制中无法修改。」
- 页签（高 32，muted 底色，激活项 background + shadow-sm）：录制 / AI 文案 / 导出 / 关于
- 每行：左边标签（14px，500 字重）+ 说明（14px，muted-foreground），右边控件靠右，行内边距 8 / 0，行间距 24
- 页脚：muted/50 底色 + 顶边线，右对齐 取消（ghost）／保存（primary）

**18 项设置一屏看完，条目与现状一致**：

- 录制 7 项：全局快捷键、界面稳定等待上限、隐私模式、密码框输入自动隐藏、自动过滤无变化的无效点击、记录控件名称、记录快捷键步骤
- AI 文案 7 项：预设、协议、Base URL、模型、API Key、文案语言、AI 视觉读截图
- 导出 4 项：默认格式、导出目录、HTML 内嵌截图、自动打码敏感信息

**AI 页签顶部先给结论**：已配置时显示「已配置，教程文案将由 AI 生成／调用失败时自动退回本地模板文案，教程永远能生成。」；未配置时显示相反结论。对应 `Config.ai_enabled()`（base_url、api_key、model 三项齐全）。

**新增：「关于」页签**（`settings.py` 里没有）。三项：版本 + 检查更新按钮、数据目录 + 打开按钮、项目主页链接。

**没有加入口的配置项**：`export.team`、`export.template`、`capture.image_format` 现状在设置里就没有入口，设计也不加。

## 6. 后端需要提供或保持的契约

### 6.1 必须新增：最近会话列表

「最近的教程」子菜单需要一份最近会话列表，现状**没有**这个能力，只有 `tray.py` 的 `_find_last_session()`（取 `last_session_dir`，否则 `sorted(sessions_dir().glob("*/session.json"))[-1].parent`）。

建议新增一个函数，返回按时间倒序的最近 N 条（默认 3），每条至少包含：

| 字段 | 来源 | 用途 |
|---|---|---|
| 标题 | `Session.title`，为空时回退到会话目录名或「未命名教程」 | 子菜单第一行 |
| 步数 | `len(session.steps)` | 「3 步」 |
| 时间 | `Session.created_at`（ISO，秒精度），格式化成「今天 10:24」「昨天 18:02」「12月8日」 | 子菜单第二行 |
| 首张截图路径 | 第一个 `step.screenshot` 非空的步骤，相对会话目录 | 44px 缩略图 |
| 会话目录 | 目录路径 | 点击后打开 |

注意：会话目录名是 `%Y%m%d-%H%M%S`，重名时加 `-2`、`-3` 后缀（`recorder.py:112`），排序时按目录名即可。

### 6.2 必须决定：文案生成时机（**最关键的一处**）

设计里整理窗口一打开就能看到并修改 AI 文案，但**现状文案是在整理窗口关闭之后才生成的**：

```
tray._stop_recording()
  → recorder.stop_and_save()                     # 只有原始步骤，没有文案
  → SessionEditorDialog(...).exec()              # 整理窗口，title/description 还是 None
  → generate_and_export(session, session_dir, cfg)
      → apply_copy(session, TemplateWriter, ai)   # 文案在这里才生成
      → session.save(session_dir)
      → export_session(...)
```

三个选项，请后端定一个并告知：

1. **整理前先跑一次文案**（推荐）：在 `_stop_recording` 里、打开整理窗口之前调用 `apply_copy`，让整理窗口显示可编辑的初稿；用户改完再走 `generate_and_export`。注意 `apply_copy` 会改写 `step.title` / `step.description`，要避免整理后再被覆盖一次。
2. **整理窗口显示占位**：整理时显示「（整理后生成）」，用户只能改标题和说明的空白框，导出后再生成文案。设计稿不匹配，但改动最小。
3. **整理窗口内异步生成**：打开窗口后后台生成文案再填入。体验最好，但要处理生成中 / 失败两种状态，设计稿没有画。

选 1 或 3 时，整理窗口保存的 `title` / `description` 必须能覆盖 AI 初稿。

### 6.3 保持不变的既有契约

- 会话目录 `~/.snapstep/sessions/%Y%m%d-%H%M%S`，`session.json` 结构不变（`Session` / `Step` / `TypedRun`）。
- `generate_and_export(session, session_dir, cfg, fmt=None, use_ai=None, out_dir=None) -> (used, paths)`：`used` 是文案来源（`"ai"` 或模板 writer 名），`paths` 是导出文件列表。toast 的两行内容就从这里取。
- `export_session(...)` 支持 `md / html / docx / pdf`，`fmt="all"` 导出全部；默认输出到 `<会话目录>/export`。
- 配置 `~/.snapstep/config.json`，schema 版本 2，18 项设置对应的字段名不变。
- 快捷键：开始 / 停止优先 Win32 `RegisterHotKey`，暂停与备注走 pynput `GlobalHotKeys`，任何一路失败都退回托盘菜单。
- 单实例互斥体 `SnapStep_SingleInstance_Mutex`，不要动。

## 7. 现状 → 改动清单

| 位置 | 现状 | 设计 | 性质 |
|---|---|---|---|
| 悬浮提示 | 点击穿透的纯文字标签（`Overlay`） | 可交互胶囊，可拖动 | 改造 |
| 托盘菜单 | 9 项，暂停 / 备注待机时禁用 | 暂停 / 备注待机时隐藏；快捷键提示；「最近的教程」子菜单 | 改造 + 新增 |
| 备注输入 | `QInputDialog.getMultiLineText` | 胶囊下方弹层 | 改造（外观） |
| 整理窗口 | 920 × 650，表单式，列表 + 三个输入框 + 截图预览 | 1200 × 760，文档式，胶片条 + 文档页内联编辑 | 改造 |
| 导出完成通知 | `QSystemTrayIcon.showMessage` | 右下角自绘 toast | 改造 |
| 设置 | `QGroupBox` + `QFormLayout`，宽 460 | 四页签对话框，宽 560 | 改造 + 新增「关于」 |
| 文案时机 | 整理窗口关闭后生成 | 整理时即可编辑 | **待后端决定，见 6.2** |

## 8. Qt 落地要点

- 主题：QSS 里用第 4 节的令牌做变量，浅色 / 深色各一套；深色靠 `QPalette` 或整份 QSS 切换。
- 胶囊、toast：`FramelessWindowHint` + `WA_TranslucentBackground` 自绘，不要用系统托盘气泡。
- Switch 必须自绘，QSS 做不出滑块圆角。
- 菜单：`QMenu` + `addMenu()` 做子菜单；缩略图条目用 `QWidgetAction` + `QLabel`；菜单头部状态行同样用 `QWidgetAction`。
- 整理窗口：文档区用 `QScrollArea` + 自绘步骤块；框选沿用现有的 `QRubberBand`（`ScreenshotPreview` 已实现）；图标按钮用 `QToolButton` + SVG。
- 图标：预览里 `assets/icons.js` 已有 43 个 Lucide 路径，可直接转成 SVG 文件或 `QIcon`。
- 字体：Geist 本机未安装，落地时按 `Geist → Segoe UI Variable Text → Segoe UI → 微软雅黑` 回退。

## 9. 验收清单

- [ ] 待机时桌面上没有任何窗口或悬浮物；托盘菜单 6 条顶级条目（开始录制、最近的教程、设置…、检查更新、更新提示、退出），没有新版本时是 5 条。
- [ ] 录制中胶囊显示圆点、计时、步数、三个按钮；暂停后圆点变灰并显示「已暂停」，按钮变「继续」。
- [ ] 托盘菜单 9 个功能全部可达：打开会话文件夹、导出上次会话在「最近的教程」子菜单里。
- [ ] 「最近的教程」列出最近 3 个会话，标题、步数、时间、缩略图正确，点击能打开对应会话目录。
- [ ] 停止录制后进入文档式整理窗口，窗口 1200 × 760，两栏，胶片条底部没有按钮。
- [ ] 整理窗口的按钮与 `session_editor.py` 一一对应，没有多出来的，也没有少掉的；隐私模式下截图相关按钮禁用。
- [ ] 导出完成后出现右下角 toast，显示文件名和导出目录，「打开文件夹」能打开。
- [ ] 设置对话框四页签，18 项设置齐全，录制中打不开设置。
- [ ] 浅色和深色两个主题都按第 4 节的令牌渲染。
- [ ] 菜单里的快捷键提示文字来自配置，不是写死的。

## 10. 文件地图

预览（可直接用浏览器打开，`file://` 即可，无需构建）：

| 文件 | 内容 |
|---|---|
| `design/shadcn/index.html` | 总览页，可切浅色 / 深色，默认打开第一个画面 |
| `design/shadcn/bc-desktop.html` | 桌面三态：`?state=rec`（默认）／`idle`／`done` |
| `design/shadcn/bc-doc.html` | 文档式整理窗口 |
| `design/shadcn/bc-settings.html` | 设置对话框，`?tab=ai` 切到 AI 页签 |
| `design/shadcn/assets/shadcn.css` | 令牌与组件（QSS 的来源） |
| `design/shadcn/assets/screens.css` | 各屏版式 |
| `design/shadcn/assets/icons.js` | 43 个 Lucide 图标路径 |
| `design/shadcn/shots/bc-*.png` | 12 张截图，6 个画面 × 浅色 / 深色 |
| `design/shadcn/shoot.ps1` | 无头 Chrome 截图脚本 |

重新截图（PowerShell，一次一页）：

```powershell
& powershell -NoProfile -ExecutionPolicy Bypass -File design\shadcn\shoot.ps1 -Pages 'bc-doc.html?theme=dark' -Size '1280,800'
```

已作废、但仍留在磁盘上：`design/shadcn/home.html`、`editor.html`、`settings.html`、`desktop.html` 及其截图（主窗口方案），以及 `design/preview/`（第一轮三个方向）。本次交付不涉及它们。

## 11. 需要后端回复的问题

1. 文案生成时机选 6.2 里的哪一个？
2. 「最近的教程」点击一条之后要做什么：打开会话目录，还是重新进入整理窗口？
3. toast 停留多久、是否提供「撤销」？
4. 「关于」页签要不要做？如果不做，设置对话框就是三个页签。
