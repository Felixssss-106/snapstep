"""SnapStep 配置：JSON 持久化在 ~/.snapstep/config.json。"""

from __future__ import annotations

import json
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

# 设置界面里的 API 预设（OpenAI 兼容端点）
API_PRESETS: dict[str, dict[str, str]] = {
    "GLM 智谱": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
    },
    "DeepSeek": {
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
    "自定义": {"base_url": "", "model": ""},
}


@dataclass
class CaptureConfig:
    settle_max_ms: int = 1500  # 点击后等待界面稳定的上限，期间持续比对帧，稳定即取「稳定帧」
    image_format: str = "png"
    filter_idle_clicks: bool = True  # 停止时自动剔除画面无变化且无输入的无效点击


@dataclass
class PrivacyConfig:
    privacy_mode: bool = False  # 开启后完全不截屏，只记录步骤
    mask_passwords: bool = True  # 密码框键入不记录明文（尽力检测）


@dataclass
class ApiConfig:
    base_url: str = ""  # 为空时不调用 AI，走本地模板文案
    api_key: str = ""
    model: str = ""
    language: str = "zh"  # AI 文案语言：zh / en


@dataclass
class ExportConfig:
    format: str = "html"  # md / html / docx
    embed_images: bool = True  # HTML 单文件内嵌 base64，方便直接分享
    dir: str = ""  # 自定义导出目录（空 = 默认 <会话目录>/export）；支持 ~，相对路径基于用户主目录


@dataclass
class Config:
    hotkey: str = "<ctrl>+<alt>+s"  # 开始/停止录制（GUI 生效）
    capture: CaptureConfig = field(default_factory=CaptureConfig)
    privacy: PrivacyConfig = field(default_factory=PrivacyConfig)
    api: ApiConfig = field(default_factory=ApiConfig)
    export: ExportConfig = field(default_factory=ExportConfig)

    def ai_enabled(self) -> bool:
        return bool(self.api.base_url and self.api.api_key and self.api.model)


def config_dir() -> Path:
    return Path.home() / ".snapstep"


def sessions_dir() -> Path:
    return config_dir() / "sessions"


def config_path() -> Path:
    return config_dir() / "config.json"


def load_config() -> Config:
    """加载配置；文件缺失或字段不完整时按默认值补齐。"""
    path = config_path()
    cfg = Config()
    if not path.exists():
        return cfg
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return cfg
    cfg.hotkey = data.get("hotkey", cfg.hotkey)
    for section, cls in (
        ("capture", CaptureConfig),
        ("privacy", PrivacyConfig),
        ("api", ApiConfig),
        ("export", ExportConfig),
    ):
        raw = data.get(section, {})
        current = getattr(cfg, section)
        for f in cls.__dataclass_fields__:
            if f in raw:
                setattr(current, f, raw[f])
    return cfg


def save_config(cfg: Config) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(asdict(cfg), ensure_ascii=False, indent=2)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f"{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(payload)
        temporary_path.replace(path)
    except OSError:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    return path
