"""Offline contract checks for the optional model advisor; no API or trades."""
import json
from dataclasses import replace
from unittest.mock import Mock

import pytest
import requests

from config import Config
from openai_advisor import OpenAIAdvisor
from strategy import Signal


@pytest.fixture
def review(monkeypatch):
    cfg = Config(app_id="test", api_token="test", openai_api_key="test-key",
                 openai_advisor_enabled=True)
    advisor = OpenAIAdvisor(cfg)
    signals = [Signal("R_10", None, "CALL", 80),
               Signal("R_25", None, "PUT", 75)]
    post = Mock()
    monkeypatch.setattr("openai_advisor.requests.post", post)
    return advisor, signals, post


def reply(post, decision="rank", symbols=None, status="completed"):
    result = {"decision": decision,
              "ranked_symbols": symbols if symbols is not None else ["R_25", "R_10"],
              "summary": "Supplied evidence reviewed."}
    post.return_value.json.return_value = {
        "status": status,
        "output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(result)}]}],
    }


def test_sol_request_and_ranking_preserve_original_signals(review):
    advisor, signals, post = review
    reply(post)
    ranked, status = advisor.rank(signals, {})
    assert ranked[0] is signals[1]
    assert ranked[1] is signals[0]
    assert status["state"] == "active"
    request = post.call_args.kwargs
    assert request["json"]["model"] == "gpt-6.2-sol"
    assert request["json"]["reasoning"] == {"effort": "low"}
    assert request["json"]["max_output_tokens"] == 2048
    assert request["json"]["store"] is False
    assert request["json"]["text"]["format"]["strict"] is True
    assert request["timeout"] == 6.0


def test_skip_returns_no_candidates(review):
    advisor, signals, post = review
    reply(post, decision="skip", symbols=[])
    ranked, status = advisor.rank(signals, {})
    assert ranked == []
    assert status["state"] == "skipped"


@pytest.mark.parametrize("decision,symbols,status", [
    ("rank", ["INVENTED"], "completed"),
    ("rank", [], "completed"),
    ("skip", ["R_10"], "completed"),
    ("buy", ["R_10"], "completed"),
    ("rank", ["R_25"], "incomplete"),
])
def test_invalid_or_incomplete_output_preserves_local_ranking(
        review, decision, symbols, status):
    advisor, signals, post = review
    reply(post, decision, symbols, status)
    ranked, state = advisor.rank(signals, {})
    assert ranked is signals
    assert state["state"] == "fallback"


def test_timeout_preserves_local_ranking(review):
    advisor, signals, post = review
    post.side_effect = requests.Timeout("test timeout")
    ranked, status = advisor.rank(signals, {})
    assert ranked is signals
    assert status["state"] == "fallback"


def test_disabled_advisor_never_calls_api(review):
    advisor, signals, post = review
    advisor.cfg = replace(advisor.cfg, openai_advisor_enabled=False)
    ranked, status = advisor.rank(signals, {})
    assert ranked is signals
    assert status["state"] == "disabled"
    post.assert_not_called()


def test_review_interval_limits_calls(review):
    advisor, signals, post = review
    reply(post)
    advisor.rank(signals, {})
    ranked, status = advisor.rank(signals, {})
    assert ranked is signals
    assert status["state"] == "throttled"
    assert post.call_count == 1
