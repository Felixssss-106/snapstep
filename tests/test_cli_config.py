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
