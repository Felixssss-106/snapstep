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
    assert editor.blocks[1] is None
    editor.step_list.setCurrentRow(1)
    assert editor.blocks[0].detail.isHidden()
    assert not editor.blocks[1].detail.isHidden()
    editor._dialog.done(0)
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
    editor._dialog.done(0)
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


def test_editor_action_correction_updates_generated_description(tmp_path):
    from PySide6.QtWidgets import QApplication

    from snapstep.writer import TemplateWriter

    QApplication.instance() or QApplication([])
    session = _session_with_steps(tmp_path, count=1)
    session.steps[0].description = None
    TemplateWriter().write(session)
    editor = SessionEditorDialog(session, tmp_path)
    block = editor.blocks[0]

    block.action_combo.setCurrentIndex(block.action_combo.findData("right_click"))
    editor._save_fields(session.steps[0])

    assert session.steps[0].action == "right_click"
    assert "右键点击" in session.steps[0].description
    editor._dialog.done(0)


def test_editor_action_correction_preserves_custom_description(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    session = _session_with_steps(tmp_path, count=1)
    editor = SessionEditorDialog(session, tmp_path)
    block = editor.blocks[0]

    block.action_combo.setCurrentIndex(block.action_combo.findData("right_click"))
    editor._save_fields(session.steps[0])

    assert session.steps[0].action == "right_click"
    assert session.steps[0].description == "说明 1"
    editor._dialog.done(0)


def test_editor_disables_capture_buttons_in_privacy_mode(tmp_path):
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    session = _session_with_steps(tmp_path, count=1)
    editor = SessionEditorDialog(session, tmp_path, allow_capture=False)
    block = editor.blocks[0]
    assert not block.retaken_image_button.isEnabled()
    assert not block.replace_image_button.isEnabled()
    assert not block.blur_button.isEnabled()
    editor._dialog.done(0)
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


def test_batch_shortcuts_and_undo(tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    session = _session_with_steps(tmp_path)
    editor = SessionEditorDialog(session, tmp_path)
    editor._dialog.show()
    editor._dialog.activateWindow()
    items = editor.step_list
    items.setFocus()
    app.processEvents()
    items.item(1).setSelected(True)
    QTest.keyClick(items, Qt.Key_Down, Qt.AltModifier)
    assert session.steps[0].title == '步骤标题 3'
    QTest.keyClick(items, Qt.Key_M, Qt.ControlModifier)
    assert session.steps[-1].description == '说明 1\n说明 2'
    QTest.keyClick(items, Qt.Key_Z, Qt.ControlModifier)
    assert len(session.steps) == 3
    QTest.keyClick(items, Qt.Key_Y, Qt.ControlModifier)
    assert len(session.steps) == 2
    QTest.keyClick(items, Qt.Key_Delete)
    assert len(session.steps) == 1
    editor._dialog.done(0)


def test_edit_final_input_and_preserve_secrets(tmp_path):
    from PySide6.QtWidgets import QApplication

    from snapstep.models import TypedRun
    from snapstep.writer import TemplateWriter

    QApplication.instance() or QApplication([])
    session = Session(steps=[
        Step(index=1, action="shortcut", shortcut="Ctrl+V", typed_runs=[TypedRun("pinyin1")]),
        Step(index=2, typed_runs=[TypedRun("••••", True)]),
    ])
    TemplateWriter().write(session)
    editor = SessionEditorDialog(session, tmp_path)
    editor.step_list.setCurrentRow(1)
    assert editor.blocks[1].input_edit is None
    editor.step_list.setCurrentRow(0)
    editor.blocks[0].input_edit.setText("拼音")
    editor._accept()
    saved = Session.load(tmp_path)
    assert saved.steps[0].typed_text() == "拼音"
    assert "拼音" in saved.steps[0].description and "pinyin1" not in repr(saved)


def test_close_review_saves_only_draft(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox

    app = QApplication.instance() or QApplication([])
    editor = SessionEditorDialog(_session_with_steps(tmp_path), tmp_path)
    editor.blocks[0].title_edit.setText("修改后")
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Save)
    editor._dialog.reject()
    assert editor._dialog.result() == 0
    assert Session.load(tmp_path).steps[0].title == "修改后"
    assert not (tmp_path / "export").exists()
    app.processEvents()
