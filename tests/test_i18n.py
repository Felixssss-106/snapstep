"""Language selection through settings, startup, and the desktop interface."""

import json
from datetime import datetime
from pathlib import Path
from string import Formatter
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from snapstep.config import Config, load_config, save_config
from snapstep.i18n import set_language, tr
from snapstep.models import Session, Step
from snapstep.ui.settings import SettingsDialog


@pytest.fixture(autouse=True)
def language_environment(tmp_path, monkeypatch):
    monkeypatch.setattr("snapstep.config.config_path", lambda: tmp_path / "config.json")
    set_language("zh")
    yield
    set_language("zh")


def _app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("value", [None, "fr", 42, [], {}])
def test_invalid_interface_language_uses_chinese(tmp_path, value):
    (tmp_path / "config.json").write_text(json.dumps({"language": value}), encoding="utf-8")
    assert load_config().language == "zh"


def test_legacy_config_and_language_roundtrip(tmp_path):
    (tmp_path / "config.json").write_text('{"api": {"language": "en"}}', encoding="utf-8")
    cfg = load_config()
    assert cfg.language == "zh"
    assert cfg.api.language == "en"
    cfg.language = "en"
    cfg.api.language = "zh"
    save_config(cfg)
    assert load_config().language == "en"
    assert load_config().api.language == "zh"


def test_settings_saves_and_restores_both_languages():
    app = _app()
    cfg = Config()
    cfg.api.model = "custom-model"
    save_config(cfg)
    dialog = SettingsDialog()
    assert dialog.combo_ui_language.currentData() == "zh"
    dialog.combo_ui_language.setCurrentIndex(dialog.combo_ui_language.findData("en"))
    dialog._save_and_accept()

    assert load_config().language == "en"
    assert load_config().api.language == "zh"
    assert load_config().api.model == "custom-model"
    reopened = SettingsDialog()
    assert reopened._dialog.windowTitle() == "Settings"
    assert [reopened.tabs.tabText(i) for i in range(4)] == [
        "Recording", "AI Writing", "Export", "About"
    ]
    assert reopened.combo_ui_language.currentData() == "en"
    reopened.combo_ui_language.setCurrentIndex(reopened.combo_ui_language.findData("zh"))
    reopened._save_and_accept()
    assert load_config().language == "zh"
    assert tr("保存") == "保存"
    app.processEvents()


def test_cancel_keeps_the_saved_language():
    app = _app()
    save_config(Config(language="en"))
    dialog = SettingsDialog()
    dialog.combo_ui_language.setCurrentIndex(dialog.combo_ui_language.findData("zh"))
    dialog._dialog.reject()
    assert load_config().language == "en"
    assert tr("保存") == "Save"
    app.processEvents()


def test_failed_save_does_not_apply_language(monkeypatch):
    app = _app()
    errors = []

    def fail_save(_cfg):
        raise PermissionError("read only")

    monkeypatch.setattr("snapstep.ui.settings.save_config", fail_save)
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: errors.append(args))
    dialog = SettingsDialog()
    dialog.combo_ui_language.setCurrentIndex(dialog.combo_ui_language.findData("en"))
    dialog._save_and_accept()
    assert errors
    assert tr("保存") == "保存"
    assert load_config().language == "zh"
    dialog._dialog.reject()
    app.processEvents()


def test_tray_and_recording_controls_switch_without_restart(monkeypatch):
    app = _app()
    from snapstep.ui.tray import TrayApp

    monkeypatch.setattr(TrayApp, "_start_hotkey", lambda self: None)
    monkeypatch.setattr(QSystemTrayIcon, "show", lambda self: None)
    monkeypatch.setattr(QSystemTrayIcon, "showMessage", lambda *args: None)
    chosen_language = "en"

    def save_settings(dialog):
        dialog.combo_ui_language.setCurrentIndex(
            dialog.combo_ui_language.findData(chosen_language)
        )
        dialog._save_and_accept()
        return True

    monkeypatch.setattr(SettingsDialog, "run", save_settings)
    tray = TrayApp()
    try:
        tray._show_update_notice(SimpleNamespace(version="9.0", release_url="https://example.com"))
        tray._open_settings()
        assert tray.config.language == "en"
        assert tray.action_toggle.text() == "Start recording"
        assert tray.action_settings.text() == "Settings…"
        assert tray.menu_recent.title() == "Recent guides"
        assert tray.capsule.state_label.text() == "Recording"
        assert tray.capsule.pause_button.text().strip() == "Pause"
        assert tray.capsule.pause_button.toolTip().startswith("Pause recording")
        assert tray.toast.open_button.text() == "Open folder"
        assert tray._note_popover.add_button.text() == "Add"
        assert "Release notes" in tray.update_notice.text()
        tray.capsule.set_paused(True)
        assert tray.capsule.pause_button.text().strip() == "Resume"

        chosen_language = "zh"
        tray._open_settings()
        assert tray.action_settings.text() == "设置…"
        assert tray._note_popover.add_button.text() == "添加"
        assert tray.toast.open_button.text() == "打开文件夹"
    finally:
        tray.capsule.hide()
        tray.toast.hide()
        tray.progress.hide()
        tray._note_popover.hide()
        tray.tray.hide()
        tray.menu.close()
        app.processEvents()


def test_english_editor_preserves_document_text_and_action_values(tmp_path):
    app = _app()
    from snapstep.ui.session_editor import SessionEditorDialog, step_summary

    cfg = Config(language="en")
    session = Session(title="我的教程", intro="保留原始内容")
    session.steps = [Step(index=1, action="left_click", title="我的步骤", description="原始说明")]
    editor = SessionEditorDialog(session, tmp_path, config=cfg)
    try:
        assert editor.finish_button.text() == "Finish and export"
        assert editor.blocks[0].action_combo.currentText() == "Left-click"
        assert editor.blocks[0].action_combo.currentData() == "left_click"
        assert editor.page_title.text() == "我的教程"
        assert editor.blocks[0].title_edit.text() == "我的步骤"
        assert editor.blocks[0].description_edit.toPlainText() == "原始说明"
        assert step_summary(Step(action="shortcut", shortcut="Ctrl+S")) == "Shortcut Ctrl+S"
        assert editor.preview_label.text() == "Step 1 · Current screenshot"
        assert cfg.api.language == "zh"
    finally:
        editor._dialog.done(0)
        app.processEvents()


def test_recent_sessions_use_english_dates_and_step_counts(tmp_path):
    from snapstep.recents import RecentSession

    set_language("en")
    entry = RecentSession(tmp_path, "Guide", 3, datetime.now().isoformat(), None)
    assert entry.when_text.startswith("Today ")
    assert entry.subtitle.startswith("3 steps · Today ")


def test_translation_placeholders_match_and_unknown_text_is_preserved():
    import snapstep.i18n

    catalog = json.loads(
        (Path(snapstep.i18n.__file__).parent / "resources/locales/en.json").read_text(
            encoding="utf-8"
        )
    )
    formatter = Formatter()
    for source, translation in catalog.items():
        source_fields = {field for _, field, _, _ in formatter.parse(source) if field}
        forms = translation.values() if isinstance(translation, dict) else [translation]
        for form in forms:
            translated_fields = {field for _, field, _, _ in formatter.parse(form) if field}
            assert source_fields == translated_fields, source
    set_language("en")
    assert tr("步骤 {index}", index=4) == "Step 4"
    assert tr("{count} 步", count=1) == "1 step"
    assert tr("{count} 步", count=2) == "2 steps"
    assert tr("custom {text}") == "custom {text}"
