"""敏感信息自动打码：手机号/邮箱/身份证/银行卡，普通数字串不误伤。"""

from snapstep.redact import mask_sensitive

# 校验位合法的身份证号（11010519491231002X）
ID_CARD = "11010519491231002X"
# Luhn 校验通过的测试银行卡号
BANK_CARD = "4111111111111111"


def test_masks_phone_email_id_and_bank_card():
    text = (
        f"电话 13800138000，邮箱 a.b@example.com，"
        f"身份证 {ID_CARD}，银行卡 {BANK_CARD}，订单号 202512130001"
    )
    masked = mask_sensitive(text)

    assert "13800138000" not in masked
    assert "a.b@example.com" not in masked
    assert ID_CARD not in masked
    assert BANK_CARD not in masked
    assert "[手机号已隐藏]" in masked
    assert "[邮箱已隐藏]" in masked
    assert "[身份证号已隐藏]" in masked
    assert "[银行卡号已隐藏]" in masked
    assert "202512130001" in masked  # 普通数字串不误伤


def test_ordinary_numbers_are_kept():
    for text in (
        "订单 12345",
        "版本 1.2.3",
        "时间 2026-12-13 10:30",
        "数量 1380013800000",  # 超长数字不回退匹配子串
        "编号 110105194912310021",  # 校验位不合法
    ):
        assert mask_sensitive(text) == text


def test_phone_inside_longer_digit_run_is_not_masked():
    text = "流水号 9138001380007"
    assert mask_sensitive(text) == text


def test_mask_is_idempotent():
    once = mask_sensitive("手机 13800138000，邮箱 x@y.com")
    assert mask_sensitive(once) == once


def test_bank_card_with_separators_is_masked():
    masked = mask_sensitive("卡号 4111 1111 1111 1111")
    assert "[银行卡号已隐藏]" in masked
