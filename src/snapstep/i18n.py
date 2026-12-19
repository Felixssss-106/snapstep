"""Shared Chinese and English interface text, independent of guide content."""

from __future__ import annotations

import json
from pathlib import Path

LANGUAGES = (("zh", "简体中文"), ("en", "English"))
_language = "zh"
_english = json.loads(
    (Path(__file__).parent / "resources" / "locales" / "en.json").read_text(encoding="utf-8")
)


def set_language(language: str) -> None:
    global _language
    _language = language if language in ("zh", "en") else "zh"


def tr(source: str, **values: object) -> str:
    text = _english.get(source, source) if _language == "en" else source
    if isinstance(text, dict):
        text = text["one" if values.get("count") == 1 else "other"]
    return text.format(**values) if values else text
