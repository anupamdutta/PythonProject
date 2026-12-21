"""
Data models for Derivatives Paper Trading
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class OrderAction(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    SL = "SL"        # Stop-Loss Limit
    SL_M = "SL-M"    # Stop-Loss Market


class OrderStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PENDING = "PENDING"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


class ProductType(str, Enum):
    MIS = "MIS"      # Intraday
    NRML = "NRML"    # Overnight Carryforward


class Exchange(str, Enum):
    NFO = "NFO"
    BFO = "BFO"
    MCX = "MCX"
    NSE = "NSE"


DEFAULT_LOT_SIZES = {
    # NFO
    "NIFTY": 75,
    "BANKNIFTY": 30,
    "FINNIFTY": 65,
    "MIDCPNIFTY": 120,
    # BFO
    "SENSEX": 20,
    "BANKEX": 30,
    # MCX (contract multipliers — Kite instruments.csv reports lot_size=1 for MCX)
    "CRUDEOILM": 10,
    "CRUDEOIL": 100,
    "NATGASMINI": 250,
    "NATURALGAS": 1250,
    "GOLDGUINEA": 1,
    "GOLDPETAL": 1,
    "GOLDTEN": 1,
    "GOLDM": 10,
    "GOLD": 100,
    "SILVERMIC": 1,
    "SILVERM": 5,
    "SILVER": 30,
    "COPPER": 2500,
    "ZINCMINI": 1000,
    "ZINC": 5000,
    "ALUMINI": 1000,
    "ALUMINIUM": 5000,
    "LEADMINI": 1000,
    "LEAD": 5000,
    "NICKEL": 1500,
}


def get_default_lot_size(symbol: str) -> int:
    """Match longest prefix first so CRUDEOILM/GOLDM/SILVERM never match CRUDEOIL/GOLD/SILVER."""
    sym_upper = (symbol or "").strip().upper()
    for prefix, lot in sorted(DEFAULT_LOT_SIZES.items(), key=lambda kv: len(kv[0]), reverse=True):
        if sym_upper.startswith(prefix):
            return lot
    return 1


def resolve_lot_size(symbol: str, exchange: str = "", csv_lot: Optional[int] = None) -> int:
    """
    Single source of truth for derivative lot size / MCX contract multiplier.
    - For MCX: Kite instruments.csv reports lot_size=1; use the actual MCX contract multiplier
      (e.g. CRUDEOIL=100, CRUDEOILM=10, NATURALGAS=1250, GOLD=100, SILVER=30).
    - For NFO/BFO: prefer csv_lot (> 1) from instruments.csv, falling back to DEFAULT_LOT_SIZES.
    """
    ex = (exchange or "").strip().upper()
    lot_v = int(csv_lot) if (csv_lot is not None and int(csv_lot) > 0) else 0
    if ex == "MCX":
        mcx_mult = get_default_lot_size(symbol)
        if mcx_mult > 1:
            return mcx_mult
        return lot_v if lot_v > 0 else 1
    if lot_v > 1:
        return lot_v
    default_v = get_default_lot_size(symbol)
    if default_v > 1:
        return default_v
    return lot_v if lot_v > 0 else 1


@dataclass
class Quote:
    symbol: str
    exchange: str
    ltp: float = 0.0
    change: float = 0.0
    change_pct: float = 0.0
    high: float = 0.0
    low: float = 0.0
    open: float = 0.0
    close: float = 0.0       # Pre Close
    bid: float = 0.0         # Best Bid
    ask: float = 0.0         # Best Ask
    bid_qty: int = 0
    ask_qty: int = 0
    lot_size: int = 1
    instrument_token: Optional[int] = None
    last_updated: datetime = field(default_factory=datetime.now)


@dataclass
class Order:
    order_id: str
    symbol: str
    exchange: str
    action: OrderAction
    order_type: OrderType
    lots: int
    lot_size: int
    quantity: int
    price: float           # Requested limit price (0 for Market / SL-M)
    trigger_price: float = 0.0   # Stop-loss trigger price (for SL and SL-M)
    triggered: bool = False      # True once SL trigger price has been hit
    filled_price: float = 0.0
    status: OrderStatus = OrderStatus.PENDING
    product: ProductType = ProductType.MIS
    created_at: datetime = field(default_factory=datetime.now)
    filled_at: Optional[datetime] = None
    rejection_reason: str = ""
    is_protective_sl: bool = False  # Auto-cancelled when parent position closes to 0
    attach_sl_trigger: float = 0.0  # If > 0 on LIMIT/MARKET entry, spawns protective SL-M on fill


@dataclass
class Position:
    symbol: str
    exchange: str
    product: ProductType
    net_qty: int = 0         # Positive for Long, Negative for Short
    lot_size: int = 1
    buy_qty: int = 0
    sell_qty: int = 0
    buy_value: float = 0.0
    sell_value: float = 0.0
    avg_buy_price: float = 0.0
    avg_sell_price: float = 0.0
    current_ltp: float = 0.0
    current_bid: float = 0.0
    current_ask: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0

    @property
    def total_pnl(self) -> float:
        return self.realized_pnl + self.unrealized_pnl

    def update_mtm(self, ltp: float, bid: float = 0.0, ask: float = 0.0):
        if ltp > 0:
            self.current_ltp = ltp
        if bid > 0:
            self.current_bid = bid
        if ask > 0:
            self.current_ask = ask

        # Institutional-grade liquidation MTM based on Best Bid / Best Ask
        if self.net_qty > 0:
            # Long position exits by SELLING into Best Bid
            exit_price = self.current_bid if self.current_bid > 0 else self.current_ltp
            if exit_price > 0:
                self.unrealized_pnl = (exit_price - self.avg_buy_price) * self.net_qty
        elif self.net_qty < 0:
            # Short position exits by BUYING from Best Ask
            exit_price = self.current_ask if self.current_ask > 0 else self.current_ltp
            if exit_price > 0:
                self.unrealized_pnl = (self.avg_sell_price - exit_price) * abs(self.net_qty)
        else:
            self.unrealized_pnl = 0.0
