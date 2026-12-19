
<div align="center">
  <img src="src/snapstep/resources/icon.png" width="96" alt="SnapStep 图标" />
  <h1>SnapStep</h1>
  <p>把屏幕操作整理成清晰、可分享的步骤教程</p>
  <p>Record your screen and turn your workflow into a step-by-step guide.</p>
  <p>
    <a href="https://github.com/Felixssss-106/snapstep/actions/workflows/test.yml"><img src="https://github.com/Felixssss-106/snapstep/actions/workflows/test.yml/badge.svg" alt="Test" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT" /></a>
    <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+" /></a>
  </p>
</div>

SnapStep 在后台监听你的鼠标和键盘：点击、拖动、滚轮和常见导航键会自动成为步骤，输入的文本也会记录。
停止录制后，一份带序号截图的图文教程就生成好了 —— 支持 **Markdown / HTML / Word**，
可选接入大模型把文案写得更自然。**开源版 Scribe / Tango 平替，数据完全保存在本地。**

![SnapStep v0.3.0 编辑器](docs/screenshots/snapstep-editor-v030.png)

v0.3.1 支持在「设置 → 界面语言」切换简体中文 / English，保存后立即生效。
Choose Chinese or English under Settings → Interface language, then save to apply.

![SnapStep v0.3.1 English editor](docs/screenshots/snapstep-editor-v031-en.png)

---

## ✨ 特性

- **一键录制**：系统托盘常驻，全局快捷键 `Ctrl+Alt+S` 随时开始/停止；可拖动悬浮胶囊显示计时与步数
- **暂停 / 继续**：`Ctrl+Alt+P` 暂停录制，跳过无关操作，托盘菜单与胶囊均可操作
- **步骤备注**：`Ctrl+Alt+N` 在录制中途插入一条备注步骤，输入期间自动暂停
- **记录常用操作**：左/右/中键点击、拖动、滚轮、回车、Tab、方向键，以及 `Ctrl+S` 等组合键都可成为步骤，输入文本自动记入步骤
- **自动截屏标注**：先留出界面响应时间，再连续检查画面稳定状态，点击处自动画高亮圈 + 步骤序号；尽量读取控件名称写进文案
- **录制后整理**：深色剪辑工作台，拖动时间轴选帧，放大预览，拖动目标标记，直接改标题/说明，替换或补拍截图，框选打码，撤销修改
- **四种导出**：Markdown（贴 wiki/仓库）、HTML（单文件内嵌截图，直接发人）、Word（正式文档）、PDF（打印）
- **敏感信息打码**：导出时自动隐藏手机号、邮箱、身份证、银行卡
- **AI 文案（可选）**：支持 OpenAI 与 Anthropic API 协议，填写 Base URL、模型和 API Key 即可；可开启视觉读截图
- **讲解转写（可选）**：会话目录放入录音，安装 faster-whisper 后自动转写进教程导语
- **团队模板**：自定义 HTML 模板目录 + 页脚团队署名
- **零配置可用**：不配 AI 也能用，本地模板自动生成每步文案
- **隐私优先**：本机处理，无任何遥测；隐私模式一键停止截屏；密码框输入自动隐藏（尽力检测）

### 全局快捷键

| 快捷键 | 作用 |
|---|---|
| `Ctrl+Alt+S` | 开始 / 停止录制 |
| `Ctrl+Alt+P` | 暂停 / 继续录制 |
| `Ctrl+Alt+N` | 添加一条步骤备注 |

三组快捷键都可以在设置里改；注册失败时自动退回 pynput 监听，再失败则托盘菜单仍可录制。

## 📦 安装

**Windows（推荐）**：从 [Releases](https://github.com/Felixssss-106/snapstep/releases) 下载 `SnapStep.exe`，双击即用。

**pip**：

```bash
pip install snapstep        # PyPI 正式包
pip install git+https://github.com/Felixssss-106/snapstep.git   # 或直接从源码安装
snapstep          # 启动托盘 GUI
```

**从源码**：

```bash
git clone https://github.com/Felixssss-106/snapstep.git
cd snapstep
pip install -e ".[dev]"
pytest            # 跑测试
```

## 🚀 快速开始

### 托盘 GUI（默认）

启动后托盘出现图标：

1. 按 `Ctrl+Alt+S`（或托盘菜单「开始录制」）
2. 像平常一样操作 —— 点击、拖动、滚轮、回车、Tab、方向键和常见组合键会自动成为步骤；需要时按 `Ctrl+Alt+P` 暂停、`Ctrl+Alt+N` 加备注
3. 再按 `Ctrl+Alt+S` 停止，等待提取画面。选中左侧步骤，在底部拖动时间轴，使用左右方向键逐帧微调，应用所选画面。
4. 切换「大图选帧」放大检查，拖动红色标记对准目标。在「教程校对」修改说明、检查中文输入结果、给敏感区域打码。
5. 点击「完成并导出」生成教程。要稍后继续，点击「保存草稿」，从托盘「最近的教程 → 继续编辑上次录制」重新打开。异常退出后也可从这里恢复已保存的步骤。

在录制设置里可调整悬浮窗不透明度和自动避让。按住 `Ctrl` 可暂时固定悬浮窗。

托盘菜单里的「最近的教程」列出最近 3 个会话，点击即打开对应会话目录。

### 命令行

```bash
snapstep record                     # 录制，回车结束，自动导出
snapstep record --format md --no-ai # 指定格式、跳过 AI
snapstep export ~/.snapstep/sessions/20260912-101010 -f all   # 导出已有会话
snapstep config set api.base_url https://your-api-host/v1  # 命令行改配置
snapstep demo                       # 不录制，直接生成一份示例教程验证安装
```

## 🤖 AI 文案配置

设置窗口的「AI 文案」页签可以选择协议并填写 Base URL、模型和 API Key
（密钥只保存在本机配置文件中，设置页与 CLI 输出都会遮罩）。命令行等价写法：

```bash
snapstep config set api.protocol openai  # 或 anthropic
snapstep config set api.base_url https://your-api-host/v1
snapstep config set api.model your-model-name
snapstep config set api.api_key 你的key
```

| 协议 | 请求路径 | Base URL 示例 |
|---|---|---|
| OpenAI 协议 | `/chat/completions` | `https://your-api-host/v1` |
| Anthropic 协议 | `/v1/messages` | `https://your-api-host` |

不配置或调用失败时自动退回本地模板文案，**教程永远能生成**。

## 🔒 隐私设计

- 截图、文案、导出全部在本机完成；只有你主动配置了 AI 才会把**操作文字摘要**发给该 API
- 默认全程录制所有屏幕，原始录像 `recording.mkv` 保存在本机会话目录。截图打码后，原录像和原图仍含原始内容。分享前请检查成品，保留原录像才能重新选帧。
- 「隐私模式」：完全不截屏，只记录步骤文字
- 「密码隐藏」：通过 Windows UI Automation 尽力识别密码框，其中的键入以 `••••` 代替
- 导出时自动打码文字中的手机号/邮箱/身份证/银行卡（可在设置关闭）
- 「AI 视觉读截图」默认关闭：关闭时只发操作文字摘要，打开后才上传截图
- `snapstep config` 不再回显 API Key 原文，只显示是否已设置
- API 端点仅允许 http/https，并阻止云元数据地址与重定向，防止密钥被转发
- 配置与数据都在 `~/.snapstep/`，删掉目录即彻底清除

## 🆚 与在线 SaaS 工具对比

| | SnapStep | Scribe / Tango |
|---|---|---|
| 价格 | 免费开源（MIT） | 免费档限步数，完整功能按席位付费 |
| 数据 | 全程本机 | 操作录屏上传云端 |
| 离线 | 完全可用（无 AI 模式） | 不可用 |
| 导出 | Markdown / HTML / Word / PDF | 受付费档限制 |
| AI | 自带 key，任意 OpenAI 兼容模型 | 内置不可换 |
| 平台 | Windows | 浏览器扩展 |

## 🗺 Roadmap

下一功能版本计划为 **v0.4.0**，优先完善 Windows 离线录制、操作识别和教程整理。详细范围和验收标准见 [下一版推进计划](docs/NEXT_VERSION_PLAN.md)。

- [ ] 控件边界高亮与操作结果识别，覆盖勾选、多选、选中文字、缩放和拖动
- [ ] 改善选帧时机、中文输入结果、连续滚动合并及新手文案
- [ ] 完成长录制、多屏、中断恢复和性能基线验证
- [ ] 教程首页、草稿管理、搜索及继续编辑
- [ ] 截图范围选择、区域和文字标注、原录像管理
- [ ] 本地内容输出模板与结构化步骤分享，按阶段验收安排交付

欢迎通过 [Issues](https://github.com/Felixssss-106/snapstep/issues) 提交反馈和功能建议。

## 🧪 开发

```bash
pip install -e ".[dev]"
pytest                       # 测试
ruff check src tests scripts # lint
python scripts/make_icon.py  # 重新生成应用图标
python scripts/make_icons.py # 从 design/shadcn 重新导出界面图标
pyinstaller snapstep.spec    # 本地打包 exe
```

架构速览：`recorder.py`（pynput 钩子 + 事件聚合）→ `capture.py`（mss 截屏 + Pillow 标注）
→ `writer.py`（AI/模板双路文案）→ `export/`（md/html/docx/pdf）→ `ui/`（托盘、整理窗口、设置）。
`ui/theme.py` 保存设计令牌（shadcn Nova 预设）的浅色/深色两套 QSS；`recents.py` 提供最近会话列表。
核心逻辑不依赖输入钩子与 Qt，纯逻辑可单测。

## 🤝 贡献

Issue / PR 都欢迎。提交前请跑通 `pytest` 和 `ruff check`。

## License

[MIT](LICENSE)
See the Chinese sections above for full docs — the UI is Chinese-first,
and English UI is on the roadmap. English issues/PRs are welcome!
