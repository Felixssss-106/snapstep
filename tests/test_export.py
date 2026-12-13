"""导出器与 demo 流程冒烟测试。"""

from snapstep.cli import _build_demo_session, _render_demo_screenshots
from snapstep.export import export_session
from snapstep.writer import TemplateWriter, apply_copy


def _prepare(tmp_path):
    session = _build_demo_session()
    _render_demo_screenshots(session, tmp_path)
    apply_copy(session, TemplateWriter("zh"), None)
    return session


def test_export_all_formats(tmp_path):
    session = _prepare(tmp_path)
    paths = export_session(session, tmp_path, "all", tmp_path / "export")
    names = {p.name for p in paths}
    assert names == {"guide.md", "guide.html", "guide.docx", "guide.pdf"}
    for p in paths:
        assert p.exists() and p.stat().st_size > 500


def test_markdown_contains_steps_and_images(tmp_path):
    session = _prepare(tmp_path)
    (path,) = export_session(session, tmp_path, "md", tmp_path / "export")
    text = path.read_text(encoding="utf-8")
    assert session.title in text
    assert "images/step-01.png" in text
    assert text.count("## ") == 3


def test_markdown_escapes_raw_html(tmp_path):
    session = _prepare(tmp_path)
    session.steps[0].description = "<script>alert(1)</script>"
    (path,) = export_session(session, tmp_path, "md", tmp_path / "export")
    text = path.read_text(encoding="utf-8")
    assert "<script>" not in text
    assert "&lt;script&gt;" in text


def test_html_embeds_base64_images(tmp_path):
    session = _prepare(tmp_path)
    (path,) = export_session(session, tmp_path, "html", tmp_path / "export", embed_images=True)
    html = path.read_text(encoding="utf-8")
    assert "data:image/png;base64," in html
    assert html.count('class="step"') == 3


def test_html_without_embed_uses_relative_paths(tmp_path):
    session = _prepare(tmp_path)
    (path,) = export_session(session, tmp_path, "html", tmp_path / "export", embed_images=False)
    html = path.read_text(encoding="utf-8")
    assert "data:image" not in html
    assert "images/step-01.png" in html


def test_annotate_draws_badge(tmp_path):
    """截图里应出现红色高亮（点击标注）——验证 annotate 真正落笔。"""
    from PIL import Image

    session = _prepare(tmp_path)
    paths = export_session(session, tmp_path, "md", tmp_path / "export")
    img = Image.open(tmp_path / "export" / "images" / "step-01.png")
    pixels = (
        list(img.get_flattened_data())
        if hasattr(img, "get_flattened_data")
        else list(img.getdata())
    )
    reds = sum(
        1
        for px in pixels
        if px[0] > 200 and px[1] < 120 and px[2] < 120
    )
    assert reds > 50, paths


def test_html_escapes_user_controlled_copy(tmp_path):
    session = _prepare(tmp_path)
    session.title = '<script>alert("x")</script>'
    session.steps[0].description = "<img src=x onerror=alert(1)>"
    (path,) = export_session(session, tmp_path, "html", tmp_path / "export")
    html = path.read_text(encoding="utf-8")
    assert "<script>alert" not in html
    assert "&lt;script&gt;alert" in html
    assert "<img src=x" not in html


def test_export_skips_corrupt_and_escaping_screenshots(tmp_path):
    session = _prepare(tmp_path)
    corrupt = tmp_path / session.steps[0].screenshot
    corrupt.write_bytes(b"not an image")
    session.steps[1].screenshot = "../../outside.png"

    path = export_session(session, tmp_path, "md", tmp_path / "export")[0]

    assert path.exists()
    assert "step-01.png" not in path.read_text(encoding="utf-8")


def test_export_masks_sensitive_text_in_all_formats(tmp_path):
    session = _prepare(tmp_path)
    session.steps[0].description = "联系 13800138000 或 ops@example.com"
    session.title = "工单 202512130001 处理"

    paths = export_session(session, tmp_path, "all", tmp_path / "export", redact=True)
    md = (tmp_path / "export" / "guide.md").read_text(encoding="utf-8")
    html = (tmp_path / "export" / "guide.html").read_text(encoding="utf-8")

    assert "13800138000" not in md
    assert "ops@example.com" not in md
    assert "[手机号已隐藏]" in md
    assert "13800138000" not in html
    assert "[手机号已隐藏]" in html
    assert "202512130001" in md  # 普通数字串保留

    from docx import Document

    docx_path = tmp_path / "export" / "guide.docx"
    text = "\n".join(p.text for p in Document(str(docx_path)).paragraphs)
    assert "13800138000" not in text
    assert "[手机号已隐藏]" in text
    assert len(paths) == 4
