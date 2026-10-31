#!/usr/bin/env python3
"""
Angel One SmartAPI Data Provider for Indian Markets

Provides market data: option chain, LTP, historical data, Greeks, OI data.
Requires Angel One SmartAPI credentials in environment variables:
- ANGEL_API_KEY
- ANGEL_CLIENT_ID
- ANGEL_PASSWORD
- ANGEL_TOTP_SECRET (for TOTP generation)
"""

import os
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Any
from functools import lru_cache

IST = timezone(timedelta(hours=5, minutes=30))

# Suppress SmartAPI logs
logging.getLogger("smartapi").setLevel(logging.WARNING)
logging.getLogger("websocket").setLevel(logging.WARNING)

try:
    from SmartApi import SmartConnect
    import pyotp
    SMARTAPI_AVAILABLE = True
except ImportError:
    SMARTAPI_AVAILABLE = False
    SmartConnect = None
    pyotp = None


class AngelOneDataProvider:
    """Angel One SmartAPI data provider for NSE/BSE/MCX market data."""

    # Symbol token mapping for common indices (token -> exchange:trading_symbol)
    # These are commonly used tokens - actual tokens should be fetched via searchScrip
    INDEX_TOKENS = {
        "^NSEI": {"token": "99926000", "exchange": "NSE", "symbol": "NIFTY"},
        "^NSEBANK": {"token": "99926009", "exchange": "NSE", "symbol": "BANKNIFTY"},
        "GOLDM.NS": {"token": "2885", "exchange": "MCX", "symbol": "GOLDM"},  # Gold Mini
    }

    def __init__(self):
        self.api_key = os.environ.get("ANGEL_API_KEY")
        self.client_id = os.environ.get("ANGEL_CLIENT_ID")
        self.password = os.environ.get("ANGEL_PASSWORD")
        self.totp_secret = os.environ.get("ANGEL_TOTP_SECRET")
        self.smart_api = None
        self.feed_token = None
        self._authenticated = False

    def _check_credentials(self) -> bool:
        """Check if all required credentials are available."""
        return all([self.api_key, self.client_id, self.password, self.totp_secret])

    def authenticate(self) -> bool:
        """Authenticate with Angel One SmartAPI."""
        if not SMARTAPI_AVAILABLE:
            print("smartapi-python not installed. Run: pip install smartapi-python pyotp", file=__import__('sys').stderr)
            return False

        if not self._check_credentials():
            print("Angel One credentials not found in environment variables:", file=__import__('sys').stderr)
            print("  ANGEL_API_KEY, ANGEL_CLIENT_ID, ANGEL_PASSWORD, ANGEL_TOTP_SECRET", file=__import__('sys').stderr)
            return False

        try:
            self.smart_api = SmartConnect(api_key=self.api_key)
            totp = pyotp.TOTP(self.totp_secret).now()
            data = self.smart_api.generateSession(self.client_id, self.password, totp)

            if data.get("status") and data.get("data"):
                self.feed_token = self.smart_api.getfeedToken()
                self.smart_api.setAccessToken(data["data"]["jwtToken"])
                self.smart_api.setRefreshToken(data["data"]["refreshToken"])
                self.smart_api.setFeedToken(self.feed_token)
                self._authenticated = True
                return True
            else:
                print(f"Angel One authentication failed: {data}", file=__import__('sys').stderr)
                return False
        except Exception as e:
            print(f"Angel One authentication error: {e}", file=__import__('sys').stderr)
            return False

    def ensure_authenticated(self) -> bool:
        """Ensure authentication, retry if needed."""
        if self._authenticated and self.smart_api:
            return True
        return self.authenticate()

    def search_scrip(self, exchange: str, symbol: str) -> Optional[Dict]:
        """Search for scrip token."""
        if not self.ensure_authenticated():
            return None
        try:
            result = self.smart_api.searchScrip(exchange, symbol)
            if result.get("status") and result.get("data"):
                return result["data"][0] if result["data"] else None
        except Exception as e:
            print(f"Search scrip error: {e}", file=__import__('sys').stderr)
        return None

    def get_ltp(self, exchange: str, token: str, trading_symbol: str = None) -> Optional[float]:
        """Get Last Traded Price for a symbol."""
        if not self.ensure_authenticated():
            return None
        try:
            result = self.smart_api.ltpData(exchange, token, trading_symbol or "")
            if result.get("status") and result.get("data"):
                return float(result["data"].get("ltp", 0))
        except Exception as e:
            print(f"LTP fetch error for {exchange}:{token}: {e}", file=__import__('sys').stderr)
        return None

    def get_option_chain(self, symbol: str, expiry: str = None) -> Optional[Dict]:
        """
        Get option chain for index/equity.
        Note: Angel One's getMarketData/getOIData might provide this.
        Returns data in NSE-like format for compatibility.
        """
        if not self.ensure_authenticated():
            return None

        # For indices, we need the correct token
        index_info = self.INDEX_TOKENS.get(symbol)
        if not index_info:
            print(f"Unknown symbol for option chain: {symbol}", file=__import__('sys').stderr)
            return None

        try:
            # Try getMarketData for option chain-like data
            # This is a placeholder - Angel One's API may need specific endpoints
            # For now, use getOIData for OI buildup
            result = self.smart_api.getOIData(
                exchange=index_info["exchange"],
                tradingsymbol=index_info["symbol"],
                symboltoken=index_info["token"],
            )
            if result.get("status") and result.get("data"):
                return self._convert_oi_to_chain(result["data"], symbol)
        except Exception as e:
            print(f"Option chain fetch error for {symbol}: {e}", file=__import__('sys').stderr)
        return None

    def _convert_oi_to_chain(self, oi_data: List[Dict], symbol: str) -> Dict:
        """Convert Angel One OI data to NSE-like option chain format."""
        # This is a simplified conversion - actual implementation depends on API response format
        expiries = []
        chain = []
        seen_expiries = set()

        for item in oi_data:
            expiry = item.get("expiryDate", "")
            if expiry and expiry not in seen_expiries:
                expiries.append(expiry)
                seen_expiries.add(expiry)

            strike = float(item.get("strikePrice", 0))
            ce = item.get("callOption", {})
            pe = item.get("putOption", {})

            chain.append({
                "strikePrice": strike,
                "expiryDate": expiry,
                "CE": {
                    "lastPrice": ce.get("ltp"),
                    "impliedVolatility": ce.get("iv"),
                    "delta": ce.get("delta"),
                    "gamma": ce.get("gamma"),
                    "theta": ce.get("theta"),
                    "vega": ce.get("vega"),
                    "openInterest": ce.get("oi"),
                    "totalTradedVolume": ce.get("volume"),
                    "bidprice": ce.get("bid"),
                    "askPrice": ce.get("ask"),
                },
                "PE": {
                    "lastPrice": pe.get("ltp"),
                    "impliedVolatility": pe.get("iv"),
                    "delta": pe.get("delta"),
                    "gamma": pe.get("gamma"),
                    "theta": pe.get("theta"),
                    "vega": pe.get("vega"),
                    "openInterest": pe.get("oi"),
                    "totalTradedVolume": pe.get("volume"),
                    "bidprice": pe.get("bid"),
                    "askPrice": pe.get("ask"),
                }
            })

        return {"records": {"expiryDates": expiries, "data": chain}}

    def get_historical_data(self, symbol: str, interval: str = "FIVE_MINUTE",
                            from_date: str = None, to_date: str = None) -> Optional[List[Dict]]:
        """
        Get historical candle data.
        interval: ONE_MINUTE, FIVE_MINUTE, FIFTEEN_MINUTE, THIRTY_MINUTE, ONE_HOUR, ONE_DAY
        """
        if not self.ensure_authenticated():
            return None

        index_info = self.INDEX_TOKENS.get(symbol)
        if not index_info:
            print(f"Unknown symbol for historical data: {symbol}", file=__import__('sys').stderr)
            return None

        if not from_date:
            from_date = (datetime.now(IST) - timedelta(days=30)).strftime("%Y-%m-%d %H:%M")
        if not to_date:
            to_date = datetime.now(IST).strftime("%Y-%m-%d %H:%M")

        try:
            result = self.smart_api.getCandleData({
                "exchange": index_info["exchange"],
                "symboltoken": index_info["token"],
                "interval": interval,
                "fromdate": from_date,
                "todate": to_date,
            })
            if result.get("status") and result.get("data"):
                # Format: [timestamp, open, high, low, close, volume]
                candles = []
                for c in result["data"]:
                    candles.append({
                        "timestamp": c[0],
                        "open": c[1],
                        "high": c[2],
                        "low": c[3],
                        "close": c[4],
                        "volume": c[5],
                    })
                return candles
        except Exception as e:
            print(f"Historical data error for {symbol}: {e}", file=__import__('sys').stderr)
        return None

    def get_option_greeks(self, symbol: str, strike: float, expiry: str,
                          option_type: str) -> Optional[Dict]:
        """Get option Greeks for a specific strike."""
        if not self.ensure_authenticated():
            return None

        index_info = self.INDEX_TOKENS.get(symbol)
        if not index_info:
            return None

        try:
            # option_type: "CE" or "PE"
            result = self.smart_api.optionGreek({
                "exchange": index_info["exchange"],
                "tradingsymbol": f"{index_info['symbol']}{expiry}{int(strike)}{option_type}",
                "symboltoken": index_info["token"],
            })
            if result.get("status") and result.get("data"):
                return result["data"]
        except Exception as e:
            print(f"Option Greeks error: {e}", file=__import__('sys').stderr)
        return None

    def get_oi_buildup(self, symbol: str) -> Optional[Dict]:
        """Get OI buildup data for index."""
        if not self.ensure_authenticated():
            return None

        index_info = self.INDEX_TOKENS.get(symbol)
        if not index_info:
            return None

        try:
            result = self.smart_api.oIBuildup({
                "exchange": index_info["exchange"],
                "tradingsymbol": index_info["symbol"],
                "symboltoken": index_info["token"],
            })
            if result.get("status") and result.get("data"):
                return result["data"]
        except Exception as e:
            print(f"OI buildup error: {e}", file=__import__('sys').stderr)
        return None

    def get_put_call_ratio(self, symbol: str) -> Optional[Dict]:
        """Get Put-Call Ratio for index."""
        if not self.ensure_authenticated():
            return None

        index_info = self.INDEX_TOKENS.get(symbol)
        if not index_info:
            return None

        try:
            result = self.smart_api.putCallRatio({
                "exchange": index_info["exchange"],
                "tradingsymbol": index_info["symbol"],
                "symboltoken": index_info["token"],
            })
            if result.get("status") and result.get("data"):
                return result["data"]
        except Exception as e:
            print(f"PCR error: {e}", file=__import__('sys').stderr)
        return None


# Global instance
_angel_provider = None


def get_angel_provider() -> Optional[AngelOneDataProvider]:
    """Get or create global Angel One provider instance."""
    global _angel_provider
    if _angel_provider is None:
        _angel_provider = AngelOneDataProvider()
    return _angel_provider


def fetch_angel_option_chain(symbol: str) -> Optional[Dict]:
    """Fetch option chain via Angel One (convenience function)."""
    provider = get_angel_provider()
    if not provider._check_credentials():
        return None
    return provider.get_option_chain(symbol)


def fetch_angel_ltp(symbol: str) -> Optional[float]:
    """Fetch LTP via Angel One (convenience function)."""
    provider = get_angel_provider()
    if not provider._check_credentials():
        return None
    index_info = provider.INDEX_TOKENS.get(symbol)
    if not index_info:
        return None
    return provider.get_ltp(index_info["exchange"], index_info["token"], index_info["symbol"])


def fetch_angel_historical(symbol: str, interval: str = "FIVE_MINUTE",
                           days: int = 30) -> Optional[List[Dict]]:
    """Fetch historical data via Angel One (convenience function)."""
    provider = get_angel_provider()
    if not provider._check_credentials():
        return None
    from_date = (datetime.now(IST) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M")
    to_date = datetime.now(IST).strftime("%Y-%m-%d %H:%M")
    return provider.get_historical_data(symbol, interval, from_date, to_date)