from dataclasses import replace
from unittest.mock import Mock
import pytest
from config import Config
from ollama_advisor import OllamaAdvisor
from strategy import Signal

@pytest.fixture
def review(monkeypatch):
    advisor = OllamaAdvisor(Config(app_id='test', api_token='test'))
    chat = Mock(return_value={'decision': 'rank', 'ranked_symbols': ['B', 'A'], 'summary': 'Evidence reviewed'})
    monkeypatch.setattr(advisor, 'chat', chat)
    return advisor, [Signal('A', None, 'CALL', 80), Signal('B', None, 'PUT', 70)], chat

def test_rank(review):
    advisor, signals, chat = review
    ranked, status = advisor.rank(signals, {})
    assert ranked[0] is signals[1] and ranked[1] is signals[0]
    assert status['provider'] == 'ollama'
    assert status['model'] == 'qwen3:1.7b'

@pytest.mark.parametrize('result', [
    {'decision': 'rank', 'ranked_symbols': ['invented'], 'summary': 'bad'},
    {'decision': 'skip', 'ranked_symbols': ['A'], 'summary': 'bad'},
    {'decision': 'rank', 'ranked_symbols': [], 'summary': 'bad'},
    {'decision': 'buy', 'ranked_symbols': ['A'], 'summary': 'bad'}])
def test_bad_decisions(review, result):
    advisor, signals, chat = review
    chat.return_value = result
    ranked, status = advisor.rank(signals, {})
    assert ranked is signals and status['state'] == 'fallback'

def test_skip(review):
    advisor, signals, chat = review
    chat.return_value = {'decision': 'skip', 'ranked_symbols': [], 'summary': 'Weak evidence'}
    assert advisor.rank(signals, {})[0] == []

def test_failure_and_throttle(review):
    advisor, signals, chat = review
    chat.side_effect = TimeoutError()
    assert advisor.rank(signals, {})[1]['state'] == 'fallback'
    assert advisor.rank(signals, {})[1]['state'] == 'throttled'
    assert chat.call_count == 1

def test_disabled(review):
    advisor, signals, chat = review
    advisor.cfg = replace(advisor.cfg, ollama_advisor_enabled=False)
    assert advisor.rank(signals, {})[0] is signals
    chat.assert_not_called()

def test_remote_address_rejected():
    advisor = OllamaAdvisor(Config(app_id='test', api_token='test', ollama_base_url='https://example.com'))
    with pytest.raises(ValueError, match='loopback'):
        advisor.chat([], {})
