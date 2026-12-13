"""PDF 导出：逐页渲染步骤标题/说明/截图，生成可分享的 PDF。"""

from snapstep.cli import _build_demo_session, _render_demo_screenshots
from snapstep.export.pdf_export import export_pdf, render_step_page
from snapstep.models import Session, Step
from snapstep.writer import TemplateWriter, apply_copy


def _session(tmp_path):
    session = _build_demo_session()
    _render_demo_screenshots(session, tmp_path)
    apply_copy(session, TemplateWriter("zh"), None)
    return session


def test_export_pdf_creates_multipage_pdf(tmp_path):
    session = _session(tmp_path)
    out_dir = tmp_path / "export"
    out_dir.mkdir()
    images = {step.index: tmp_path / step.screenshot for step in session.steps}

    path = export_pdf(session, images, out_dir)

    assert path == out_dir / "guide.pdf"
    data = path.read_bytes()
    assert data.startswith(b"%PDF")
    # 封面 + 每步一页
    assert data.count(b"/Type /Page") >= len(session.steps) + 1


def test_render_step_page_draws_pixels_for_cjk_text(tmp_path):
    session = _session(tmp_path)
    step = session.steps[0]
    page = render_step_page(step, tmp_path / step.screenshot, page_size=(595, 842))
    assert page.size == (595, 842)
    assert page.mode == "RGB"
    # 页面不是纯白：标题/说明文字至少画上了像素
    colors = page.convert("L").getcolors(maxcolors=1 << 16)
    assert max(count for count, _ in colors) < page.width * page.height


def test_export_pdf_without_screenshots_still_works(tmp_path):
    session = Session(title="纯文字教程")
    session.steps.append(Step(index=1, title="第一步", description="没有截图也能导出"))
    out_dir = tmp_path / "export"
    out_dir.mkdir()
    path = export_pdf(session, {}, out_dir)
    assert path.read_bytes().startswith(b"%PDF")
