"""录制讲解语音的转写（可选功能）。

录音文件从会话目录的 narration.wav 读取；只有安装了 faster-whisper
且确实存在录音时才会真正转写，其余情况安静返回「不可用」，
录制与导出流程不受影响。

本模块刻意不依赖音频设备库：录音由系统录音工具或用户自己的录音
流程产出，SnapStep 只负责把录音转成文字并挂到步骤上。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .log import log_error

AUDIO_NAMES = ("narration.wav", "narration.mp3", "narration.m4a")


@dataclass
class Transcript:
    available: bool = False
    text: str = ""
    turns: list[str] = field(default_factory=list)


def _load_audio(session_dir: Path) -> Path | None:
    for name in AUDIO_NAMES:
        candidate = session_dir / name
        if candidate.is_file():
            return candidate
    return None


def _load_model(language: str):
    from faster_whisper import WhisperModel

    return WhisperModel("small", device="cpu", compute_type="int8")


def transcribe_session(session_dir: Path, language: str = "zh") -> Transcript:
    audio = _load_audio(session_dir)
    if audio is None:
        return Transcript()
    try:
        model = _load_model(language)
        segments, _info = model.transcribe(str(audio), language=language)
        turns = [segment.text.strip() for segment in segments if segment.text.strip()]
    except Exception as exc:  # 缺依赖、模型下载失败、音频解码失败都安静降级
        log_error(f"transcribe unavailable: {exc}")
        return Transcript()
    return Transcript(available=True, text="".join(turns), turns=turns)
