"""教程文案生成：AI（OpenAI / Anthropic 协议）与本地模板双路径。

- AIWriter：仅用标准库 urllib 直连 /chat/completions，不引入任何 SDK。
- TemplateWriter：零配置兜底，无 API key 也能产出可读的步骤文档。

安全边界（桌面客户端，base_url 来自用户本机配置）：
- 仅允许 http/https 协议；
- 解析主机并阻断链路本地地址（云元数据 169.254.169.254 等）；
- 私网/环回地址放行，这是 Ollama、LM Studio 等本地模型的正常用法；
- 禁止跟随重定向，防止端点被劫持后把带密钥的请求转发到别处。
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import urllib.error
import urllib.request
from dataclasses import replace
from datetime import datetime
from urllib.parse import urlparse

from .log import log_error
from .models import Session, Step

# 链路本地 / 云元数据段：任何情况下都不应成为 API 目标
BLOCKED_NETWORKS = [
    ipaddress.ip_network("169.254.0.0/16"),  # IPv4 link-local（AWS/GCP/Azure 元数据）
    ipaddress.ip_network("fe80::/10"),  # IPv6 link-local
    ipaddress.ip_network("fd00:ec2::/32"),  # AWS IPv6 元数据
]

ALLOWED_SCHEMES = ("https", "http")


class WriterError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ARG002
        return None  # 30x 将以 HTTPError 抛出，而非自动跟随


_OPENER = urllib.request.build_opener(_NoRedirect)


def validate_endpoint(base_url: str) -> None:
    """校验用户配置的 API 端点，不合法则抛 WriterError。"""
    parsed = urlparse(base_url)
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise WriterError(f"不支持的协议 {parsed.scheme!r}（仅允许 http/https）")
    if parsed.username is not None or parsed.password is not None:
        raise WriterError("Base URL 不能包含用户名或密码")
    if parsed.query or parsed.fragment:
        raise WriterError("Base URL 不能包含查询参数或锚点")
    host = parsed.hostname
    if not host:
        raise WriterError(f"无法从地址中解析主机名：{base_url}")
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError as exc:
        raise WriterError(f"无法解析主机 {host}：{exc}") from exc
    addresses = []
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if any(ip in net for net in BLOCKED_NETWORKS):
            raise WriterError(
                f"目标地址 {ip} 属于链路本地/云元数据段，已阻止（防止密钥泄露）"
            )
        addresses.append(ip)
    if parsed.scheme == "http" and any(not ip.is_loopback for ip in addresses):
        raise WriterError("远程 API 必须使用 HTTPS；http 仅允许本机回环地址")


_TASKBAR_STATUS = re.compile(
    r"\s+[-–—]\s*\d+\s*个运行窗口(?:\s*[,，]?\s*已固定)?\s*$"
)
_SCROLL_LABELS = {
    "scroll_down": ("向下滚动", "Scroll down"),
    "scroll_up": ("向上滚动", "Scroll up"),
    "scroll_left": ("向左滚动", "Scroll left"),
    "scroll_right": ("向右滚动", "Scroll right"),
}


def _window_name(window: str) -> str:
    if window in ("Program Manager", "WorkerW", "Progman"):
        return "桌面"
    if window.endswith((" - 文件资源管理器", " - File Explorer")):
        return "文件资源管理器"
    return window


def _mouse_instruction(step: Step) -> tuple[str, str] | None:
    action = step.action
    name = step.control_name or ""
    target = f"「{name}」" if name else "图中标记的位置"
    if action == "select_rect" or action == "drag":
        direction = ""
        if step.drag_end_x is not None and step.drag_end_y is not None:
            dx = step.drag_end_x - step.click_x
            dy = step.drag_end_y - step.click_y
            if abs(dx) > abs(dy) * 0.25:
                direction += "右" if dx > 0 else "左"
            if abs(dy) > abs(dx) * 0.25:
                direction += "下" if dy > 0 else "上"
        toward = f"往{direction}方" if direction else "沿图中标记的方向"
        if action == "select_rect":
            return "框选区域", (f"在图中方框的起点按住鼠标左键，{toward}拖动。"
                            "框住要选的区域后，松开左键。")
        return f"移动{name or '选中的内容'}", (f"把鼠标移到{target}上，按住左键{toward}拖动，"
                                           "到箭头指向的位置后松开。")
    if action in ("click", "left_click"):
        if step.taskbar_button:
            return name, f"左键点击{target}。"
        if name == "桌面" and step.control_type in (None, "ListControl", "PaneControl"):
            return "点击桌面空白处", "把鼠标移到桌面没有图标的地方，单击鼠标左键。"
        if name in ("关闭", "最小化", "最大化", "还原"):
            symbol = {"关闭": "×", "最小化": "−", "最大化": "□", "还原": "❐"}[name]
            return f"{name}窗口", f"点击窗口右上角的「{symbol}」按钮，{name}这个窗口。"
        if name == "开始" and step.control_type == "ButtonControl":
            return "打开开始菜单", "点击屏幕底部任务栏上的 Windows 徽标，打开开始菜单。"
        if name == "搜索框" or (name.startswith("在 ") and name.endswith(" 中搜索")):
            return "搜索" if not step.typed_text() else "输入搜索词", "用鼠标左键点击搜索框。"
        return f"点击{name or '标记位置'}", f"用鼠标左键点击{target}。"
    if action == "right_click":
        return "打开右键菜单", f"把鼠标移到{target}，用右键点击一次。"
    if action == "middle_click":
        return "按下鼠标滚轮", f"把鼠标移到{target}，按一下鼠标中间的滚轮。"
    if action == "double_click":
        return "双击打开", f"用鼠标左键快速双击目标{target}。"
    return None


def _automatic_step(step: Step) -> bool:
    if step.title and step.title != f"步骤 {step.index}":
        return False
    if not step.description:
        return True
    legacy = replace(step, description=None)
    TemplateWriter("zh")._fill_step(legacy, legacy=True)
    if legacy.description == step.description:
        return True
    for lang in ("zh", "en"):
        original = replace(step, description=None)
        TemplateWriter(lang)._fill_step(original)
        if original.description == step.description:
            return True
    return False


def prepare_steps(session: Session) -> list[Step]:
    """整理新录制和旧版自动生成的步骤，保留人工改写的内容。"""
    steps = session.steps
    for step in steps:
        if not step.control_name or not _TASKBAR_STATUS.search(step.control_name):
            continue
        if _automatic_step(step):
            step.description = None
        step.control_name = _TASKBAR_STATUS.sub("", step.control_name).strip()
        step.taskbar_button = True

    kept = []
    removed = []
    i = 0
    while i < len(steps):
        first = steps[i]
        i += 1
        kept.append(first)
        if (first.action not in _SCROLL_LABELS or first.scroll_phase
                or first.typed_runs or not _automatic_step(first)):
            continue
        start = i - 1
        while i < len(steps):
            other = steps[i]
            if (other.action != first.action or other.window_title != first.window_title
                    or other.scroll_phase or other.typed_runs or not _automatic_step(other)
                    or first.monitor_left != other.monitor_left
                    or first.monitor_top != other.monitor_top):
                break
            i += 1
        if i == start + 1:
            continue
        last = steps[i - 1]
        first.scroll_amount = sum(step.scroll_amount for step in steps[start:i])
        first.title = first.description = None
        if first.screenshot and last.screenshot and first.screenshot != last.screenshot:
            first.scroll_phase = "start"
            last.scroll_phase = "end"
            last.scroll_amount = 0
            last.title = last.description = None
            kept.append(last)
            removed.extend(steps[start + 1:i - 1])
        else:
            first.screenshot = last.screenshot or first.screenshot
            removed.extend(steps[start + 1:i])
    if removed:
        for index, step in enumerate(kept, 1):
            if step.title == f"步骤 {step.index}":
                step.title = f"步骤 {index}"
            step.index = index
        if session.intro:
            session.intro = re.sub(
                rf"^共 {len(steps)} 个步骤，(?=由 SnapStep 于)",
                f"共 {len(kept)} 个步骤，", session.intro,
            )
            session.intro = session.intro.replace(
                f"A {len(steps)}-step guide recorded by SnapStep",
                f"A {len(kept)}-step guide recorded by SnapStep", 1,
            )
        session.steps = kept
    return removed


class TemplateWriter:
    """确定性模板文案：无需任何配置。"""

    def __init__(self, language: str = "zh") -> None:
        self.language = language

    def write(self, session: Session) -> None:
        prepare_steps(session)
        first_window = next(
            (s.window_title for s in session.steps if s.window_title), ""
        )
        if self.language == "zh":
            first_window = _window_name(first_window)
            if session.title and session.title.startswith("操作教程 · "):
                window = session.title.removeprefix("操作教程 · ")
                session.title = "操作教程 · " + _window_name(window)
        narration = (session.narration or "").strip()
        if self.language == "en":
            session.title = session.title or f"Guide · {first_window or 'Recorded steps'}"
            session.intro = session.intro or (
                f"A {len(session.steps)}-step guide recorded by SnapStep"
                f" on {datetime.now():%Y-%m-%d}."
            )
            if narration:
                session.intro = f"{session.intro}\n\nNarration: {narration}"
        else:
            session.title = session.title or f"操作教程 · {first_window or '屏幕操作'}"
            session.intro = session.intro or (
                f"共 {len(session.steps)} 个步骤，"
                f"由 SnapStep 于 {datetime.now():%Y-%m-%d} 录制生成。"
            )
            if narration:
                session.intro = f"{session.intro}\n\n讲解：{narration}"
        for step in session.steps:
            if self.language == "zh" and step.description and _automatic_step(step):
                step.description = None
            self._fill_step(step)

    def _fill_step(self, step: Step, *, legacy=False) -> None:
        if step.scroll_phase and step.action in _SCROLL_LABELS:
            zh, en = _SCROLL_LABELS[step.action]
            start = step.scroll_phase == "start"
            if self.language == "en":
                title = f"{en} · {'Start' if start else 'End'}"
                text = (f"{en} {step.scroll_amount} units from here."
                        if start else "Stop at this view.")
            else:
                title = f"{zh} · {'起点' if start else '终点'}"
                text = (f"从图中位置开始，{zh}共 {step.scroll_amount} 格。"
                        if start else "滚动到图中位置后停下。")
            step.title = step.title or title
            step.description = step.description or text
            return
        if self.language == "zh" and not legacy and not step.description:
            instruction = _mouse_instruction(step)
            if instruction:
                title, text = instruction
                if not step.title or step.title == f"步骤 {step.index}":
                    step.title = title
                if step.typed_text():
                    text = text.rstrip("。") + f"，输入「{step.typed_text()}」。"
                if step.has_secret():
                    text += "输入密码（已隐藏）。"
                step.description = text
                return
        if step.taskbar_button and step.control_name and step.action in {"click", "left_click"}:
            if not step.title or step.title == f"步骤 {step.index}":
                step.title = step.control_name
        step.title = step.title or f"步骤 {step.index}"
        if step.description:
            return
        if self.language == "en":
            parts = []
            if step.window_title and not step.taskbar_button:
                parts.append(f'In "{step.window_title}"')
            action_labels = {
                "left_click": "click the target",
                "double_click": "double-click the target",
                "select_rect": "select a rectangular region",
                "right_click": "right-click the target",
                "middle_click": "middle-click the target",
                "drag": "drag the target",
                "scroll_up": "scroll up",
                "scroll_down": "scroll down",
                "scroll_left": "scroll left",
                "scroll_right": "scroll right",
                "press_enter": "press Enter",
                "press_tab": "press Tab",
                "press_escape": "press Escape",
                "press_up": "press the Up arrow",
                "press_down": "press the Down arrow",
                "press_left": "press the Left arrow",
                "press_right": "press the Right arrow",
                "press_delete": "press Delete",
                "press_home": "press Home",
                "press_end": "press End",
                "press_page_up": "press Page Up",
                "press_page_down": "press Page Down",
                "press_key": f"press {step.shortcut or 'a function key'}",
                "shortcut": f"press {step.shortcut or 'a keyboard shortcut'}",
                "note": "record a note",
            }
            action_text = action_labels.get(step.action, "click the target")
            if step.control_name and step.action in {
                "left_click", "double_click", "right_click", "middle_click", "drag", "click"
            }:
                action_text = f'{action_text} "{step.control_name}"'
            if step.action.startswith("scroll_") and step.scroll_amount:
                action_text += f" {step.scroll_amount} units"
            parts.append(action_text)
            typed = step.typed_text()
            if typed:
                parts.append(f'and type "{typed}"')
            if step.has_secret():
                parts.append("and enter the password (hidden)")
            step.description = " ".join(parts) + "."
        else:
            parts = []
            if legacy and step.window_title and not step.taskbar_button:
                parts.append(f"在「{step.window_title}」中")
            action_labels = {
                "left_click": "左键点击",
                "double_click": "双击目标",
                "select_rect": "框选区域",
                "right_click": "右键点击",
                "middle_click": "中键点击",
                "drag": "拖动目标",
                "scroll_up": "向上滚动",
                "scroll_down": "向下滚动",
                "scroll_left": "向左滚动",
                "scroll_right": "向右滚动",
                "press_enter": "按回车",
                "press_tab": "按 Tab",
                "press_escape": "按 Esc",
                "press_up": "按上方向键",
                "press_down": "按下方向键",
                "press_left": "按左方向键",
                "press_right": "按右方向键",
                "press_delete": "按 Delete",
                "press_home": "按 Home",
                "press_end": "按 End",
                "press_page_up": "按 Page Up",
                "press_page_down": "按 Page Down",
                "press_key": f"按 {step.shortcut or '功能键'}",
                "shortcut": f"按快捷键 {step.shortcut or ''}".rstrip(),
                "note": "记录备注",
            }
            action_text = action_labels.get(step.action, "点击目标位置")
            if not legacy and step.action == "shortcut" and step.shortcut:
                keys = step.shortcut.split("+")
                if len(keys) > 1:
                    action_text = f"按住 {' 和 '.join(keys[:-1])} 键，再按 {keys[-1]} 键"
                    if step.shortcut.lower() == "win+v":
                        action_text = "按住 Windows 徽标键，再按 V 键，等剪贴板中的内容显示出来"
                    action_text += f"（{step.shortcut}）"
            if not legacy and step.title == f"步骤 {step.index}":
                step.title = action_labels.get(step.action, "操作说明")
            if step.control_name and step.action in {
                "left_click", "double_click", "right_click", "middle_click", "drag", "click"
            }:
                action_text = f"{action_text}「{step.control_name}」"
            if step.action.startswith("scroll_") and step.scroll_amount:
                action_text += f" {step.scroll_amount} 格"
            parts.append(action_text)
            typed = step.typed_text()
            if typed:
                parts.append(f"输入「{typed}」")
            if step.has_secret():
                parts.append("输入密码（已隐藏）")
            step.description = "，".join(parts) + "。"


class AIWriter:
    """调用 OpenAI 兼容 /chat/completions 生成更自然的文案。"""

    SYSTEM_PROMPT_ZH = (
        "你是软件操作教程的写手。用户会给出一段屏幕操作记录"
        "（每步含窗口标题、控件名、快捷键、输入内容和点击位置比例）。"
        "请输出严格的 JSON，不要输出其它任何文字：\n"
        '{"title": "整篇教程标题", "intro": "一句话说明这篇教程做什么",'
        ' "steps": [{"title": "步骤小标题(祈使句,10字内)",'
        ' "description": "一句话描述这步做了什么"}]}\n'
        "要求：steps 数量与输入步骤数完全一致；"
        "只基于记录内容描述，不要编造按钮名称等未提供的细节；"
        "描述里不要出现坐标百分比；语言：中文。"
    )
    SYSTEM_PROMPT_EN = (
        "You write software how-to documentation. The user gives a record of"
        " screen actions (each step: window title, control name, shortcut,"
        " typed text, click position"
        " as a fraction of the screen). Reply with STRICT JSON only:\n"
        '{"title": "Guide title", "intro": "One sentence about this guide",'
        ' "steps": [{"title": "Imperative step title (<8 words)",'
        ' "description": "One sentence describing the action"}]}\n'
        "The steps array length MUST equal the number of input steps."
        " Never invent details not present in the record. Language: English."
    )

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        language: str = "zh",
        protocol: str = "openai",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.language = language
        self.protocol = protocol

    # -- 对外 ------------------------------------------------------

    def write(self, session: Session) -> None:
        payload = self._chat(self._build_user_message(session))
        data = self._parse_json(payload)
        steps = data.get("steps")
        if not isinstance(steps, list):
            raise WriterError("AI 返回的 steps 不是数组")
        if session.title is None:
            session.title = data.get("title") or None
        if session.intro is None:
            session.intro = data.get("intro") or None
        for step, copy in zip(session.steps, steps, strict=False):
            if isinstance(copy, dict):
                step.title = step.title or str(copy.get("title") or "").strip() or None
                step.description = (
                    step.description
                    or str(copy.get("description") or "").strip()
                    or None
                )

    # -- 内部 ------------------------------------------------------

    def _build_user_message(self, session: Session) -> str:
        items = []
        for step in session.steps:
            typed = step.typed_text()
            item = {
                "step": step.index,
                "action": step.action,
                "scroll_phase": step.scroll_phase or None,
                "window": step.window_title,
                "typed": typed or None,
                "password_typed": step.has_secret() or None,
                "click": f"({step.rel_x:.0%}, {step.rel_y:.0%}) of screen",
                "shortcut": step.shortcut,
                "control_name": step.control_name,
                "control_type": step.control_type,
            }
            if step.drag_end_x is not None and step.drag_end_y is not None:
                end_x = (step.drag_end_x - step.monitor_left) / max(
                    step.monitor_width, 1
                )
                end_y = (step.drag_end_y - step.monitor_top) / max(
                    step.monitor_height, 1
                )
                item["drag_to"] = f"({end_x:.0%}, {end_y:.0%}) of screen"
            items.append({k: v for k, v in item.items() if v is not None})
        payload: dict[str, object] = {
            "total_steps": len(session.steps),
            "actions": items,
        }
        if session.narration:
            payload["narration"] = session.narration
        return json.dumps(payload, ensure_ascii=False)

    def _chat(self, user_message: str) -> str:
        validate_endpoint(self.base_url)
        if self.protocol == "anthropic":
            url = (
                f"{self.base_url}/messages"
                if self.base_url.endswith("/v1")
                else f"{self.base_url}/v1/messages"
            )
            body = json.dumps(
                {
                    "model": self.model,
                    "max_tokens": 2048,
                    # anthropic-version 2026-10-21 起采样参数会直接 400
                    "system": self._system_prompt(),
                    "messages": [{"role": "user", "content": user_message}],
                }
            ).encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2026-10-21",
            }
        else:
            url = f"{self.base_url}/chat/completions"
            body = json.dumps(
                {
                    "model": self.model,
                    "temperature": 0.3,
                    "messages": [
                        {"role": "system", "content": self._system_prompt()},
                        {"role": "user", "content": user_message},
                    ],
                }
            ).encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
        raw = self._post(url, body, headers)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WriterError(f"API 响应不是有效 JSON：{exc}") from exc
        if self.protocol == "anthropic":
            try:
                return "\n".join(
                    block["text"]
                    for block in payload["content"]
                    if block.get("type") == "text"
                )
            except (KeyError, IndexError, TypeError) as exc:
                raise WriterError(f"API 响应格式异常：{payload}") from exc
        try:
            return payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise WriterError(f"API 响应格式异常：{payload}") from exc

    def _post(self, url: str, body: bytes, headers: dict[str, str]) -> bytes:
        """发送请求并返回原始响应字节；错误统一包装为 WriterError。"""
        request = urllib.request.Request(url, data=body, headers=headers)
        try:
            with _OPENER.open(request, timeout=30) as resp:
                raw = resp.read(4 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise WriterError(f"API 返回 {exc.code}：{detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise WriterError(f"无法连接 {self.base_url}：{exc}") from exc
        if len(raw) > 4 * 1024 * 1024:
            raise WriterError("API 响应过大，已停止读取")
        return raw

    def _system_prompt(self) -> str:
        return self.SYSTEM_PROMPT_ZH if self.language == "zh" else self.SYSTEM_PROMPT_EN

    @staticmethod
    def _parse_json(text: str) -> dict:
        text = text.strip()
        if text.startswith("```"):
            text = text.strip("`")
            if text.lower().startswith("json"):
                text = text[4:]
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise WriterError("AI 返回内容中找不到 JSON")
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise WriterError(f"AI 返回的 JSON 无法解析：{exc}") from exc
        if not isinstance(data, dict):
            raise WriterError("AI 返回的 JSON 不是对象")
        return data


def apply_copy(
    session: Session, base_writer: TemplateWriter, ai_writer: AIWriter | None
) -> str:
    """AI 优先填写文案，模板只补齐 AI 没给的部分。

    返回实际使用的 writer 名称（"ai" / "template"）。
    """
    prepare_steps(session)
    if ai_writer is not None:
        try:
            ai_writer.write(session)
            base_writer.write(session)  # 补缺：对已有 title/description 不覆盖
            return "ai"
        except WriterError:
            pass  # 网络失败、JSON 异常等：整体退回本地模板
        except Exception as exc:
            log_error(f"AI copy generation failed unexpectedly: {exc}")
    base_writer.write(session)
    return "template"
