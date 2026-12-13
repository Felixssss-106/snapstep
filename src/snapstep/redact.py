"""导出前的敏感信息自动打码。

只在文字层替换：手机号、邮箱、身份证号、银行卡号。
校验位/长度不满足的普通数字串保持原样，避免误伤订单号、版本号之类的内容。
"""

from __future__ import annotations

import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# 前后都必须是「非数字」，避免从更长的数字串里截出一段来打码；
# 身份证末位可能是校验码 X
_ID_CARD = re.compile(r"(?<!\d)(\d{17}[0-9Xx])(?!\d)")
# 银行卡：16~19 位，允许 4 位一组用空格分隔
_BANK_CARD = re.compile(r"(?<!\d)(\d{4}(?:[ -]?\d{4}){3,4})(?!\d)")
_PHONE = re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)")

_ID_WEIGHTS = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
_ID_CHECK = "10X98765432"


def _id_card_is_valid(value: str) -> bool:
    if len(value) != 18 or not value[:17].isdigit():
        return False
    total = sum(int(digit) * weight for digit, weight in zip(value[:17], _ID_WEIGHTS, strict=True))
    return value[-1].upper() == _ID_CHECK[total % 11]


def _luhn_is_valid(value: str) -> bool:
    digits = [int(char) for char in value]
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def mask_sensitive(text: str) -> str:
    """返回打码后的文本；不命中的内容原样保留。"""
    if not text:
        return text

    def mask_card(match: re.Match) -> str:
        digits = re.sub(r"[ -]", "", match.group(1))
        if 16 <= len(digits) <= 19 and _luhn_is_valid(digits):
            return "[银行卡号已隐藏]"
        return match.group(0)

    def mask_id(match: re.Match) -> str:
        return "[身份证号已隐藏]" if _id_card_is_valid(match.group(1)) else match.group(0)

    text = _EMAIL.sub("[邮箱已隐藏]", text)
    text = _ID_CARD.sub(mask_id, text)
    text = _BANK_CARD.sub(mask_card, text)
    return _PHONE.sub("[手机号已隐藏]", text)
