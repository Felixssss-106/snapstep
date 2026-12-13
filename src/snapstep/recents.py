"""最近会话列表（托盘「最近的教程」子菜单的数据来源）。

会话目录是 ~/.snapstep/sessions/%Y%m%d-%H%M%S，重名时加 -2/-3 后缀，
目录名本身的字典序就是时间顺序，排序按目录名即可。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import sessions_dir
from .models import Session


@dataclass(frozen=True)
class RecentSession:
    dir: Path
    title: str
    steps: int
    created_at: str
    screenshot: Path | None

    @property
    def when_text(self) -> str:
        """「今天 10:24」「昨天 18:02」「12月8日」；解析失败返回空串。"""
        try:
            moment = datetime.fromisoformat(self.created_at)
        except (TypeError, ValueError):
            return ""
        today = datetime.now().date()
        day = moment.date()
        if day == today:
            return f"今天 {moment:%H:%M}"
        if (today - day).days == 1:
            return f"昨天 {moment:%H:%M}"
        if moment.year == today.year:
            return f"{moment.month}月{day.day}日"
        return f"{moment.year}年{moment.month}月{day.day}日"

    @property
    def subtitle(self) -> str:
        when = self.when_text
        return f"{self.steps} 步 · {when}" if when else f"{self.steps} 步"


def recent_sessions(limit: int = 3, root: Path | None = None) -> list[RecentSession]:
    """按时间倒序返回最近 limit 个可读会话；损坏的会话跳过。"""
    root = root or sessions_dir()
    if not root.is_dir():
        return []
    entries: list[RecentSession] = []
    for session_file in sorted(root.glob("*/session.json"), reverse=True):
        if len(entries) >= limit:
            break
        session_dir = session_file.parent
        try:
            session = Session.load(session_dir)
        except Exception:
            continue
        screenshot = None
        for step in session.steps:
            if step.screenshot and (session_dir / step.screenshot).is_file():
                screenshot = session_dir / step.screenshot
                break
        entries.append(
            RecentSession(
                dir=session_dir,
                title=session.title or session_dir.name,
                steps=len(session.steps),
                created_at=session.created_at,
                screenshot=screenshot,
            )
        )
    return entries
