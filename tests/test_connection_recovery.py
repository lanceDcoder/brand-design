from types import SimpleNamespace
from threading import Event
from unittest.mock import Mock, patch

import pytest

from config import Config
from deriv_client import DerivClient, ConnectionLost
from bot import TradingBot
from webapp import bot_service
from webapp.state import BotState


def client():
    c = DerivClient(Config(app_id='test', api_token='test'))
    c._running = True
    c.account_id = 'demo'
    c.request_otp_url = Mock(return_value='wss://api.derivws.com/trading/v1/options/ws/demo?otp=test')
    c._restore_subscriptions = Mock()
    return c


def test_recovery_continues_after_five_failures_without_replaying_orders():
    c = client()
    c._stop_event = Mock()
    c._stop_event.is_set.return_value = False
    c._stop_event.wait.return_value = False
    c._open_socket = Mock(side_effect=[ConnectionLost('offline')] * 6 + [None])
    c._handle_disconnect()
    assert c._open_socket.call_count == 7
    assert c.request_otp_url.call_count == 7
    assert c._running
    delays = [call.args[0] for call in c._stop_event.wait.call_args_list]
    assert all(60 <= delay <= 61 for delay in delays[5:])
    assert all(call.kwargs == {'start_reader': False} for call in c._open_socket.call_args_list)


def test_close_interrupts_backoff_without_reopening():
    c = client()
    c._stop_event = Mock()
    c._stop_event.is_set.return_value = False
    c._stop_event.wait.side_effect = lambda delay: (c.close() or True)
    c._handle_disconnect()
    c.request_otp_url.assert_not_called()
    assert not c.connected


def test_close_during_otp_does_not_reopen():
    c = client()
    c._stop_event.wait = Mock(return_value=False)
    def otp(account):
        c.close()
        return 'wss://api.derivws.com/trading/v1/options/ws/demo?otp=test'
    c.request_otp_url.side_effect = otp
    c._open_socket = Mock()
    c._handle_disconnect()
    c._open_socket.assert_not_called()


def test_close_during_socket_connect_closes_new_socket():
    c = client()
    sock = Mock()
    def create(*args, **kwargs):
        c.close()
        return sock
    with patch('deriv_client.websocket.create_connection', side_effect=create):
        with pytest.raises(ConnectionLost):
            c._open_socket('wss://test', start_reader=False)
    sock.close.assert_called_once()
    assert not c.connected


def test_empty_frame_recovers_and_same_reader_dispatches_new_socket():
    c = client()
    old, new = Mock(), Mock()
    old.recv.return_value = ''
    new.recv.return_value = '{"req_id": 1}'
    c._ws_conn = old
    c._connected = True
    waiting = Event()
    c._events[2] = waiting
    c._handle_disconnect = Mock(side_effect=lambda: setattr(c, '_ws_conn', new))
    c._dispatch = Mock(side_effect=lambda msg: c.close())
    c._read_loop()
    c._handle_disconnect.assert_called_once()
    c._dispatch.assert_called_once_with({'req_id': 1})
    assert waiting.is_set()


def test_reconcile_required_once_for_each_new_connection():
    bot = object.__new__(TradingBot)
    bot.client = SimpleNamespace(connected=False, connection_generation=1)
    bot._reconciled_generation = None
    bot.monitor = Mock()
    assert not bot._connection_ready()
    bot.monitor.reconcile.assert_not_called()
    bot.client.connected = True
    assert bot._connection_ready()
    assert bot._connection_ready()
    assert bot.monitor.reconcile.call_count == 1
    bot.client.connection_generation = 2
    assert bot._connection_ready()
    assert bot.monitor.reconcile.call_count == 2


def test_disconnect_during_reconciliation_does_not_allow_entries():
    bot = object.__new__(TradingBot)
    bot.client = SimpleNamespace(connected=True, connection_generation=1)
    bot._reconciled_generation = None
    bot.monitor = Mock()
    bot.monitor.reconcile.side_effect = lambda: setattr(bot.client, 'connected', False)
    assert not bot._connection_ready()
    assert bot._reconciled_generation is None


def test_ui_reports_disconnect_then_reconciled_recovery(monkeypatch):
    state = BotState()
    state.set_status('running')
    state.set_account({'balance': 100})
    monkeypatch.setattr(bot_service, 'STATE', state)
    bot = object.__new__(bot_service.WebBot)
    bot.cfg = Config(app_id='test', api_token='test')
    bot.client = SimpleNamespace(connected=False, connection_generation=1)
    bot._pause_event = Event()
    bot._reconciled_generation = None
    bot._publish_connection()
    assert state.status == 'reconnecting'
    assert state.account['balance_error']
    bot.client.connected = True
    bot._publish_connection()
    assert state.status == 'reconnecting'
    bot._reconciled_generation = 1
    bot._publish_connection()
    assert state.status == 'running'
    bot.client.connected = False
    bot._publish_connection()
    bot._pause_event.set()
    bot.client.connected = True
    bot._publish_connection()
    assert state.status == 'paused'
