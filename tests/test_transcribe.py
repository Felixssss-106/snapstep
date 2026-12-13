"""录制语音的 ASR 文案：可选依赖，缺失时安静降级。"""

from snapstep.transcribe import transcribe_session


def test_transcribe_is_optional_and_reports_unavailable_without_audio(tmp_path):
    result = transcribe_session(tmp_path)
    assert result.available is False
    assert result.text == ""


def test_transcribe_reads_script_when_model_is_faked(tmp_path, monkeypatch):
    audio = tmp_path / "narration.wav"
    audio.write_bytes(b"RIFF")
    seen = {}

    class FakeModel:
        def transcribe(self, path, language=None):  # noqa: ARG002
            seen["path"] = path
            return [SimpleSegment("先打开设置页"), SimpleSegment("再点击保存")], object()

    import snapstep.transcribe as module

    monkeypatch.setattr(module, "_load_audio", lambda _dir: audio)
    monkeypatch.setattr(module, "_load_model", lambda _language: FakeModel())
    result = transcribe_session(tmp_path)
    assert result.available is True
    assert result.turns == ["先打开设置页", "再点击保存"]
    assert seen["path"] == str(audio)


class SimpleSegment:
    def __init__(self, text):
        self.text = text
