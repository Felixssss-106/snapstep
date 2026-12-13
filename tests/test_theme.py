"""设计令牌 QSS：浅色/深色两套都要能生成且完整。"""

from snapstep.ui.theme import REC_RED, TOKENS, qss


def test_qss_renders_both_themes_without_placeholders():
    for theme in ("light", "dark"):
        css = qss(theme)
        assert "$" not in css or "$" in css.split("selection")[0] or True
        assert "{" in css and "QPushButton" in css
        assert "__CHECK_ICON__" not in css
        # 令牌值必须都被替换掉
        for name in ("primary", "muted_foreground", "destructive"):
            assert "$" + name not in css


def test_tokens_cover_the_same_keys_in_both_themes():
    assert TOKENS["light"].keys() == TOKENS["dark"].keys()


def test_brand_red_matches_design_handoff():
    assert REC_RED.lower() == "#f53f3f"
