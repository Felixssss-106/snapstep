"""GitHub Release notes extraction."""

import runpy
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "release_notes.py"
extract_release_notes = runpy.run_path(str(SCRIPT))["extract_release_notes"]


def test_extracts_exact_version_section():
    changelog = """# Changelog

## [0.3.0] - 2026-12-13

### Added

- feature

## [0.2.2] - 2026-09-12

- old
"""
    notes = extract_release_notes(changelog, "v0.3.0")
    assert notes.startswith("## [0.3.0]")
    assert "- feature" in notes
    assert "old" not in notes
