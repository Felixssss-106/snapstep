"""文档式整理窗口：结构、选择、移动、删除、保存。"""


from snapstep.models import Session, Step
from snapstep.ui.session_editor import SessionEditorDialog, redact_image_region, step_summary


def _session_with_steps(tmp_path, count=3):
    session = Session(title="发布新文章", intro="本文介绍如何发布。")
    session.steps = [
        Step(
            index=i,
            action="left_click",
            title=f"步骤标题 {i}",
            description=f"说明 {i}",
        )
        for i in range(1, count + 1)
    ]
    return session


def test_step_summary_translates_actions():
    assert step_summary(Step(action="left_click")) == "点击目标"
    assert step_summary(Step(action="drag")) == "拖动"
    assert step_summary(Step(action="shortcut", shortcut="Ctrl+S")) == "快捷键 Ctrl+S"
    typed = Step(action="left_click")
    from snapstep.models import TypedRun

    typed.typed_runs = [TypedRun(text="abc")]
    assert step_summary(typed) == "输入文字"


def test_editor_builds_document_layout(tmp_path):
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    session = _session_with_steps(tmp_path)
    editor = SessionEditorDialog(session, tmp_path)
    assert editor._dialog.width() >= 1200
    assert len(editor.blocks) == 3
    assert editor.step_list.count() == 3
    # 第一个步骤默认展开，其余折叠（isVisible 依赖窗口显示，这里看显隐属性）
    assert not editor.blocks[0].detail.isHidden()
    assert editor.blocks[1].detail.isHidden()
    editor._dialog.close()
    app.processEvents()


def test_editor_move_and_delete_steps(tmp_path):
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    session = _session_with_steps(tmp_path)
    editor = SessionEditorDialog(session, tmp_path)

    editor.move_block(session.steps[0], 1)
    assert [step.title for step in session.steps] == ["步骤标题 2", "步骤标题 1", "步骤标题 3"]
    assert [step.index for step in session.steps] == [1, 2, 3]

    editor.delete_block(session.steps[-1])
    assert len(session.steps) == 2
    editor._dialog.close()
    app.processEvents()


def test_editor_saves_edited_fields(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    session = _session_with_steps(tmp_path, count=1)
    editor = SessionEditorDialog(session, tmp_path)
    editor.page_title.setText("改过的教程标题")
    editor.blocks[0].title_edit.setText("改过的步骤标题")
    editor.blocks[0].description_edit.setPlainText("改过的说明")
    editor._accept()

    loaded = Session.load(tmp_path)
    assert loaded.title == "改过的教程标题"
    assert loaded.steps[0].title == "改过的步骤标题"
    assert loaded.steps[0].description == "改过的说明"


def test_editor_disables_capture_buttons_in_privacy_mode(tmp_path):
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    session = _session_with_steps(tmp_path, count=1)
    editor = SessionEditorDialog(session, tmp_path, allow_capture=False)
    block = editor.blocks[0]
    assert not block.retaken_image_button.isEnabled()
    assert not block.replace_image_button.isEnabled()
    assert not block.blur_button.isEnabled()
    editor._dialog.close()
    app.processEvents()


def test_redact_modes_produce_different_pixels(tmp_path):
    from PIL import Image

    source = tmp_path / "s.png"
    Image.new("RGB", (60, 40), (255, 255, 255)).save(source)
    blur = tmp_path / "blur.png"
    solid = tmp_path / "solid.png"
    redact_image_region(source, blur, (10, 10, 40, 30), mode="blur")
    redact_image_region(source, solid, (10, 10, 40, 30), mode="solid")
    with Image.open(solid) as img:
        assert img.getpixel((20, 20)) == (36, 38, 44)
    with Image.open(blur) as img:
        assert img.getpixel((20, 20)) != (36, 38, 44)
