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
    reds = sum(1 for px in pixels if px[0] > 200 and px[1] < 120 and px[2] < 120)
    assert reds > 50, paths


def test_select_rect_export_uses_rectangle_annotation(tmp_path):
    from PIL import Image

    session = _prepare(tmp_path)
    step = session.steps[0]
    step.action = "select_rect"
    step.click_x = 200
    step.click_y = 216
    step.drag_end_x = 1200
    step.drag_end_y = 756
    step.monitor_width = 2000
    step.monitor_height = 1800

    export_session(session, tmp_path, "md", tmp_path / "export")
    image = Image.open(tmp_path / "export" / "images" / "step-01.png").convert("RGB")

    assert image.getpixel((128, 96)) == (245, 63, 63)
    assert image.getpixel((768, 336)) == (245, 63, 63)
    assert image.getpixel((500, 250)) != (245, 63, 63)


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


def test_export_removes_xml_invalid_controls_without_mutating_session(tmp_path):
    from docx import Document

    session = _prepare(tmp_path)
    session.steps[0].description = "Ctrl+\x01 保存"
    paths = export_session(session, tmp_path, "all", tmp_path / "export")

    assert len(paths) == 4
    text = "\n".join(p.text for p in Document(str(tmp_path / "export" / "guide.docx")).paragraphs)
    assert "Ctrl+A" in text and "保存" in text
    assert all(ord(char) >= 0x20 or char in "\t\n\r" for char in text)
    assert session.steps[0].description.startswith("Ctrl+\x01")


def test_export_repairs_legacy_windows_shortcut_control_characters(tmp_path):
    from docx import Document

    session = _prepare(tmp_path)
    session.steps[0].description = "Ctrl+\x01 / Ctrl+\x03 / Ctrl+Shift+\x13"
    export_session(session, tmp_path, "all", tmp_path / "export")

    paragraphs = Document(str(tmp_path / "export" / "guide.docx")).paragraphs
    text = "\n".join(paragraph.text for paragraph in paragraphs)
    assert "Ctrl+A / Ctrl+C / Ctrl+Shift+S" in text


def test_export_continues_after_one_format_fails(tmp_path, monkeypatch):
    from snapstep.export import ExportError

    session = _prepare(tmp_path)
    monkeypatch.setattr(
        "snapstep.export.docx_export.export_docx",
        lambda *_args: (_ for _ in ()).throw(OSError("disk full")),
    )

    try:
        export_session(session, tmp_path, "all", tmp_path / "export")
    except ExportError as exc:
        assert len(exc.paths) == 3
        assert set(exc.failures) == {"docx"}
    else:
        raise AssertionError("a failed format must be reported after remaining formats run")

    assert (tmp_path / "export" / "guide.pdf").exists()


def test_reexport_removes_only_managed_files(tmp_path):
    session = _prepare(tmp_path)
    out = tmp_path / "export"
    export_session(session, tmp_path, "all", out)
    personal = out / "images" / "step-99.png"
    personal.write_bytes(b"mine")
    session.steps.pop()
    export_session(session, tmp_path, "html", out)
    assert not (out / "images" / "step-03.png").exists()
    assert not (out / "guide.pdf").exists()
    assert personal.read_bytes() == b"mine"


def test_failed_replacement_restores_export(tmp_path, monkeypatch):
    from pathlib import Path

    import pytest

    session = _prepare(tmp_path)
    out = tmp_path / "export"
    export_session(session, tmp_path, "md", out)
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    replace = Path.replace

    def fail_one(path, dest):
        if path.name == "step-02.png" and path.parent != out / "images":
            raise PermissionError("locked")
        return replace(path, dest)

    monkeypatch.setattr(Path, "replace", fail_one)
    session.steps.pop()
    with pytest.raises(PermissionError):
        export_session(session, tmp_path, "html", out)
    assert before == {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
