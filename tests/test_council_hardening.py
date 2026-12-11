"""Council hardening: model-fingerprint obfuscation and per-judge exception isolation."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from content_machine.council.loop import run_council  # noqa: E402
from content_machine.council.obfuscate import obfuscate  # noqa: E402
from content_machine.storage.db import connect  # noqa: E402

from test_council import SLOTS, FakeRouter, high, insert_spike, make_cfg  # noqa: E402


@pytest.mark.parametrize(
    "token", ["qwen3.8-max", "Qwen3", "gemini-2.5-flash", "claude-sonnet-4", "Claude-Opus-4", "deepseek-v3"]
)
def test_obfuscate_versioned_model_names(token: str) -> None:
    out = obfuscate(f"We drafted this with {token} yesterday.")
    assert token.lower() not in out.lower()
    assert "the model" in out


def test_obfuscate_keeps_plain_english_words() -> None:
    text = "Her opus was a haiku, a sonnet about work."
    assert obfuscate(text) == text


def test_unexpected_judge_exception_does_not_abort_council() -> None:
    conn = connect(":memory:")
    insert_spike(conn, "sx")
    outcomes = high(1)
    first = next(iter(SLOTS.values()))
    outcomes[first] = [RuntimeError("judge bug")]
    router = FakeRouter(outcomes)
    d = run_council(spike_id="sx", draft="draft", cfg=make_cfg(), router=router,
                    conn=conn, project_dir=tempfile.mkdtemp(prefix="cm_c_"))
    assert d.threshold_met
    conn.close()
