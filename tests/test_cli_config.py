"""CLI 配置输出不得泄露 API Key。"""

from types import SimpleNamespace

from snapstep.cli import _config_to_dict, cmd_config
from snapstep.config import Config


def test_config_list_and_get_mask_api_key(capsys):
    cfg = Config()
    cfg.api.api_key = "sk-secret-tail-123"

    data = _config_to_dict(cfg)
    assert data["api"]["api_key"] == "<已设置，值已隐藏>"

    args = SimpleNamespace(config_action="get", key="api.api_key", value=None)
    assert cmd_config(args, cfg) == 0
    output = capsys.readouterr().out
    assert "已设置" in output
    assert "sk-secret" not in output
    assert "123" not in output


def test_config_set_confirmation_hides_api_key(monkeypatch, capsys):
    cfg = Config()
    saved = []
    monkeypatch.setattr("snapstep.cli.save_config", lambda value: saved.append(value))
    args = SimpleNamespace(
        config_action="set",
        key="api.api_key",
        value="sk-test-fake-456",
    )

    assert cmd_config(args, cfg) == 0
    output = capsys.readouterr().out
    assert saved == [cfg]
    assert "值已隐藏" in output
    assert "sk-test-fake-456" not in output
    assert "456" not in output


def test_config_accepts_pdf_format(monkeypatch):
    cfg = Config()
    monkeypatch.setattr("snapstep.cli.save_config", lambda _value: None)
    args = SimpleNamespace(config_action="set", key="export.format", value="pdf")

    assert cmd_config(args, cfg) == 0
    assert cfg.export.format == "pdf"


def test_cli_export_passes_explicit_output_directory(tmp_path, monkeypatch, capsys):
    from snapstep.cli import cmd_export
    from snapstep.models import Session

    session_dir = tmp_path / "session"
    session_dir.mkdir()
    Session().save(session_dir)
    target = tmp_path / "chosen-export"
    seen = {}

    def fake_export(_session, _directory, _config, **kwargs):
        seen.update(kwargs)
        return "template", []

    monkeypatch.setattr("snapstep.cli.generate_and_export", fake_export)
    args = SimpleNamespace(session_dir=str(session_dir), out=str(target), format="pdf", no_ai=True)

    assert cmd_export(args, Config()) == 0
    assert seen == {"fmt": "pdf", "use_ai": False, "out_dir": target}


def test_cli_export_returns_failure_after_partial_export(tmp_path, monkeypatch, capsys):
    from snapstep.cli import cmd_export
    from snapstep.export import ExportError
    from snapstep.models import Session

    Session().save(tmp_path)
    succeeded = tmp_path / "guide.md"

    def fail_export(*_args, **_kwargs):
        raise ExportError({"docx": OSError("disk full")}, [succeeded])

    monkeypatch.setattr("snapstep.cli.generate_and_export", fail_export)
    args = SimpleNamespace(session_dir=str(tmp_path), out=None, format="all", no_ai=True)

    assert cmd_export(args, Config()) == 1
    output = capsys.readouterr().err
    assert "guide.md" in output
    assert "docx" in output
