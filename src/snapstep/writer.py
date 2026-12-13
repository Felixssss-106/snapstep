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
import socket
import urllib.error
import urllib.request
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


class TemplateWriter:
    """确定性模板文案：无需任何配置。"""

    def __init__(self, language: str = "zh") -> None:
        self.language = language

    def write(self, session: Session) -> None:
        first_window = next(
            (s.window_title for s in session.steps if s.window_title), ""
        )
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
            self._fill_step(step)

    def _fill_step(self, step: Step) -> None:
        step.title = step.title or f"步骤 {step.index}"
        if step.description:
            return
        if self.language == "en":
            parts = []
            if step.window_title:
                parts.append(f'In "{step.window_title}"')
            action_labels = {
                "left_click": "click the target",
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
                "left_click", "right_click", "middle_click", "drag", "click"
            }:
                action_text = f'{action_text} "{step.control_name}"'
            parts.append(action_text)
            typed = step.typed_text()
            if typed:
                parts.append(f'and type "{typed}"')
            if step.has_secret():
                parts.append("and enter the password (hidden)")
            step.description = " ".join(parts) + "."
        else:
            parts = []
            if step.window_title:
                parts.append(f"在「{step.window_title}」中")
            action_labels = {
                "left_click": "左键点击",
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
            if step.control_name and step.action in {
                "left_click", "right_click", "middle_click", "drag", "click"
            }:
                action_text = f"{action_text}「{step.control_name}」"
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
