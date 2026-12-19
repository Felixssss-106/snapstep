# Changelog

所有显著变更记录在本文件。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.3.1] - 2026-12-19

在「设置 → 界面语言」选择 `简体中文` 或 `English`，保存后立即生效，重启后保留选择。

Select `简体中文` or `English` under Settings → Interface language, then save. The selection takes effect immediately and persists across restarts.

### Added

- 新增英文界面，覆盖设置、托盘菜单、录制悬浮窗、备注、编辑器、时间轴、最近教程及导出提示。
- 界面语言和教程文案语言分别保存，可在「AI 文案」页单独选择教程语言。已有配置默认使用中文界面。
- 增加与 v0.3.0 示例相同录制素材和剪辑布局的英文编辑器截图。
- Add an English interface for settings, the tray menu, recording controls, notes, the editor, the timeline, recent guides, and export notifications.
- Save the interface language and guide content language independently. Configure guide content under AI Writing. Existing installations default to Chinese.

### Fixed

- 英文按钮和字段标签按文字长度适配，步骤数量使用英文单复数，最近教程日期随界面语言显示。
- Adjust controls to fit English labels and localize step counts and recent guide dates.

![SnapStep v0.3.1 English editor](https://raw.githubusercontent.com/Felixssss-106/snapstep/v0.3.1/docs/screenshots/snapstep-editor-v031-en.png)

## [0.3.0] - 2026-12-18

Windows 用户下载 `SnapStep.exe`，打开后按 `Ctrl+Alt+S` 开始或停止。可在本机完成录制、选帧、校对和导出，无需 API Key。

默认录制所有屏幕。原始录像保留在本机会话目录，截图打码只影响编辑后的图片。分享前请检查导出成品。

### Added

- **全程录屏与选帧** 支持在时间轴上拖动、逐帧查看、放大画面并更换步骤截图。
- **深色编辑器** 提供剪辑工作台、大图选帧、教程校对三种视图。可拖动目标标记、编辑文字、补拍、打码、撤销和保存草稿。
- **录制恢复** 每 3 秒保存已有步骤，意外退出后从「最近的教程 → 继续编辑上次录制」恢复可用画面。磁盘空间不足时提示并尝试逐步截图。
- **悬浮窗** 新增不透明度和鼠标避让设置，按住 Ctrl 可临时固定位置。
- **本地教程** 简化桌面与文件夹操作说明，合并连续滚动，优先使用可读取的中文输入结果。
- **暂停 / 继续录制**：托盘菜单与悬浮胶囊均可暂停，暂停期间忽略鼠标、
  滚轮与键盘；`Ctrl+Alt+P` 全局热键
- **步骤备注**：`Ctrl+Alt+N` 或胶囊「添加备注」插入一条备注步骤，
  输入期间自动暂停，关闭后恢复
- **快捷键步骤**：`Ctrl+S`、`Ctrl+Shift+P` 等组合键记成独立步骤，
  写入会话与导出文案；可在设置关闭
- **控件名称**：Windows UI Automation 尽力读取点击/快捷键对应控件名，
  进入模板与 AI 文案；可在设置关闭
- **敏感信息打码**：导出时自动替换手机号/邮箱/身份证/银行卡
  （身份证与银行卡校验位不通过则原样保留，避免误伤订单号）
- **录制讲解转写（可选）**：会话目录放入录音（narration.wav 等），
  装了 faster-whisper 时自动转写并写入教程导语；也可用 narration.txt 手写
- **AI 视觉读截图**：开启后把每步截图发给支持视觉的模型生成控件描述，
  失败安静退回文字模板
- **PDF 导出**：Pillow 逐页渲染，无需额外依赖
- **团队模板**：可指定自定义 HTML 模板目录（内含 `guide.html.j2`），
  并在页脚显示团队署名
- **托盘界面重做**（shadcn Nova 预设）：可拖动悬浮胶囊（圆点/计时/步数/
  暂停/备注/停止）、浏览器式备注弹层、右下角导出完成 toast、
  「最近的教程」子菜单（标题/步数/时间，点击打开会话目录）、
  菜单快捷键提示从配置读取、待机时隐藏暂停/备注、新版本提示改为一行说明 + 链接
- **设置四页签**：录制 / AI 文案 / 导出 / 关于；AI 页顶部显示「已配置/未配置」
  结论；关于页含版本、检查更新、数据目录与项目主页
- **长教程** 按需加载步骤编辑控件，并行生成标注图。

### Fixed

- 关闭编辑器或按 Esc 时停止自动导出，修改可另存草稿。
- 重新导出时清理本程序上次生成的旧图和过期格式，替换失败时回滚。

- **CI（Linux）**：测试不再依赖 `ctypes.windll` 与真实桌面环境，
  平台相关测试加 `raising=False` / 假模块；Windows 断言强度不变
- **API Key 泄露**：`snapstep config list/get/set` 不再回显原文，
  只显示「已设置/未设置」；`set` 确认信息也不含密钥
- **HTML 注入**：Jinja 自动转义原先漏掉 `.j2` 模板文件，用户文案里的
  `<script>` 会被浏览器执行；已修正并用测试锁定
- **配置损坏**：字段类型错误、非对象根节点、损坏 JSON 均逐项回退默认值，
  不再让启动崩溃
- **AI 异常响应**：返回非 JSON / steps 非数组时不再中断导出，统一切回模板
- **重复导出覆盖**：同会话多次导出到自定义目录时按 `SnapStep-<时间戳>` /
  `-2`、`-3` 递增，互不覆盖
- **Qt 跨线程回调**：录制线程的事件经信号队列回主线程，不再直接操作控件
- **截图路径逃逸**：导出时拒绝会话目录外的截图路径

### Changed

- 版本号 0.2.2 → 0.3.0；README 功能表、快捷键表与路线图同步

## [0.2.2] - 2026-09-12

### Added

- **自定义导出目录**：设置里可指定导出目录（支持「浏览…」选择与 ~ 路径），
  录制/导出默认落到 `<导出目录>/SnapStep-<时间戳>/`，多次导出互不覆盖；
  CLI `export --out` 显式指定仍然优先

## [0.2.1] - 2026-09-12

### Fixed

- `snapstep demo` 默认输出目录改为 `~/snapstep-demo`：此前是相对当前目录的
  `snapstep-demo`，在 `C:\WINDOWS\system32` 等只读目录里运行会直接 PermissionError

## [0.2.0] - 2026-09-12

### Fixed

- **托盘菜单 QAction 被 GC 回收**：无 parent 的 QAction 在初始化返回后被回收，
  菜单实际只剩「开始录制」，用户无法打开设置/导出/退出。已为全部 QAction 挂载 parent
- 设置对话框按钮改为中文「保存 / 取消」

### Added

- **自适应截屏（双帧选片）**：每次点击拍两帧——立即帧（点击瞬间的界面，
  秒关的对话框不再漏拍）+ 稳定帧（轮询画面直至停止变化，上限可在设置调，
  慢加载页面不再截到半成品）；停止时自动选片：立即帧没有新信息而稳定帧
  有明显变化时（典型：点击后等页面加载）自动改用稳定帧
- **自动过滤无效点击**：停止录制时比对相邻步骤画面，无变化且无键入的点击
  自动剔除并重新编号（设置中可关）
- **热键三重加固**：程序单实例锁（防双开导致热键开/停互相抵消）；
  快捷键改用 Win32 RegisterHotKey 原生注册（pynput GlobalHotKeys 兜底）；
  开始/停止托盘气泡反馈 + `~/.snapstep/snapstep.log` 运行日志
- 设置界面：截屏延迟改为「界面稳定等待上限」+「自动过滤无效点击」开关

## [0.1.0] - 2026-09-12

首个公开版本。

### Added

- 全局快捷键录制（托盘 GUI + CLI `record`），左键点击自动成为步骤
- 点击自动截屏，导出时叠加高亮圈与序号徽章；键入文本自动归入步骤
- 隐私模式（不截屏）与密码框输入隐藏（UI Automation 尽力检测）
- 教程文案双路生成：OpenAI 兼容 API（GLM/DeepSeek/OpenAI/本地模型预设）+ 零配置本地模板兜底
- 导出 Markdown / 单文件 HTML（base64 内嵌截图）/ Word
- `snapstep demo` 一键生成示例教程，验证安装
- GitHub Actions：测试（3.10/3.14）+ Windows exe 自动发布
