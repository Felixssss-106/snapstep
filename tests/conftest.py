"""Headless-friendly Qt defaults for unit tests."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
