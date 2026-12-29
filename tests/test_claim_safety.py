"""The LLM is replaced here, to prove that a wrong LLM reply cannot say "Likely covered"."""
import sys
import types
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

# Fake versions of the search and the LLM, so the tests need no models and no API key
fake_answer = types.ModuleType("answer")
fake_answer.ask_llm = None
fake_answer.describe = lambda number, source: f"[Source {number}]"
fake_answer.simple = lambda text: "".join(c for c in text.lower() if c.isalnum())
fake_search = types.ModuleType("search")
fake_search.search = None


@pytest.fixture
def claim_check(monkeypatch):
    monkeypatch.setitem(sys.modules, "answer", fake_answer)
    monkeypatch.setitem(sys.modules, "search", fake_search)
    monkeypatch.delitem(sys.modules, "claim_check", raising=False)
    import claim_check
    yield claim_check
    sys.modules.pop("claim_check", None)


def verdict(claim_check, monkeypatch, source, status, start=date(2020, 1, 1), accident=False, words="Hernia"):
    source = {"id": 1, "page": 9, "kind": "text", "text": "Hernia of all types", **source}
    reply = {"rules_checked": [], "status": status, "matched_words": words,
             "conditions": [], "reason": "Reason.", "sources": [1]}
    monkeypatch.setattr(claim_check, "find_sources", lambda *args: [source])
    monkeypatch.setattr(claim_check, "ask_llm", lambda *args, **kwargs: reply)
    report = claim_check.check_claim("arogya_sanjeevani", "hernia", start, date(2026, 12, 28),
                                     500000, 5000, 30, "no", accident)
    verdict.message = report["checks"][0]["message"]
    return report["verdict"]


WAIT_LIST = {"rule": 2, "wait_months": 24, "accident_exempt": True}


@pytest.mark.parametrize("source", [{}, {"rule": 18}, {"rule": 0}])
def test_llm_saying_covered_is_never_enough(claim_check, monkeypatch, source):
    assert verdict(claim_check, monkeypatch, source, "covered") == "Unclear"


@pytest.mark.parametrize("status", ["covered", "excluded", "waiting_period"])
def test_python_decides_the_waiting_list(claim_check, monkeypatch, status):
    assert verdict(claim_check, monkeypatch, WAIT_LIST, status, date(2025, 6, 1)) == "Likely not covered"
    assert verdict(claim_check, monkeypatch, WAIT_LIST, status, date(2024, 6, 1)) == "Likely covered"


def test_accident_skips_the_waiting_list(claim_check, monkeypatch):
    assert verdict(claim_check, monkeypatch, WAIT_LIST, "waiting_period", date(2026, 6, 1), True) == "Likely covered"


def test_words_that_are_not_in_the_policy_are_ignored(claim_check, monkeypatch):
    assert verdict(claim_check, monkeypatch, WAIT_LIST, "waiting_period", words="dengue") == "Unclear"


def test_exclusion(claim_check, monkeypatch):
    assert verdict(claim_check, monkeypatch, {"rule": 8}, "excluded") == "Likely not covered"


def test_llm_explanation_is_hidden_when_no_rule_was_applied(claim_check, monkeypatch):
    assert verdict(claim_check, monkeypatch, {}, "conditional") == "Unclear"
    assert "Reason." not in verdict.message