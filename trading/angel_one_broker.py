"""
trading/angel_one_broker.py
Angel One SmartAPI integration: login, LTP, orders, positions, holdings.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import pyotp
from loguru import logger

import config


class AngelOneBroker:
    """Wrapper around the Angel One SmartAPI Python client."""

    def __init__(self):
        self.smart_api = None
        self.auth_token: Optional[str] = None
        self.feed_token: Optional[str] = None
        self._instruments_df = None
        self._last_login: float = 0.0

    # ── Authentication ─────────────────────────────────────────────────────────

    def login(self) -> bool:
        """
        Authenticate with Angel One SmartAPI.
        Returns True on success, False on failure.
        Handles TOTP generation via pyotp.
        """
        try:
            from SmartApi import SmartConnect  # type: ignore

            self.smart_api = SmartConnect(api_key=config.ANGEL_ONE_API_KEY)
            totp = pyotp.TOTP(config.ANGEL_ONE_TOTP_SECRET).now()
            data = self.smart_api.generateSession(
                config.ANGEL_ONE_CLIENT_ID,
                config.ANGEL_ONE_PASSWORD,
                totp,
            )
            if not data or data.get("status") is False:
                logger.error(f"Angel One login failed: {data}")
                return False

            self.auth_token = data["data"].get("jwtToken")
            self.feed_token = self.smart_api.getfeedToken()
            self._last_login = time.time()
            logger.info(f"Angel One login successful. Client: {config.ANGEL_ONE_CLIENT_ID}")
            return True
        except Exception as exc:
            logger.error(f"Angel One login exception: {exc}")
            return False

    def ensure_session(self) -> bool:
        """Re-login if session is older than 8 hours."""
        age = time.time() - self._last_login
        if age > 8 * 3600 or self.smart_api is None:
            logger.info("Session expired or missing — re-logging in")
            return self.login()
        return True

    # ── Market Data ────────────────────────────────────────────────────────────

    def get_ltp(
        self, symbol: str, token: str, exchange: str = "NSE"
    ) -> Optional[float]:
        """Get Last Traded Price for a symbol."""
        if not self.ensure_session():
            return None
        try:
            data = self.smart_api.ltpData(exchange, symbol, token)
            if data and data.get("status"):
                return float(data["data"]["ltp"])
            logger.warning(f"LTP unavailable for {symbol}")
            return None
        except Exception as exc:
            logger.error(f"get_ltp({symbol}): {exc}")
            return None

    # ── Orders ─────────────────────────────────────────────────────────────────

    def place_order(
        self,
        symbol: str,
        token: str,
        qty: int,
        side: str,
        order_type: str = "MARKET",
        price: float = 0.0,
        product_type: str = "INTRADAY",
        exchange: str = "NSE",
        variety: str = "NORMAL",
    ) -> Optional[str]:
        """
        Place an order.
        side: 'BUY' or 'SELL'
        order_type: 'MARKET' | 'LIMIT' | 'SL' | 'SL-M'
        product_type: 'INTRADAY' | 'DELIVERY' | 'CARRYFORWARD'
        Returns order_id on success, None on failure.
        """
        if not self.ensure_session():
            return None
        try:
            order_params = {
                "variety": variety,
                "tradingsymbol": symbol,
                "symboltoken": token,
                "transactiontype": side.upper(),
                "exchange": exchange.upper(),
                "ordertype": order_type.upper(),
                "producttype": product_type.upper(),
                "duration": "DAY",
                "price": str(price) if order_type == "LIMIT" else "0",
                "quantity": str(qty),
            }
            response = self.smart_api.placeOrder(order_params)
            if response and response.get("status"):
                order_id = response["data"]["orderid"]
                logger.info(
                    f"Order placed: {side} {qty} {symbol} @ {price} → order_id={order_id}"
                )
                return str(order_id)
            logger.error(f"Order placement failed: {response}")
            return None
        except Exception as exc:
            logger.error(f"place_order({symbol}): {exc}")
            return None

    def modify_order(
        self, order_id: str, new_price: float, new_qty: int,
        order_type: str = "LIMIT", variety: str = "NORMAL",
    ) -> bool:
        if not self.ensure_session():
            return False
        try:
            params = {
                "variety": variety,
                "orderid": order_id,
                "ordertype": order_type,
                "producttype": "INTRADAY",
                "duration": "DAY",
                "price": str(new_price),
                "quantity": str(new_qty),
            }
            response = self.smart_api.modifyOrder(params)
            return bool(response and response.get("status"))
        except Exception as exc:
            logger.error(f"modify_order({order_id}): {exc}")
            return False

    def cancel_order(self, order_id: str, variety: str = "NORMAL") -> bool:
        if not self.ensure_session():
            return False
        try:
            response = self.smart_api.cancelOrder(order_id, variety)
            return bool(response and response.get("status"))
        except Exception as exc:
            logger.error(f"cancel_order({order_id}): {exc}")
            return False

    # ── Position / Holdings ────────────────────────────────────────────────────

    def get_positions(self) -> List[Dict]:
        if not self.ensure_session():
            return []
        try:
            data = self.smart_api.position()
            if data and data.get("status") and data.get("data"):
                return data["data"]
            return []
        except Exception as exc:
            logger.error(f"get_positions: {exc}")
            return []

    def get_holdings(self) -> List[Dict]:
        if not self.ensure_session():
            return []
        try:
            data = self.smart_api.holding()
            if data and data.get("status") and data.get("data"):
                return data["data"]
            return []
        except Exception as exc:
            logger.error(f"get_holdings: {exc}")
            return []

    def get_order_book(self) -> List[Dict]:
        if not self.ensure_session():
            return []
        try:
            data = self.smart_api.orderBook()
            if data and data.get("status") and data.get("data"):
                return data["data"]
            return []
        except Exception as exc:
            logger.error(f"get_order_book: {exc}")
            return []

    def get_trade_book(self) -> List[Dict]:
        if not self.ensure_session():
            return []
        try:
            data = self.smart_api.tradeBook()
            if data and data.get("status") and data.get("data"):
                return data["data"]
            return []
        except Exception as exc:
            logger.error(f"get_trade_book: {exc}")
            return []

    def get_profile(self) -> Dict:
        if not self.ensure_session():
            return {}
        try:
            data = self.smart_api.getProfile(self.auth_token)
            if data and data.get("status"):
                return data.get("data", {})
            return {}
        except Exception as exc:
            logger.error(f"get_profile: {exc}")
            return {}

    def get_funds(self) -> Dict:
        """Return available margin / funds."""
        if not self.ensure_session():
            return {}
        try:
            data = self.smart_api.rmsLimit()
            if data and data.get("status"):
                return data.get("data", {})
            return {}
        except Exception as exc:
            logger.error(f"get_funds: {exc}")
            return {}
