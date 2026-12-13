"""AI 视觉读截图：把截图交给支持视觉的模型，生成更准确的控件描述。

走 OpenAI 兼容的 /chat/completions（image_url 形式）或 Anthropic
Messages（image 内容块）。截图只在用户显式开关打开时才上传；
AI 调用失败时安静退回纯文字模板，不影响导出。
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

from .log import log_error
from .writer import AIWriter, WriterError

VISION_PROMPT = (
    "看这张截图，结合这步的操作（{action}{control}），"
    "用一句话说出用户点击的是什么按钮或控件（中文，20 字内）。"
    "看不清就回答空字符串。"
)


def _image_payload(path: Path) -> tuple[str, str]:
    """返回 (base64, MIME)；只支持 PNG/JPEG，其它格式返回空。"""
    suffix = path.suffix.lower()
    if suffix == ".png":
        mime = "image/png"
    elif suffix in (".jpg", ".jpeg"):
        mime = "image/jpeg"
    else:
        return "", ""
    try:
        return base64.b64encode(path.read_bytes()).decode("ascii"), mime
    except OSError:
        return "", ""


def _describe_with_openai(writer: AIWriter, prompt: str, data: str, mime: str) -> str:
    body = json.dumps(
        {
            "model": writer.model,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{data}"},
                        },
                    ],
                }
            ],
        }
    ).encode("utf-8")
    raw = writer._post(f"{writer.base_url}/chat/completions", body, {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {writer.api_key}",
    })
    payload = json.loads(raw)
    return payload["choices"][0]["message"]["content"].strip()


def _describe_with_anthropic(writer: AIWriter, prompt: str, data: str, mime: str) -> str:
    url = (
        f"{writer.base_url}/messages"
        if writer.base_url.endswith("/v1")
        else f"{writer.base_url}/v1/messages"
    )
    body = json.dumps(
        {
            "model": writer.model,
            "max_tokens": 200,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": mime,
                                "data": data,
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
        }
    ).encode("utf-8")
    raw = writer._post(url, body, {
        "Content-Type": "application/json",
        "x-api-key": writer.api_key,
        "anthropic-version": "2026-10-21",
    })
    payload = json.loads(raw)
    return "\n".join(
        block.get("text", "")
        for block in payload.get("content", [])
        if isinstance(block, dict) and block.get("type") == "text"
    ).strip()


def describe_step_image(
    writer: AIWriter, image_path: Path, action: str, control_name: str | None
) -> str | None:
    """返回模型给出的控件描述；不可用或失败时返回 None。"""
    data, mime = _image_payload(image_path)
    if not data:
        return None
    control = f"，当前控件名：{control_name}" if control_name else ""
    prompt = VISION_PROMPT.format(action=action, control=control)
    try:
        if writer.protocol == "anthropic":
            text = _describe_with_anthropic(writer, prompt, data, mime)
        else:
            text = _describe_with_openai(writer, prompt, data, mime)
    except (WriterError, KeyError, IndexError, TypeError, ValueError) as exc:
        log_error(f"vision describe failed: {exc}")
        return None
    text = text.strip().strip("。")
    return text[:40] or None
