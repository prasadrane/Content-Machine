"""Sanitizer hardening: newline preservation, code spans, technical nouns."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from content_machine.humanize.sanitizer import sanitize_text  # noqa: E402


def test_newline_before_em_dash_survives() -> None:
    out, _ = sanitize_text("line1\n— item")
    assert out == "line1\n— item"


def test_shell_separator_untouched() -> None:
    cmd = "Run npm run test -- --watch to start."
    assert sanitize_text(cmd)[0] == cmd


def test_dashes_inside_code_untouched() -> None:
    text = "Use `npm test -- foo` or:\n```\nmake -- all\n```\nthen done"
    assert sanitize_text(text)[0] == text


def test_prose_em_dash_still_replaced() -> None:
    assert sanitize_text("It broke — badly.")[0] == "It broke, badly."


def test_technical_nouns_not_rewritten() -> None:
    text = "The test harness joins the Kerberos realm near a beacon."
    out, purged = sanitize_text(text)
    assert out == text and purged == []
