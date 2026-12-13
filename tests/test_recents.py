"""最近会话列表与「今天/昨天」时间文本。"""

from datetime import datetime, timedelta

from snapstep.models import Session, Step
from snapstep.recents import recent_sessions


def _make_session(root, name, title, steps=2, created_at=None):
    session_dir = root / name
    session_dir.mkdir(parents=True)
    session = Session(
        title=title,
        created_at=created_at or datetime.now().isoformat(timespec="seconds"),
    )
    session.steps = [Step(index=i, action="left_click") for i in range(1, steps + 1)]
    session.save(session_dir)
    return session_dir


def test_recent_sessions_orders_by_directory_name_and_limits(tmp_path):
    _make_session(tmp_path, "20261210-090000", "旧教程")
    _make_session(tmp_path, "20261212-100000", "中间教程")
    _make_session(tmp_path, "20261213-102400", "最新教程", steps=3)

    entries = recent_sessions(2, root=tmp_path)

    assert [e.title for e in entries] == ["最新教程", "中间教程"]
    assert entries[0].steps == 3
    assert entries[0].subtitle.endswith("3 步") or entries[0].subtitle.startswith("3 步")


def test_recent_sessions_skips_corrupt_directories(tmp_path):
    _make_session(tmp_path, "20261213-102400", "好会话")
    broken = tmp_path / "20261213-110000"
    broken.mkdir()
    (broken / "session.json").write_text("{not json", encoding="utf-8")

    entries = recent_sessions(5, root=tmp_path)

    assert [e.title for e in entries] == ["好会话"]


def test_recent_sessions_empty_root(tmp_path):
    assert recent_sessions(3, root=tmp_path / "missing") == []


def test_when_text_today_yesterday_and_older():
    from pathlib import Path

    from snapstep.recents import RecentSession

    today = datetime.now().replace(hour=10, minute=24, second=0, microsecond=0)
    yesterday = today - timedelta(days=1)
    older = today - timedelta(days=5)

    assert RecentSession(Path("."), "t", 1, today.isoformat(), None).when_text == "今天 10:24"
    assert (
        RecentSession(Path("."), "t", 1, yesterday.isoformat(), None).when_text
        == "昨天 10:24"
    )
    older_entry = RecentSession(Path("."), "t", 1, older.isoformat(), None)
    assert older_entry.when_text == f"{older.month}月{older.day}日"


def test_when_text_handles_bad_timestamp():
    from pathlib import Path

    from snapstep.recents import RecentSession

    assert RecentSession(Path("."), "t", 1, "not-a-date", None).when_text == ""
