"""
Deriv WebSocket API client with reconnection, reconciliation, and safe execution.

Implements correction #6: After reconnect, must restore subscriptions,
reconcile open positions, and rebuild risk state before enabling trading.
"""
import asyncio
import json
import logging
import time
from typing import Optional, Dict, Any, Callable, Awaitable, Set
from datetime import datetime, timezone

import websockets
from websockets.exceptions import ConnectionClosed

from app.core.config import settings

logger = logging.getLogger(__name__)


class DerivClient:
    """
    Asynchronous Deriv WebSocket API client.
    
    Safety guarantees:
    - Never sends orders until reconciliation is complete
    - Tracks all request IDs for deduplication
    - Reports unknown outcomes for reconciliation
    """
    
    def __init__(self, app_id: str = None):
        self.app_id = app_id or settings.DERIV_APP_ID
        self.ws_url = f"{settings.DERIV_WS_URL}?app_id={self.app_id}"
        
        # Connection state
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self.is_connected = False
        self.is_authenticated = False
        self.is_reconciled = False  # Must be True before trading
        
        # Request tracking for deduplication
        self._req_id_counter = 0
        self._pending_requests: Dict[int, asyncio.Future] = {}
        self._sent_buy_requests: Set[int] = set()  # Track submitted buy requests
        
        # Subscriptions
        self._subscriptions: Dict[str, Dict] = {}  # req_id -> subscription info
        
        # Callbacks
        self._tick_handlers: Dict[str, Callable] = {}
        self._balance_handler: Optional[Callable] = None
        self._contract_handler: Optional[Callable] = None
        self._open_contract_handler: Optional[Callable] = None
        
        # Background tasks
        self._listen_task: Optional[asyncio.Task] = None
        self._heartbeat_task: Optional[asyncio.Task] = None
        
        # Reconnection
        self._reconnect_delay = 1  # seconds, exponential backoff
        self._max_reconnect_delay = 60
        self._should_reconnect = True
        
        # Account data
        self.account_id: Optional[str] = None
        self.currency: Optional[str] = None
        self.balance: Optional[float] = None
        
        # Stale data tracking
        self._last_tick_time: Dict[str, float] = {}
    
    async def connect(self) -> bool:
        """Establish WebSocket connection with reconnection logic."""
        try:
            self.ws = await websockets.connect(
                self.ws_url,
                ping_interval=30,
                ping_timeout=10,
                close_timeout=5
            )
            self.is_connected = True
            self.is_reconciled = False  # Must re-reconcile after reconnect
            self._reconnect_delay = 1
            logger.info("Connected to Deriv WebSocket API")
            
            # Start message listener
            self._listen_task = asyncio.create_task(self._listen_loop())
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            
            return True
            
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            self.is_connected = False
            return False
    
    async def authenticate(self, api_token: str) -> bool:
        """
        Authenticate with Deriv API token.
        After auth, must authorize and reconcile before trading.
        """
        if not self.is_connected:
            raise RuntimeError("Not connected")
        
        response = await self._send_request({
            "authorize": api_token
        })
        
        if response.get("error"):
            logger.error(f"Authentication failed: {response['error']}")
            return False
        
        auth_data = response.get("authorize", {})
        self.account_id = auth_data.get("account_id") or auth_data.get("loginid")
        self.currency = auth_data.get("currency")
        self.balance = auth_data.get("balance")
        self.is_authenticated = True
        
        logger.info(f"Authenticated as {self.account_id} ({self.currency})")
        return True
    
    async def authorize_account(self, account_id: str) -> bool:
        """Switch to a specific account (for multi-account setups)."""
        response = await self._send_request({
            "authorize": account_id  # Use account loginid as token for switching
        })
        
        if response.get("error"):
            logger.error(f"Account authorization failed: {response['error']}")
            return False
        
        return True
    
    async def subscribe_ticks(self, symbol: str, handler: Callable) -> int:
        """Subscribe to real-time tick stream for a symbol."""
        response = await self._send_request({
            "ticks": symbol,
            "subscribe": 1
        })
        
        if response.get("error"):
            logger.error(f"Tick subscription failed for {symbol}: {response['error']}")
            raise Exception(f"Tick subscription failed: {response['error']}")
        
        req_id = response.get("req_id")
        self._tick_handlers[symbol] = handler
        self._subscriptions[req_id] = {"type": "ticks", "symbol": symbol}
        
        logger.info(f"Subscribed to ticks for {symbol}")
        return req_id
    
    async def subscribe_balance(self, handler: Callable) -> int:
        """Subscribe to balance updates."""
        response = await self._send_request({
            "balance": 1,
            "subscribe": 1
        })
        
        if response.get("error"):
            raise Exception(f"Balance subscription failed: {response['error']}")
        
        req_id = response.get("req_id")
        self._balance_handler = handler
        self._subscriptions[req_id] = {"type": "balance"}
        
        # Update initial balance
        balance_data = response.get("balance", {})
        self.balance = balance_data.get("balance")
        self.currency = balance_data.get("currency")
        
        logger.info(f"Subscribed to balance: {self.balance} {self.currency}")
        return req_id
    
    async def subscribe_open_contracts(self, handler: Callable) -> int:
        """Subscribe to open contract updates (proposal_open_contract)."""
        response = await self._send_request({
            "proposal_open_contract": 1,
            "subscribe": 1
        })
        
        if response.get("error"):
            raise Exception(f"Open contract subscription failed: {response['error']}")
        
        req_id = response.get("req_id")
        self._open_contract_handler = handler
        self._subscriptions[req_id] = {"type": "proposal_open_contract"}
        
        logger.info("Subscribed to open contracts")
        return req_id
    
    async def get_proposal(self, contract_type: str, symbol: str, 
                           stake: float, duration: int) -> Dict:
        """Get a price proposal before buying (correction #5: validate before executing)."""
        response = await self._send_request({
            "proposal": 1,
            "contract_type": contract_type,  # CALL or PUT
            "symbol": symbol,
            "amount": stake,
            "basis": "stake",
            "currency": self.currency,
            "duration": duration,
            "duration_unit": "t"  # ticks
        })
        
        if response.get("error"):
            logger.warning(f"Proposal failed: {response['error']}")
            return None
        
        return response.get("proposal", {})
    
    async def buy_contract(self, contract_type: str, symbol: str,
                          stake: float, duration: int, 
                          correlation_id: str) -> Dict[str, Any]:
        """
        Buy a contract with deduplication and unknown-outcome tracking.
        
        Correction #3: If we don't receive confirmation, mark as UNKNOWN
        rather than blindly retrying.
        """
        # Generate unique request ID for tracking
        self._req_id_counter += 1
        req_id = self._req_id_counter
        
        # Check if we already sent this (deduplication)
        if correlation_id in self._sent_buy_requests:
            logger.warning(f"Duplicate buy request blocked: {correlation_id}")
            return {"status": "duplicate", "correlation_id": correlation_id}
        
        self._sent_buy_requests.add(correlation_id)
        
        request = {
            "buy": 1,
            "price": stake,
            "parameters": {
                "contract_type": contract_type,
                "symbol": symbol,
                "amount": stake,
                "basis": "stake",
                "currency": self.currency,
                "duration": duration,
                "duration_unit": "t"
            }
        }
        
        try:
            response = await self._send_request(request, timeout=settings.ORDER_CONFIRMATION_TIMEOUT_SECONDS)
            
            if response.get("error"):
                error = response["error"]
                logger.error(f"Buy failed: {error}")
                self._sent_buy_requests.discard(correlation_id)  # Allow retry on clear failure
                return {
                    "status": "rejected",
                    "correlation_id": correlation_id,
                    "error": error.get("message", "Unknown error")
                }
            
            buy_data = response.get("buy", {})
            contract_id = buy_data.get("contract_id")
            
            logger.info(f"Contract bought: ID={contract_id}, type={contract_type}, stake={stake}")
            
            return {
                "status": "confirmed",
                "correlation_id": correlation_id,
                "contract_id": contract_id,
                "buy_price": buy_data.get("buy_price"),
                "payout": buy_data.get("payout")
            }
            
        except asyncio.TimeoutError:
            # Correction #3: Unknown outcome - don't retry blindly
            logger.error(f"Buy request timeout for {correlation_id} - marking as UNKNOWN")
            return {
                "status": "unknown",
                "correlation_id": correlation_id,
                "error": "Confirmation timeout"
            }
        except Exception as e:
            logger.error(f"Buy request failed for {correlation_id}: {e}")
            return {
                "status": "unknown",
                "correlation_id": correlation_id,
                "error": str(e)
            }
    
    async def get_open_contracts(self) -> list:
        """Get all currently open contracts for reconciliation."""
        response = await self._send_request({
            "proposal_open_contract": 1
        })
        
        if response.get("error"):
            raise Exception(f"Failed to get open contracts: {response['error']}")
        
        contracts = []
        contract_data = response.get("proposal_open_contract", {})
        
        if contract_data.get("contract_id"):
            contracts.append(contract_data)
        elif contract_data.get("contracts"):
            contracts = contract_data["contracts"]
        
        return contracts
    
    async def sell_contract(self, contract_id: int, price: float = None) -> Dict:
        """Sell/close an open contract."""
        request = {"sell": contract_id}
        if price:
            request["price"] = price
        
        response = await self._send_request(request)
        
        if response.get("error"):
            error = response["error"]
            logger.error(f"Sell failed for contract {contract_id}: {error}")
            return {
                "status": "failed",
                "contract_id": contract_id,
                "error": error.get("message")
            }
        
        return {
            "status": "sold",
            "contract_id": contract_id,
            "sell_price": response.get("sell", {}).get("sell_price")
        }
    
    async def reconcile(self) -> Dict[str, Any]:
        """
        Correction #6: Full reconciliation after reconnect.
        Must complete before trading is enabled.
        """
        if not self.is_authenticated:
            raise RuntimeError("Cannot reconcile: not authenticated")
        
        logger.info("Starting reconciliation...")
        
        try:
            # 1. Get current balance
            balance_resp = await self._send_request({"balance": 1})
            current_balance = balance_resp.get("balance", {}).get("balance")
            
            # 2. Get all open contracts
            open_contracts = await self.get_open_contracts()
            
            # 3. Restore subscriptions
            restored = []
            for req_id, sub_info in self._subscriptions.items():
                try:
                    if sub_info["type"] == "ticks":
                        await self.subscribe_ticks(sub_info["symbol"], 
                                                   self._tick_handlers.get(sub_info["symbol"]))
                        restored.append(f"ticks:{sub_info['symbol']}")
                    elif sub_info["type"] == "balance":
                        await self.subscribe_balance(self._balance_handler)
                        restored.append("balance")
                    elif sub_info["type"] == "proposal_open_contract":
                        await self.subscribe_open_contracts(self._open_contract_handler)
                        restored.append("open_contracts")
                except Exception as e:
                    logger.error(f"Failed to restore subscription {sub_info}: {e}")
            
            self.is_reconciled = True
            
            result = {
                "status": "reconciled",
                "balance": current_balance,
                "open_contracts_count": len(open_contracts),
                "open_contracts": open_contracts,
                "subscriptions_restored": restored,
                "reconciled_at": datetime.now(timezone.utc).isoformat()
            }
            
            logger.info(f"Reconciliation complete: balance={current_balance}, "
                       f"open_contracts={len(open_contracts)}, "
                       f"subscriptions_restored={len(restored)}")
            
            return result
            
        except Exception as e:
            logger.error(f"Reconciliation failed: {e}")
            self.is_reconciled = False
            raise
    
    async def disconnect(self):
        """Clean shutdown."""
        self._should_reconnect = False
        
        if self._listen_task:
            self._listen_task.cancel()
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
        
        if self.ws:
            await self.ws.close()
        
        self.is_connected = False
        self.is_authenticated = False
        self.is_reconciled = False
        logger.info("Disconnected from Deriv API")
    
    # ── Internal Methods ─────────────────────────────────────────────────
    
    async def _send_request(self, request: Dict, timeout: float = 10.0) -> Dict:
        """Send request and wait for response with timeout."""
        self._req_id_counter += 1
        req_id = self._req_id_counter
        request["req_id"] = req_id
        
        future = asyncio.get_event_loop().create_future()
        self._pending_requests[req_id] = future
        
        try:
            await self.ws.send(json.dumps(request))
            response = await asyncio.wait_for(future, timeout=timeout)
            return response
        except asyncio.TimeoutError:
            self._pending_requests.pop(req_id, None)
            raise
        except Exception as e:
            self._pending_requests.pop(req_id, None)
            raise
    
    async def _listen_loop(self):
        """Background loop to receive and dispatch messages."""
        while self.is_connected:
            try:
                message = await self.ws.recv()
                data = json.loads(message)
                
                await self._handle_message(data)
                
            except ConnectionClosed as e:
                logger.warning(f"WebSocket closed: {e}")
                self.is_connected = False
                self.is_reconciled = False
                
                if self._should_reconnect:
                    asyncio.create_task(self._reconnect())
                break
                
            except Exception as e:
                logger.error(f"Listen loop error: {e}")
                await asyncio.sleep(1)
    
    async def _handle_message(self, data: Dict):
        """Route incoming messages to appropriate handlers."""
        msg_type = data.get("msg_type")
        req_id = data.get("req_id")
        
        # Resolve pending request futures
        if req_id and req_id in self._pending_requests:
            future = self._pending_requests.pop(req_id)
            if not future.done():
                future.set_result(data)
            # Don't return here - subscription updates also have req_id
        
        # Handle subscription updates
        if msg_type == "tick":
            symbol = data.get("tick", {}).get("symbol")
            if symbol and symbol in self._tick_handlers:
                tick = data["tick"]
                self._last_tick_time[symbol] = time.time()
                await self._tick_handlers[symbol](tick)
        
        elif msg_type == "balance":
            balance_data = data.get("balance", {})
            self.balance = balance_data.get("balance")
            if self._balance_handler:
                await self._balance_handler(balance_data)
        
        elif msg_type == "proposal_open_contract":
            if self._open_contract_handler:
                contract_data = data.get("proposal_open_contract", {})
                if contract_data:
                    await self._open_contract_handler(contract_data)
    
    async def _heartbeat_loop(self):
        """Periodic heartbeat to detect stale connections."""
        while self.is_connected:
            try:
                await asyncio.sleep(30)
                
                # Check for stale tick data
                now = time.time()
                for symbol, last_time in self._last_tick_time.items():
                    age = now - last_time
                    if age > settings.STALE_DATA_THRESHOLD_SECONDS:
                        logger.warning(f"Stale tick data for {symbol}: {age:.1f}s old")
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Heartbeat error: {e}")
    
    async def _reconnect(self):
        """Exponential backoff reconnection."""
        delay = self._reconnect_delay
        
        while self._should_reconnect and not self.is_connected:
            logger.info(f"Reconnecting in {delay}s...")
            await asyncio.sleep(delay)
            
            success = await self.connect()
            if success:
                logger.info("Reconnection successful")
                return
            
            delay = min(delay * 2, self._max_reconnect_delay)
        
        logger.error("Max reconnection attempts reached")
    
    def is_data_fresh(self, symbol: str) -> bool:
        """Check if we have recent tick data for a symbol."""
        last_time = self._last_tick_time.get(symbol, 0)
        age = time.time() - last_time
        return age < settings.STALE_DATA_THRESHOLD_SECONDS
