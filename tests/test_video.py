"""全程录屏使用隔离的桌面和输入事件，避免录入运行测试的电脑。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

from PIL import Image

from snapstep.config import Config
from snapstep.models import Session, Step
from snapstep.writer import TemplateWriter


def test_local_desktop_instructions_preserve_manual_copy():
    session = Session(steps=[
        Step(index=1, action="left_click", window_title="outputs - 文件资源管理器",
             control_name="最小化", title="步骤 1",
             description="在「outputs - 文件资源管理器」中，左键点击「最小化」。"),
        Step(index=2, action="select_rect", window_title="Program Manager",
             click_x=100, click_y=200, drag_end_x=150, drag_end_y=90,
             description="在「Program Manager」中，框选区域。"),
        Step(index=3, window_title="Program Manager", description="我写的提示。"),
    ])
    writer = TemplateWriter()
    writer.write(session)
    assert "右上角" in session.steps[0].description
    assert "右上方" in session.steps[1].description
    assert "松开左键" in session.steps[1].description
    assert session.steps[2].description == "我写的提示。"
    original = session.to_dict()
    writer.write(session)
    assert session.to_dict() == original


def test_record_and_extract_before_click(monkeypatch, tmp_path, fake_pynput):
    import time

    from pynput import mouse

    from snapstep.privacy import ControlInfo
    from snapstep.recorder import Recorder
    from snapstep.video import VIDEO, ScreenCapture, VideoReader

    monitor = dict(width=320, height=180, left=-320, top=0)
    client = MagicMock()
    client.__enter__.return_value = client
    client.monitors = [monitor, monitor]
    color = ["red"]

    def grab(area):
        image = Image.new("RGBA", (area["width"], area["height"]), color[0])
        return SimpleNamespace(raw=image.tobytes("raw", "BGRA"))

    client.grab.side_effect = grab
    monkeypatch.setattr(ScreenCapture, "_client", lambda _: client)
    monkeypatch.setattr("pynput.keyboard.Listener", MagicMock())
    monkeypatch.setattr("pynput.mouse.Listener", MagicMock())
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "文件夹")
    monkeypatch.setattr("snapstep.privacy.control_info_at_point", lambda *_: ControlInfo(
        "最小化" if color[0] == "red" else "桌面", "ButtonControl"
    ))
    recorder = Recorder(Config(), tmp_path)
    recorder.start()
    try:
        recorder._on_click(-75, 15, mouse.Button.left, True)
        color[0] = "blue"
        recorder._on_click(-75, 15, mouse.Button.left, False)
        time.sleep(0.24)
        recorder._checkpoint()
        draft = Session.load(tmp_path)
        assert draft.interrupted and draft.frame_times
        recorder.pause()
        stamp = recorder.video.now()
        time.sleep(0.12)
        assert recorder.video.now() == stamp
        recorder.resume()
    finally:
        recorder.stop_and_save()
    from snapstep.video import recover_draft

    assert recover_draft(tmp_path, draft, Config().capture) == 0
    assert not draft.interrupted and draft.steps[0].screenshot
    assert (tmp_path / VIDEO).exists()
    saved = Session.load(tmp_path)
    assert len(saved.frame_times) > 1
    step = saved.steps[0]
    assert step.control_name == "最小化" and step.monitor_left == -320
    with Image.open(tmp_path / step.screenshot) as image:
        assert image.getpixel((0, 0))[0] > 200
    reader = VideoReader(tmp_path, saved)
    try:
        assert reader.read(saved.frame_times[-1], step).getpixel((0, 0))[2] > 200
    finally:
        reader.close()


def test_privacy_suppresses_video(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder
    from snapstep.video import VIDEO

    monkeypatch.setattr("pynput.keyboard.Listener", MagicMock())
    monkeypatch.setattr("pynput.mouse.Listener", MagicMock())
    video = MagicMock()
    monkeypatch.setattr("snapstep.video.ScreenVideo", video)
    config = Config()
    config.privacy.privacy_mode = True
    recorder = Recorder(config, tmp_path)
    recorder.start()
    recorder.stop_and_save()
    video.assert_not_called()
    assert not (tmp_path / VIDEO).exists()


def test_low_space_falls_back_to_screenshots(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    monkeypatch.setattr(fake_pynput.keyboard, "Listener", MagicMock())
    monkeypatch.setattr(fake_pynput.mouse, "Listener", MagicMock())
    monkeypatch.setattr("snapstep.video.shutil.disk_usage", lambda _: SimpleNamespace(free=1))
    recorder = Recorder(Config(), tmp_path)
    recorder.start()
    recorder.stop_and_save()
    assert recorder.video is None and "512 MB" in recorder.warning
