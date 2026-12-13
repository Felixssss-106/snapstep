"""设置窗口中的协议选择与保存行为。"""

from PySide6.QtWidgets import QApplication

from snapstep.config import Config


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_api_protocol_selector_loads_and_preset_rules(monkeypatch):
    app = _app()
    cfg = Config()
    cfg.api.protocol = "anthropic"
    monkeypatch.setattr("snapstep.ui.settings.load_config", lambda: cfg)

    from snapstep.ui.settings import SettingsDialog

    dialog = SettingsDialog()
    assert dialog.combo_protocol.currentText() == "anthropic"

    dialog._apply_preset("OpenAI")
    assert dialog.combo_protocol.currentText() == "openai"
    dialog.combo_protocol.setCurrentText("anthropic")
    dialog._apply_preset("自定义")
    assert dialog.combo_protocol.currentText() == "anthropic"
    dialog._dialog.close()
    app.processEvents()


def test_api_protocol_is_saved(monkeypatch):
    app = _app()
    cfg = Config()
    monkeypatch.setattr("snapstep.ui.settings.load_config", lambda: cfg)
    saved = []
    monkeypatch.setattr("snapstep.ui.settings.save_config", lambda value: saved.append(value))

    from snapstep.ui.settings import SettingsDialog

    dialog = SettingsDialog()
    dialog.combo_protocol.setCurrentText("anthropic")
    dialog._save_and_accept()

    assert saved == [cfg]
    assert cfg.api.protocol == "anthropic"
    app.processEvents()


def test_settings_has_four_tabs_and_about_page(monkeypatch):
    app = _app()
    cfg = Config()
    monkeypatch.setattr("snapstep.ui.settings.load_config", lambda: cfg)

    from snapstep.ui.settings import SettingsDialog

    dialog = SettingsDialog()
    assert [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())] == [
        "录制",
        "AI 文案",
        "导出",
        "关于",
    ]
    # 关于页签：版本号与项目主页都在
    from snapstep import __version__

    assert __version__ in dialog.version_label.text()
    from PySide6.QtWidgets import QLabel

    labels = [
        child.text()
        for child in dialog.tabs.widget(3).findChildren(QLabel)
        if "github.com/Felixssss-106/snapstep" in child.text()
    ]
    assert labels
    dialog._dialog.close()
    app.processEvents()


def test_ai_status_reflects_configuration(monkeypatch):
    app = _app()
    cfg = Config()
    monkeypatch.setattr("snapstep.ui.settings.load_config", lambda: cfg)

    from snapstep.ui.settings import SettingsDialog

    dialog = SettingsDialog()
    assert "未配置" in dialog.ai_status.text()
    dialog.edit_base_url.setText("https://api.example.com/v1")
    dialog.edit_model.setText("m")
    dialog.edit_key.setText("k")
    assert "已配置" in dialog.ai_status.text()
    dialog._dialog.close()
    app.processEvents()


def test_team_and_template_fields_are_persisted(monkeypatch):
    app = _app()
    cfg = Config()
    monkeypatch.setattr("snapstep.ui.settings.load_config", lambda: cfg)
    saved = []
    monkeypatch.setattr("snapstep.ui.settings.save_config", lambda value: saved.append(value))

    from snapstep.ui.settings import SettingsDialog

    dialog = SettingsDialog()
    dialog.edit_team.setText("某某团队")
    dialog.edit_template.setText("D:/templates")
    dialog._save_and_accept()

    assert saved and saved[0].export.team == "某某团队"
    assert saved[0].export.template == "D:/templates"
    app.processEvents()
