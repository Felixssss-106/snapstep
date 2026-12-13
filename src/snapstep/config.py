"""SnapStep 配置：JSON 持久化在 ~/.snapstep/config.json。"""

from __future__ import annotations

import json
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

API_PRESETS: dict[str, dict[str, str]] = {
    "GLM 智谱": {
        "protocol": "openai",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
    },
    "DeepSeek": {
        "protocol": "openai",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    "OpenAI": {
        "protocol": "openai",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
    "自定义": {"protocol": "", "base_url": "", "model": ""},
}
API_PROTOCOLS = ("openai", "anthropic")
CONFIG_SCHEMA_VERSION = 2


@dataclass
class CaptureConfig:
    settle_max_ms: int = 1500  # 点击后等待界面稳定的上限，期间持续比对帧，稳定即取「稳定帧」
    image_format: str = "png"
    filter_idle_clicks: bool = False  # 默认保留无画面变化的操作，避免漏录
    capture_control_names: bool = True  # 使用 Windows UI Automation 记录控件名称（尽力而为）
    record_shortcuts: bool = True  # 把 Ctrl+S 等组合键记成「快捷键步骤」


@dataclass
class PrivacyConfig:
    privacy_mode: bool = False  # 开启后完全不截屏，只记录步骤
    mask_passwords: bool = True  # 密码框键入不记录明文（尽力检测）


@dataclass
class ApiConfig:
    protocol: str = "openai"
    base_url: str = ""  # 为空时不调用 AI，走本地模板文案
    api_key: str = ""
    model: str = ""
    language: str = "zh"  # AI 文案语言：zh / en
    vision: bool = False  # 把截图上传给视觉模型读控件（关闭时只发文字摘要）


@dataclass
class ExportConfig:
    format: str = "html"  # md / html / docx / pdf
    embed_images: bool = True  # HTML 单文件内嵌 base64，方便直接分享
    dir: str = ""  # 自定义导出目录（空 = 默认 <会话目录>/export）；支持 ~，相对路径基于用户主目录
    mask_sensitive: bool = True  # 导出时自动打码手机号/邮箱/身份证/银行卡
    team: str = ""  # 教程页脚署名（团队/公司名，留空不显示）
    template: str = ""  # 自定义 HTML 模板目录（空 = 内置模板）；目录内放 guide.html.j2


@dataclass
class Config:
    hotkey: str = "<ctrl>+<alt>+s"  # 开始/停止录制（GUI 生效）
    pause_hotkey: str = "<ctrl>+<alt>+p"  # 暂停/继续录制（GUI 生效）
    note_hotkey: str = "<ctrl>+<alt>+n"  # 插入备注（GUI 生效）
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


def _coerce_value(default, value, section: str, field: str):
    """只接受与默认值兼容的配置类型；损坏的单项不会拖垮整份配置。"""
    if isinstance(default, bool):
        return value if isinstance(value, bool) else default
    if type(default) is int:
        if isinstance(value, bool) or not isinstance(value, int):
            return default
        if section == "capture" and field == "settle_max_ms":
            return min(max(value, 0), 5000)
        return value
    if isinstance(default, str):
        if not isinstance(value, str):
            return default
        if section == "api" and field == "protocol":
            value = value.lower()
            return value if value in API_PROTOCOLS else default
        if section == "api" and field == "language":
            return value.lower() if value.lower() in ("zh", "en") else default
        if section == "export" and field == "format":
            return value.lower() if value.lower() in ("md", "html", "docx", "pdf") else default
        if section == "capture" and field == "image_format":
            return value.lower() if value.lower() in ("png", "jpeg") else default
        return value
    return default


def load_config() -> Config:
    """加载配置；文件损坏、字段缺失或类型错误时逐项按默认值修正。"""
    path = config_path()
    cfg = Config()
    if not path.exists():
        return cfg
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return cfg
    if not isinstance(data, dict):
        return cfg
    schema_version = data.get("_schema_version", 1)
    for field_name in ("hotkey", "pause_hotkey", "note_hotkey"):
        if field_name in data:
            setattr(
                cfg,
                field_name,
                _coerce_value(getattr(cfg, field_name), data[field_name], "", field_name),
            )
    for section, cls in (
        ("capture", CaptureConfig),
        ("privacy", PrivacyConfig),
        ("api", ApiConfig),
        ("export", ExportConfig),
    ):
        raw = data.get(section, {})
        if not isinstance(raw, dict):
            raw = {}
        current = getattr(cfg, section)
        for f in cls.__dataclass_fields__:
            if f in raw:
                current_value = getattr(current, f)
                setattr(
                    current,
                    f,
                    _coerce_value(current_value, raw[f], section, f),
                )
    if not isinstance(schema_version, int) or schema_version < CONFIG_SCHEMA_VERSION:
        # 旧版本默认打开了相似画面过滤，升级后改为保留所有操作步骤。
        cfg.capture.filter_idle_clicks = False
    return cfg


def save_config(cfg: Config) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(cfg)
    data["_schema_version"] = CONFIG_SCHEMA_VERSION
    payload = json.dumps(data, ensure_ascii=False, indent=2)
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
