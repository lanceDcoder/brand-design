"""Deriv Options API client for demo trading and contract monitoring."""
import asyncio
import json
import logging
import math
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set
from urllib.parse import urlparse

import aiohttp
import websockets
from websockets.exceptions import ConnectionClosed

from app.core.config import settings
from app.trading.strategy import BOOM_SYMBOL

logger = logging.getLogger(__name__)
Handler = Callable[[Dict[str, Any]], Awaitable[None]]
PUBLIC_OPTIONS_WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"


class DerivAPIError(RuntimeError):
    """A classified Deriv API error without exposing upstream text to clients."""

    def __init__(self, status: int, code: Optional[str] = None):
        self.status = status
        self.code = code if code and code.replace("_", "").replace("-", "").isalnum() else None
        super().__init__(f"Deriv API request failed (HTTP {status})")


class DerivClient:
    """Maintains one authenticated demo Options WebSocket session."""

    def __init__(self, app_id: Optional[str] = None):
        self.app_id = app_id or settings.DERIV_APP_ID
        self.ws: Any = None
        self.is_connected = False
        self.is_authenticated = False
        self.is_reconciled = False
        self.account_id: Optional[str] = None
        self.currency: Optional[str] = None
        self.balance: Optional[float] = None

        self._api_token: Optional[str] = None
        self._req_id = 0
        self._pending: Dict[int, asyncio.Future] = {}
        self._sent_buy_requests: Set[str] = set()
        self._tick_handlers: Dict[str, Handler] = {}
        self._candle_handlers: Dict[str, Handler] = {}
        self._candle_subscription_symbols: Dict[str, str] = {}
        self._contract_subscription_ids: Dict[int, str] = {}
        self._balance_handler: Optional[Handler] = None
        self._contract_handler: Optional[Handler] = None
        self._last_tick_time: Dict[str, float] = {}
        self.last_quotes: Dict[str, float] = {}
        self._listen_task: Optional[asyncio.Task] = None
        self._reconnect_task: Optional[asyncio.Task] = None
        self._reconnect_handler: Optional[Callable[[], Awaitable[None]]] = None
        self._should_reconnect = True

    def set_reconnect_handler(self, handler: Callable[[], Awaitable[None]]) -> None:
        self._reconnect_handler = handler

    async def connect(self, api_token: str, account_id: str) -> bool:
        """Request a one-time URL and connect only to Deriv's demo endpoint."""
        self._api_token = api_token
        self.account_id = account_id
        self._should_reconnect = True
        await self._connect_with_fresh_otp()
        return self.is_connected

    async def _connect_with_fresh_otp(self) -> None:
        # Subscription IDs are scoped to a single WebSocket connection.
        self._contract_subscription_ids.clear()
        self._candle_subscription_symbols.clear()
        timeout = aiohttp.ClientTimeout(total=15)
        headers = {"Authorization": f"Bearer {self._api_token}"}
        if self.app_id:
            headers["Deriv-App-ID"] = self.app_id
        endpoint = f"{settings.DERIV_REST_URL}/trading/v1/options/accounts/{self.account_id}/otp"
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(endpoint, headers=headers) as response:
                    raw_body = await response.read()
                    body = raw_body.decode("utf-8-sig", errors="replace")
                    payload = None
                    if body.strip():
                        try:
                            payload = json.loads(body)
                        except json.JSONDecodeError:
                            pass
                    if response.status >= 400:
                        if not isinstance(payload, dict):
                            logger.warning(
                                "Deriv OTP returned an unstructured error response "
                                "status=%s content_type=%s body_length=%s",
                                response.status,
                                response.content_type,
                                len(raw_body),
                            )
                        code = self._deriv_error(payload) if isinstance(payload, dict) else None
                        raise DerivAPIError(response.status, code)
                    if not isinstance(payload, dict):
                        logger.error(
                            "Deriv OTP returned a malformed success response "
                            "status=%s content_type=%s body_length=%s",
                            response.status,
                            response.content_type,
                            len(raw_body),
                        )
                        raise RuntimeError("Deriv returned a malformed OTP response")
            ws_url = payload.get("data", {}).get("url")
            self._validate_demo_ws_url(ws_url)
            self.ws = await websockets.connect(
                ws_url, ping_interval=30, ping_timeout=10, close_timeout=5
            )
        except Exception:
            self.is_connected = False
            self.is_authenticated = False
            raise

        self.is_connected = True
        self.is_authenticated = True
        self.is_reconciled = False
        self._listen_task = asyncio.create_task(self._listen_loop())
        logger.info("Connected to Deriv demo Options API for account %s", self.account_id)

    @staticmethod
    def _deriv_error(payload: Dict[str, Any]) -> Optional[str]:
        errors = payload.get("errors") or []
        code = errors[0].get("code") if errors and isinstance(errors[0], dict) else None
        return code if isinstance(code, str) else None

    @staticmethod
    def _validate_demo_ws_url(ws_url: Optional[str]) -> None:
        parsed = urlparse(ws_url or "")
        if (parsed.scheme != "wss" or parsed.hostname != "api.derivws.com"
                or not parsed.path.endswith("/ws/demo") or not parsed.query):
            raise RuntimeError("Deriv did not return a valid demo-account WebSocket URL")

    async def subscribe_ticks(self, symbol: str, handler: Handler) -> Dict[str, Any]:
        self._tick_handlers[symbol] = handler
        response = await self._send_request({"ticks": symbol, "subscribe": 1})
        self._raise_api_error(response, "Tick subscription failed")
        tick = response.get("tick")
        if tick:
            self._last_tick_time[symbol] = time.time()
            if tick.get("quote") is not None:
                self.last_quotes[symbol] = float(tick["quote"])
        return tick or {}

    async def validate_boom1000_market(self) -> Dict[str, Any]:
        """Require the only configured market and its two multiplier directions."""
        active = await self._send_request({"active_symbols": "brief"})
        self._raise_api_error(active, "Could not verify the BOOM1000 market")
        symbols = active.get("active_symbols") or []
        item = next((row for row in symbols if
                     (row.get("underlying_symbol") or row.get("symbol")) == BOOM_SYMBOL), None)
        if not item:
            raise RuntimeError("Deriv does not currently list BOOM1000 as an active market")
        suspended = item.get("is_trading_suspended", 0)
        if suspended is True or str(suspended).strip().lower() in {"1", "true", "yes"}:
            raise RuntimeError("Deriv has suspended BOOM1000 trading")

        contracts = await self._send_request({"contracts_for": BOOM_SYMBOL})
        self._raise_api_error(contracts, "Could not verify BOOM1000 multiplier contracts")
        available = (contracts.get("contracts_for") or {}).get("available") or []
        contract_types = {
            row.get("contract_type") for row in available
            if isinstance(row.get("contract_type"), str)
        }
        if not {"MULTUP", "MULTDOWN"}.issubset(contract_types):
            raise RuntimeError("Deriv does not offer both BOOM1000 multiplier directions")
        return {"symbol": BOOM_SYMBOL, "contract_types": sorted(contract_types)}

    async def get_candles(
        self, symbol: str, granularity: int = 60, count: int = 120
    ) -> List[Dict[str, Any]]:
        """Fetch candle history for strategy warm-up without evaluating signals."""
        response = await self._send_request({
            "ticks_history": symbol,
            "end": "latest",
            "count": count,
            "style": "candles",
            "granularity": granularity,
        })
        self._raise_api_error(response, "Candle history request failed")
        return [candle for candle in (response.get("candles") or [])
                if isinstance(candle, dict)]

    async def subscribe_candles(
        self, symbol: str, handler: Handler, granularity: int = 60, count: int = 120
    ) -> List[Dict[str, Any]]:
        """Subscribe to candle updates and return Deriv's initial candle snapshot."""
        self._candle_handlers[symbol] = handler
        response = await self._send_request({
            "ticks_history": symbol,
            "end": "latest",
            "count": count,
            "style": "candles",
            "granularity": granularity,
            "subscribe": 1,
        })
        self._raise_api_error(response, "Candle subscription failed")
        candles = [candle for candle in (response.get("candles") or [])
                   if isinstance(candle, dict)]
        subscription_id = (response.get("subscription") or {}).get("id")
        if subscription_id:
            self._candle_subscription_symbols[str(subscription_id)] = symbol
        if candles:
            latest = max(candles, key=lambda candle: int(candle.get("epoch", 0)))
            self._last_tick_time[symbol] = time.time()
            if latest.get("close") is not None:
                self.last_quotes[symbol] = float(latest["close"])
        return candles

    async def subscribe_balance(self, handler: Handler) -> None:
        self._balance_handler = handler
        response = await self._send_request({"balance": 1, "subscribe": 1})
        self._raise_api_error(response, "Balance subscription failed")
        balance = response.get("balance", {})
        self.balance = self._as_float(balance.get("balance"))
        self.currency = balance.get("currency")

    async def subscribe_contract(self, contract_id: int, handler: Handler) -> Dict[str, Any]:
        self._contract_handler = handler
        contract_id = int(contract_id)
        if contract_id in self._contract_subscription_ids:
            # Recovery may revisit a contract already subscribed during startup.
            # Keep the existing stream and only refresh its current state.
            return await self.get_contract_details(contract_id)
        response = await self._send_request({
            "proposal_open_contract": 1,
            "contract_id": contract_id,
            "subscribe": 1,
        })
        self._raise_api_error(response, "Contract subscription failed")
        subscription = response.get("subscription") or {}
        subscription_id = subscription.get("id")
        if subscription_id:
            self._contract_subscription_ids[contract_id] = str(subscription_id)
        return response.get("proposal_open_contract", {})

    async def forget_contract(self, contract_id: int) -> bool:
        """Release a settled contract stream without touching other subscriptions."""
        subscription_id = self._contract_subscription_ids.get(int(contract_id))
        if not subscription_id or not self.is_connected:
            return False
        response = await self._send_request({"forget": subscription_id})
        self._raise_api_error(response, "Could not release settled contract subscription")
        if response.get("forget") == 1:
            self._contract_subscription_ids.pop(int(contract_id), None)
            return True
        logger.warning("Deriv did not release contract subscription %s", contract_id)
        return False

    async def get_contract_details(self, contract_id: int) -> Dict[str, Any]:
        """Fetch one contract without subscribing or changing broker state."""
        response = await self._send_request({
            "proposal_open_contract": 1,
            "contract_id": contract_id,
        })
        self._raise_api_error(response, "Could not verify Deriv contract")
        return response.get("proposal_open_contract", {})

    async def get_proposal(
        self,
        contract_type: str,
        symbol: str,
        stake: float,
        multiplier: float,
        stop_loss: float,
        take_profit: float,
    ) -> Dict[str, Any]:
        if symbol != BOOM_SYMBOL or contract_type not in {"MULTUP", "MULTDOWN"}:
            raise ValueError("Only BOOM1000 MULTUP or MULTDOWN contracts are supported")
        values = (stake, multiplier, stop_loss, take_profit)
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError("BOOM1000 order values must be finite numbers")
        if stake <= 0 or multiplier <= 0 or stop_loss <= 0 or take_profit <= 0:
            raise ValueError("BOOM1000 stake, multiplier, stop loss, and take profit must be positive")
        if float(multiplier) not in {100.0, 200.0, 300.0, 400.0, 500.0}:
            raise ValueError("BOOM1000 multiplier must be one of 100, 200, 300, 400, or 500")
        if stake > settings.MAX_STAKE_PER_CONTRACT:
            raise ValueError("BOOM1000 stake exceeds the configured per-contract risk limit")
        if stop_loss > stake:
            raise ValueError("BOOM1000 stop loss cannot exceed the contract stake")
        response = await self._send_request({
            "proposal": 1,
            "contract_type": contract_type,
            "underlying_symbol": symbol,
            "amount": stake,
            "basis": "stake",
            "currency": self.currency,
            "multiplier": multiplier,
            "limit_order": {"stop_loss": stop_loss, "take_profit": take_profit},
        })
        self._raise_api_error(response, "Deriv proposal was rejected")
        proposal = response.get("proposal")
        if not proposal or not proposal.get("id") or proposal.get("ask_price") is None:
            raise RuntimeError("Deriv returned an incomplete contract proposal")
        return proposal

    async def buy_contract(
        self,
        contract_type: str,
        symbol: str,
        stake: float,
        correlation_id: str,
        multiplier: float,
        stop_loss: float,
        take_profit: float,
    ) -> Dict[str, Any]:
        if correlation_id in self._sent_buy_requests:
            return {"status": "duplicate", "correlation_id": correlation_id}
        self._sent_buy_requests.add(correlation_id)

        try:
            proposal = await self.get_proposal(
                contract_type, symbol, stake, multiplier, stop_loss, take_profit
            )
        except Exception as exc:
            # No buy request was sent, so a proposal failure cannot have opened a contract.
            self._sent_buy_requests.discard(correlation_id)
            return {"status": "rejected", "correlation_id": correlation_id,
                    "error": str(exc)}

        try:
            response = await self._send_request({
                "buy": proposal["id"],
                "price": self._as_float(proposal["ask_price"]),
            }, timeout=settings.ORDER_CONFIRMATION_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            return {"status": "unknown", "correlation_id": correlation_id,
                    "error": "Purchase confirmation timed out; reconcile before retrying"}
        except Exception as exc:
            # Once buy submission begins, transport errors cannot prove it was not executed.
            return {"status": "unknown", "correlation_id": correlation_id,
                    "error": f"Purchase outcome is uncertain ({exc}); reconcile before retrying"}

        if response.get("error"):
            self._sent_buy_requests.discard(correlation_id)
            return {
                "status": "rejected",
                "correlation_id": correlation_id,
                "error": response["error"].get("message", "Deriv rejected the purchase"),
            }
        bought = response.get("buy", {})
        if not bought.get("contract_id"):
            return {"status": "unknown", "correlation_id": correlation_id,
                    "error": "Deriv returned no contract ID"}
        return {
            "status": "confirmed",
            "correlation_id": correlation_id,
            "contract_id": int(bought["contract_id"]),
            "buy_price": self._as_float(bought.get("buy_price")),
            "payout": self._as_float(bought.get("payout")),
        }

    async def get_open_contracts(self) -> list[Dict[str, Any]]:
        response = await self._send_request({"portfolio": 1})
        self._raise_api_error(response, "Could not read Deriv portfolio")
        return response.get("portfolio", {}).get("contracts", [])

    async def sell_contract(self, contract_id: int) -> Dict[str, Any]:
        response = await self._send_request({"sell": contract_id, "price": 0})
        if response.get("error"):
            return {"status": "failed", "contract_id": contract_id,
                    "error": response["error"].get("message", "Sell failed")}
        return {"status": "sold", "contract_id": contract_id,
                "sell_price": self._as_float(response.get("sell", {}).get("sold_for"))}

    async def reconcile(self) -> Dict[str, Any]:
        if not self.is_authenticated:
            raise RuntimeError("Cannot reconcile before demo connection is authenticated")
        self.is_reconciled = False
        balance_response = await self._send_request({"balance": 1})
        self._raise_api_error(balance_response, "Could not read Deriv balance")
        balance = balance_response.get("balance", {})
        contracts = await self.get_open_contracts()
        self.balance = self._as_float(balance.get("balance"))
        self.currency = balance.get("currency") or self.currency
        self.is_reconciled = True
        return {"status": "reconciled", "balance": self.balance,
                "open_contracts": contracts, "open_contracts_count": len(contracts)}

    async def _send_request(self, request: Dict[str, Any], timeout: float = 10.0) -> Dict[str, Any]:
        if not self.is_connected or self.ws is None:
            raise ConnectionError("Deriv demo connection is unavailable")
        self._req_id += 1
        req_id = self._req_id
        request["req_id"] = req_id
        future = asyncio.get_running_loop().create_future()
        self._pending[req_id] = future
        try:
            await self.ws.send(json.dumps(request))
            return await asyncio.wait_for(future, timeout=timeout)
        finally:
            self._pending.pop(req_id, None)

    async def _listen_loop(self) -> None:
        try:
            async for raw in self.ws:
                await self._handle_message(json.loads(raw))
        except asyncio.CancelledError:
            return
        except (ConnectionClosed, OSError):
            pass
        except Exception:
            logger.exception("Deriv WebSocket listener failed")
        finally:
            was_connected = self.is_connected
            self.is_connected = False
            self.is_authenticated = False
            self.is_reconciled = False
            for future in self._pending.values():
                if not future.done():
                    future.set_exception(ConnectionError("Deriv connection closed"))
            if was_connected and self._should_reconnect and not self._reconnect_task:
                self._reconnect_task = asyncio.create_task(self._reconnect_loop())

    async def _handle_message(self, data: Dict[str, Any]) -> None:
        req_id = data.get("req_id")
        future = self._pending.get(req_id)
        if future and not future.done():
            future.set_result(data)
        msg_type = data.get("msg_type")
        if msg_type == "tick":
            tick = data.get("tick", {})
            symbol = tick.get("underlying") or tick.get("symbol")
            if symbol:
                self._last_tick_time[symbol] = time.time()
                if tick.get("quote") is not None:
                    self.last_quotes[symbol] = float(tick["quote"])
                handler = self._tick_handlers.get(symbol)
                if handler:
                    asyncio.create_task(self._run_handler(handler, tick))
        elif msg_type in {"candles", "history", "ohlc"}:
            candles = data.get("candles") or data.get("ohlc") or []
            if isinstance(candles, dict):
                candles = [candles]
            if not candles:
                return
            echo_request = data.get("echo_req") or {}
            subscription_id = str((data.get("subscription") or {}).get("id") or "")
            symbol = (
                echo_request.get("ticks_history")
                or self._candle_subscription_symbols.get(subscription_id)
            )
            if symbol:
                self._last_tick_time[symbol] = time.time()
                handler = self._candle_handlers.get(str(symbol))
                for candle in candles:
                    if not isinstance(candle, dict):
                        continue
                    if candle.get("close") is not None:
                        try:
                            self.last_quotes[str(symbol)] = float(candle["close"])
                        except (TypeError, ValueError):
                            pass
                    if handler:
                        asyncio.create_task(self._run_handler(handler, candle))
        elif msg_type == "balance":
            balance = data.get("balance", {})
            self.balance = self._as_float(balance.get("balance"))
            if self._balance_handler:
                asyncio.create_task(self._run_handler(self._balance_handler, balance))
        elif msg_type == "proposal_open_contract" and self._contract_handler:
            contract = data.get("proposal_open_contract", {})
            if contract:
                asyncio.create_task(self._run_handler(self._contract_handler, contract))

    @staticmethod
    async def _run_handler(handler: Handler, payload: Dict[str, Any]) -> None:
        try:
            await handler(payload)
        except Exception:
            logger.exception("Deriv update handler failed")

    async def _reconnect_loop(self) -> None:
        delay = 1
        try:
            while self._should_reconnect and not self.is_connected:
                await asyncio.sleep(delay)
                try:
                    await self._connect_with_fresh_otp()
                    if self._reconnect_handler:
                        await self._reconnect_handler()
                    logger.info("Deriv connection restored and reconciled")
                    return
                except Exception:
                    logger.exception("Deriv reconnect or reconciliation failed")
                    if self.ws:
                        await self.ws.close()
                    self.ws = None
                    self.is_connected = False
                    self.is_authenticated = False
                    self.is_reconciled = False
                    delay = min(delay * 2, 60)
        finally:
            self._reconnect_task = None

    async def disconnect(self) -> None:
        self._should_reconnect = False
        if self._reconnect_task:
            self._reconnect_task.cancel()
            self._reconnect_task = None
        if self._listen_task and not self._listen_task.done():
            self._listen_task.cancel()
        if self.ws:
            await self.ws.close()
        self.ws = None
        self.is_connected = False
        self.is_authenticated = False
        self.is_reconciled = False
        self._api_token = None
        self._contract_subscription_ids.clear()

    def is_data_fresh(self, symbol: str) -> bool:
        last = self._last_tick_time.get(symbol)
        return last is not None and time.time() - last < settings.STALE_DATA_THRESHOLD_SECONDS

    @staticmethod
    def _raise_api_error(response: Dict[str, Any], context: str) -> None:
        if response.get("error"):
            error = response["error"]
            code = error.get("code") if isinstance(error, dict) else None
            raise DerivAPIError(400, code if isinstance(code, str) else None)

    @staticmethod
    def _as_float(value: Any) -> Optional[float]:
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None
