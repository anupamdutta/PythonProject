"""
Virtual Paper Trading Simulation Engine with Spread Execution & File Persistence
"""
import os
import json
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Callable
from .models import (
    Order, Position, Quote, OrderAction, OrderType, OrderStatus, ProductType, resolve_lot_size
)
from .margin import calculate_portfolio_margin, simulate_order_margin_delta


POSITIONS_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "positions.json")


class PaperTradingEngine:
    def __init__(self, initial_capital: float = 500000.0):
        self.initial_capital: float = initial_capital
        self.cash_balance: float = initial_capital
        self.positions: Dict[str, Position] = {}
        self.orders: List[Order] = []
        self.quotes: Dict[str, Quote] = {}
        self.instrument_meta: Dict[str, dict] = {}
        self.on_portfolio_update: Optional[Callable[[], None]] = None
        self.on_order_update: Optional[Callable[[Order], None]] = None

        self.load_state_from_file()

    def reset_account(self, initial_capital: Optional[float] = None):
        if initial_capital is not None:
            self.initial_capital = initial_capital
        self.cash_balance = self.initial_capital
        self.positions.clear()
        self.orders.clear()
        self.save_state_to_file()
        if self.on_portfolio_update:
            self.on_portfolio_update()

    def update_quote(self, quote: Quote):
        self.quotes[quote.symbol] = quote

        for pos_key, pos in self.positions.items():
            if pos.symbol == quote.symbol:
                if pos.net_qty != 0:
                    pos.update_mtm(quote.ltp, quote.bid, quote.ask)
                elif quote.ltp > 0:
                    pos.current_ltp = quote.ltp

        self._check_pending_orders(quote)

        if self.on_portfolio_update:
            self.on_portfolio_update()

    def _check_pending_orders(self, quote: Quote):
        for order in list(self.orders):
            if order.status != OrderStatus.PENDING:
                continue
            if order.symbol != quote.symbol:
                continue

            ltp = quote.ltp
            if ltp <= 0:
                # Only trigger/execute when an actual market trade (LTP) is printed
                continue

            if order.order_type == OrderType.LIMIT:
                fill = False
                fill_price = order.price
                if order.action == OrderAction.BUY:
                    if ltp <= order.price:
                        fill = True
                        fill_price = quote.ask if quote.ask > 0 else ltp
                elif order.action == OrderAction.SELL:
                    if ltp >= order.price:
                        fill = True
                        fill_price = quote.bid if quote.bid > 0 else ltp
                if fill:
                    self._execute_fill(order, fill_price)

            elif order.order_type in (OrderType.SL_M, OrderType.SL):
                trig = order.trigger_price
                if trig <= 0:
                    continue
                if not order.triggered:
                    if order.action == OrderAction.SELL:
                        if ltp <= trig:
                            order.triggered = True
                    else:
                        if ltp >= trig:
                            order.triggered = True

                if order.triggered:
                    if order.order_type == OrderType.SL_M:
                        if order.action == OrderAction.SELL:
                            fill_price = quote.bid if quote.bid > 0 else ltp
                        else:
                            fill_price = quote.ask if quote.ask > 0 else ltp
                        self._execute_fill(order, fill_price)
                    else:
                        if order.action == OrderAction.SELL:
                            if ltp >= order.price:
                                fill_price = quote.bid if quote.bid > 0 else ltp
                                self._execute_fill(order, fill_price)
                        else:
                            if ltp <= order.price:
                                fill_price = quote.ask if quote.ask > 0 else ltp
                                self._execute_fill(order, fill_price)

    def place_order(
        self,
        symbol: str,
        exchange: str,
        action: OrderAction,
        order_type: OrderType,
        lots: int,
        lot_size: int,
        price: float = 0.0,
        product: ProductType = ProductType.MIS,
        trigger_price: float = 0.0,
        is_protective_sl: bool = False,
        quantity_override: Optional[int] = None,
        attach_sl_trigger: float = 0.0,
    ) -> Order:
        resolved_lot = resolve_lot_size(symbol, exchange, lot_size)
        lots = max(1, int(lots or 1))
        quantity = int(quantity_override) if (quantity_override is not None and quantity_override > 0) else (lots * resolved_lot)
        order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"

        order = Order(
            order_id=order_id,
            symbol=symbol,
            exchange=exchange,
            action=action,
            order_type=order_type,
            lots=lots,
            lot_size=resolved_lot,
            quantity=quantity,
            price=price,
            trigger_price=trigger_price,
            product=product,
            status=OrderStatus.PENDING,
            is_protective_sl=is_protective_sl,
            attach_sl_trigger=attach_sl_trigger if order_type in (OrderType.MARKET, OrderType.LIMIT) else 0.0,
        )
        self.orders.insert(0, order)

        quote = self.quotes.get(symbol)
        est_px = price if price > 0 else (
            (quote.ask if (action == OrderAction.BUY and quote and quote.ask > 0) else
             (quote.bid if (action == OrderAction.SELL and quote and quote.bid > 0) else
              (quote.ltp if quote and quote.ltp > 0 else 0.0)))
        )

        # Pre-trade portfolio margin check (skip only for protective SL; also catches unhedging a short leg)
        if not is_protective_sl and est_px > 0:
            add_margin, _ = simulate_order_margin_delta(
                self.positions,
                symbol,
                exchange,
                action,
                quantity,
                est_px,
                product,
                instrument_meta=self.instrument_meta,
                quotes=self.quotes,
            )
            avail = self.available_margin
            if add_margin > avail + 1e-6:
                order.status = OrderStatus.REJECTED
                order.rejection_reason = (
                    f"Insufficient margin: Need ₹{add_margin:,.0f}, Avail ₹{avail:,.0f}"
                )
                self.save_state_to_file()
                return order

        if order_type == OrderType.MARKET:
            if quote and (quote.ltp > 0 or quote.ask > 0 or quote.bid > 0):
                if action == OrderAction.BUY:
                    fill_price = quote.ask if quote.ask > 0 else quote.ltp
                else:
                    fill_price = quote.bid if quote.bid > 0 else quote.ltp

                self._execute_fill(order, fill_price)
            elif price > 0:
                self._execute_fill(order, price)
            else:
                order.status = OrderStatus.REJECTED
                order.rejection_reason = "No market price / bid-ask available"
        elif order_type == OrderType.LIMIT:
            if price <= 0:
                order.status = OrderStatus.REJECTED
                order.rejection_reason = "Limit price must be > 0"
            elif quote and quote.ltp > 0:
                if action == OrderAction.BUY:
                    check_p = quote.ask if quote.ask > 0 else quote.ltp
                    if check_p <= price:
                        self._execute_fill(order, check_p)
                elif action == OrderAction.SELL:
                    check_p = quote.bid if quote.bid > 0 else quote.ltp
                    if check_p >= price:
                        self._execute_fill(order, check_p)
        elif order_type in (OrderType.SL_M, OrderType.SL):
            if trigger_price <= 0:
                order.status = OrderStatus.REJECTED
                order.rejection_reason = "SL trigger price must be > 0"
            elif order_type == OrderType.SL and price <= 0:
                order.status = OrderStatus.REJECTED
                order.rejection_reason = "SL limit price must be > 0"
            elif quote and (quote.ltp > 0 or quote.bid > 0 or quote.ask > 0):
                self._check_pending_orders(quote)

        self.save_state_to_file()

        if self.on_order_update:
            self.on_order_update(order)
        if self.on_portfolio_update:
            self.on_portfolio_update()

        return order

    def set_position_sl(self, pos_key: str, trigger_price: float, limit_price: float = 0.0) -> Optional[Order]:
        pos = self.positions.get(pos_key)
        if not pos or pos.net_qty == 0:
            return None
        self._cancel_protective_sls(pos.symbol, pos.product)
        if trigger_price <= 0:
            self.save_state_to_file()
            if self.on_portfolio_update:
                self.on_portfolio_update()
            return None

        sl_action = OrderAction.SELL if pos.net_qty > 0 else OrderAction.BUY
        otype = OrderType.SL if limit_price > 0 else OrderType.SL_M
        qty = abs(pos.net_qty)
        resolved_lot = resolve_lot_size(pos.symbol, pos.exchange, pos.lot_size)
        lots = max(1, qty // resolved_lot) if resolved_lot > 0 else 1

        return self.place_order(
            symbol=pos.symbol,
            exchange=pos.exchange,
            action=sl_action,
            order_type=otype,
            lots=lots,
            lot_size=resolved_lot,
            price=limit_price,
            trigger_price=trigger_price,
            product=pos.product,
            is_protective_sl=True,
            quantity_override=qty,
        )

    def get_active_sl_order(self, symbol: str, product: ProductType) -> Optional[Order]:
        for o in self.orders:
            if (
                o.status == OrderStatus.PENDING
                and o.symbol == symbol
                and o.product == product
                and o.order_type in (OrderType.SL, OrderType.SL_M)
            ):
                return o
        return None

    def _cancel_protective_sls(self, symbol: str, product: ProductType):
        for o in self.orders:
            if (
                o.status == OrderStatus.PENDING
                and o.symbol == symbol
                and o.product == product
                and o.order_type in (OrderType.SL, OrderType.SL_M)
                and o.is_protective_sl
            ):
                o.status = OrderStatus.CANCELLED

    def cancel_order(self, order_id: str) -> bool:
        for order in self.orders:
            if order.order_id == order_id and order.status == OrderStatus.PENDING:
                order.status = OrderStatus.CANCELLED
                self.save_state_to_file()
                if self.on_order_update:
                    self.on_order_update(order)
                return True
        return False

    def cancel_all_pending_orders(self, reason: str = "") -> int:
        cancelled_orders = []
        for order in self.orders:
            if order.status == OrderStatus.PENDING:
                order.status = OrderStatus.CANCELLED
                if reason and not order.rejection_reason:
                    order.rejection_reason = reason
                cancelled_orders.append(order)
        if cancelled_orders:
            self.save_state_to_file()
            if self.on_order_update:
                self.on_order_update(cancelled_orders[0])
        return len(cancelled_orders)

    def cancel_stale_pending_orders(self, today=None) -> int:
        current_date = today or datetime.now().date()
        cancelled_orders = []
        for order in self.orders:
            if order.status == OrderStatus.PENDING and order.created_at.date() < current_date:
                order.status = OrderStatus.CANCELLED
                if not order.rejection_reason:
                    order.rejection_reason = "Auto-cancelled: Day end"
                cancelled_orders.append(order)
        if cancelled_orders:
            self.save_state_to_file()
            if self.on_order_update:
                self.on_order_update(cancelled_orders[0])
        return len(cancelled_orders)

    def _execute_fill(self, order: Order, fill_price: float):
        order.filled_price = fill_price
        order.filled_at = datetime.now()
        order.status = OrderStatus.COMPLETE

        pos_key = f"{order.symbol}_{order.product.value}"
        pos = self.positions.get(pos_key)

        if not pos:
            quote = self.quotes.get(order.symbol)
            pos = Position(
                symbol=order.symbol,
                exchange=order.exchange,
                product=order.product,
                lot_size=order.lot_size,
                current_ltp=fill_price,
                current_bid=quote.bid if quote else fill_price,
                current_ask=quote.ask if quote else fill_price
            )
            self.positions[pos_key] = pos

        qty = order.quantity
        trade_value = fill_price * qty

        if order.action == OrderAction.BUY:
            if pos.net_qty >= 0:
                total_cost = (pos.avg_buy_price * pos.net_qty) + trade_value
                pos.net_qty += qty
                pos.avg_buy_price = total_cost / pos.net_qty if pos.net_qty > 0 else 0.0
            else:
                short_qty = abs(pos.net_qty)
                closed_qty = min(short_qty, qty)
                realized = (pos.avg_sell_price - fill_price) * closed_qty
                pos.realized_pnl += realized
                self.cash_balance += realized

                pos.net_qty += qty
                if pos.net_qty > 0:
                    pos.avg_buy_price = fill_price
                elif pos.net_qty == 0:
                    pos.avg_sell_price = 0.0

            pos.buy_qty += qty
            pos.buy_value += trade_value

        elif order.action == OrderAction.SELL:
            if pos.net_qty <= 0:
                total_cost = (pos.avg_sell_price * abs(pos.net_qty)) + trade_value
                pos.net_qty -= qty
                pos.avg_sell_price = total_cost / abs(pos.net_qty) if pos.net_qty < 0 else 0.0
            else:
                long_qty = pos.net_qty
                closed_qty = min(long_qty, qty)
                realized = (fill_price - pos.avg_buy_price) * closed_qty
                pos.realized_pnl += realized
                self.cash_balance += realized

                pos.net_qty -= qty
                if pos.net_qty < 0:
                    pos.avg_sell_price = fill_price
                elif pos.net_qty == 0:
                    pos.avg_buy_price = 0.0

            pos.sell_qty += qty
            pos.sell_value += trade_value

        quote = self.quotes.get(order.symbol)
        pos.update_mtm(fill_price, quote.bid if quote else 0.0, quote.ask if quote else 0.0)

        if pos.net_qty == 0:
            self._cancel_protective_sls(pos.symbol, pos.product)
        elif order.attach_sl_trigger > 0 and not order.is_protective_sl:
            sl_trig = order.attach_sl_trigger
            order.attach_sl_trigger = 0.0
            sl_action = OrderAction.SELL if pos.net_qty > 0 else OrderAction.BUY
            self.place_order(
                symbol=order.symbol,
                exchange=order.exchange,
                action=sl_action,
                order_type=OrderType.SL_M,
                lots=order.lots,
                lot_size=order.lot_size,
                price=0.0,
                trigger_price=sl_trig,
                product=order.product,
                is_protective_sl=True,
                quantity_override=order.quantity,
            )

        self.save_state_to_file()

        if self.on_order_update:
            self.on_order_update(order)

    def close_position(self, pos_key: str):
        pos = self.positions.get(pos_key)
        if not pos or pos.net_qty == 0:
            return

        action = OrderAction.SELL if pos.net_qty > 0 else OrderAction.BUY
        qty = abs(pos.net_qty)
        resolved_lot = resolve_lot_size(pos.symbol, pos.exchange, pos.lot_size)
        lots = max(1, qty // resolved_lot) if resolved_lot > 0 else 1

        quote = self.quotes.get(pos.symbol)
        if action == OrderAction.SELL:
            exit_price = (quote.bid if (quote and quote.bid > 0) else (pos.current_bid or pos.current_ltp))
        else:
            exit_price = (quote.ask if (quote and quote.ask > 0) else (pos.current_ask or pos.current_ltp))

        self.place_order(
            symbol=pos.symbol,
            exchange=pos.exchange,
            action=action,
            order_type=OrderType.MARKET,
            lots=lots,
            lot_size=resolved_lot,
            price=exit_price or 0.0,
            product=pos.product,
            quantity_override=qty,
        )

    def close_all_positions(self):
        # Close SHORT legs first so long hedge legs are never exited before the short legs they cover
        active_items = [(k, p) for k, p in self.positions.items() if p.net_qty != 0]
        active_items.sort(key=lambda kv: 0 if kv[1].net_qty < 0 else 1)
        for key, _ in active_items:
            self.close_position(key)

    def place_basket_order(self, legs: list) -> list:
        """Places a multi-leg basket order, executing BUY legs before SELL legs for hedge margin benefit."""
        if not legs:
            return []
        ordered_legs = sorted(
            legs,
            key=lambda l: 0 if l.get("action") == OrderAction.BUY else 1
        )
        placed = []
        for leg in ordered_legs:
            order = self.place_order(
                symbol=leg["symbol"],
                exchange=leg["exchange"],
                action=leg["action"],
                order_type=leg["order_type"],
                lots=leg["lots"],
                lot_size=leg["lot_size"],
                price=leg.get("price", 0.0),
                product=leg.get("product", ProductType.NRML),
                trigger_price=leg.get("trigger_price", 0.0),
            )
            placed.append(order)
        return placed

    def save_state_to_file(self):
        try:
            positions_data = {}
            for k, p in self.positions.items():
                if p.net_qty != 0 or p.realized_pnl != 0:
                    positions_data[k] = {
                        "symbol": p.symbol,
                        "exchange": p.exchange,
                        "product": p.product.value,
                        "net_qty": p.net_qty,
                        "lot_size": p.lot_size,
                        "buy_qty": p.buy_qty,
                        "sell_qty": p.sell_qty,
                        "buy_value": p.buy_value,
                        "sell_value": p.sell_value,
                        "avg_buy_price": p.avg_buy_price,
                        "avg_sell_price": p.avg_sell_price,
                        "current_ltp": p.current_ltp,
                        "current_bid": p.current_bid,
                        "current_ask": p.current_ask,
                        "realized_pnl": p.realized_pnl,
                        "unrealized_pnl": p.unrealized_pnl
                    }

            orders_data = []
            for o in self.orders[:500]:
                orders_data.append({
                    "order_id": o.order_id,
                    "symbol": o.symbol,
                    "exchange": o.exchange,
                    "action": o.action.value,
                    "order_type": o.order_type.value,
                    "lots": o.lots,
                    "lot_size": o.lot_size,
                    "quantity": o.quantity,
                    "price": o.price,
                    "trigger_price": o.trigger_price,
                    "triggered": o.triggered,
                    "is_protective_sl": o.is_protective_sl,
                    "attach_sl_trigger": o.attach_sl_trigger,
                    "filled_price": o.filled_price,
                    "status": o.status.value,
                    "product": o.product.value,
                    "rejection_reason": o.rejection_reason,
                    "created_at": o.created_at.isoformat(),
                    "filled_at": o.filled_at.isoformat() if o.filled_at else None
                })

            payload = {
                "initial_capital": self.initial_capital,
                "cash_balance": self.cash_balance,
                "positions": positions_data,
                "orders": orders_data,
                "last_saved": datetime.now().isoformat()
            }

            with open(POSITIONS_FILE, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception as e:
            print("Failed to save positions file:", e)

    def load_state_from_file(self):
        if not os.path.exists(POSITIONS_FILE):
            return

        try:
            with open(POSITIONS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)

            self.initial_capital = data.get("initial_capital", self.initial_capital)
            self.cash_balance = data.get("cash_balance", self.initial_capital)

            positions_data = data.get("positions", {})
            for k, pd in positions_data.items():
                pos = Position(
                    symbol=pd["symbol"],
                    exchange=pd.get("exchange", "MCX"),
                    product=ProductType(pd["product"]),
                    net_qty=pd["net_qty"],
                    lot_size=pd.get("lot_size", 1),
                    buy_qty=pd.get("buy_qty", 0),
                    sell_qty=pd.get("sell_qty", 0),
                    buy_value=pd.get("buy_value", 0.0),
                    sell_value=pd.get("sell_value", 0.0),
                    avg_buy_price=pd.get("avg_buy_price", 0.0),
                    avg_sell_price=pd.get("avg_sell_price", 0.0),
                    current_ltp=pd.get("current_ltp", 0.0),
                    current_bid=pd.get("current_bid", 0.0),
                    current_ask=pd.get("current_ask", 0.0),
                    realized_pnl=pd.get("realized_pnl", 0.0),
                    unrealized_pnl=pd.get("unrealized_pnl", 0.0)
                )
                self.positions[k] = pos

            loaded_orders = []
            for od in data.get("orders", []):
                o = Order(
                    order_id=od["order_id"],
                    symbol=od["symbol"],
                    exchange=od.get("exchange", "MCX"),
                    action=OrderAction(od["action"]),
                    order_type=OrderType(od["order_type"]),
                    lots=od.get("lots", 1),
                    lot_size=od.get("lot_size", 1),
                    quantity=od["quantity"],
                    price=od["price"],
                    trigger_price=od.get("trigger_price", 0.0),
                    triggered=od.get("triggered", False),
                    is_protective_sl=od.get("is_protective_sl", False),
                    attach_sl_trigger=od.get("attach_sl_trigger", 0.0),
                    filled_price=od.get("filled_price", 0.0),
                    status=OrderStatus(od["status"]),
                    product=ProductType(od.get("product", "NRML")),
                    rejection_reason=od.get("rejection_reason", ""),
                    created_at=datetime.fromisoformat(od["created_at"]) if od.get("created_at") else datetime.now(),
                    filled_at=datetime.fromisoformat(od["filled_at"]) if od.get("filled_at") else None
                )
                loaded_orders.append(o)
            self.orders = loaded_orders
            self.cancel_stale_pending_orders()
        except Exception as e:
            print("Failed to load positions file:", e)

    @property
    def total_realized_pnl(self) -> float:
        return sum(p.realized_pnl for p in self.positions.values())

    @property
    def total_unrealized_pnl(self) -> float:
        return sum(p.unrealized_pnl for p in self.positions.values())

    @property
    def total_mtm(self) -> float:
        return self.total_realized_pnl + self.total_unrealized_pnl

    @property
    def net_liquidation_value(self) -> float:
        return self.initial_capital + self.total_mtm

    @property
    def margin_breakdown(self) -> dict[str, float]:
        return calculate_portfolio_margin(
            self.positions,
            instrument_meta=self.instrument_meta,
            quotes=self.quotes,
        )

    @property
    def devolvement_margin(self) -> float:
        return self.margin_breakdown.get("devolvement_margin", 0.0)

    @property
    def margin_used(self) -> float:
        return self.margin_breakdown["total"]

    @property
    def available_margin(self) -> float:
        return max(0.0, self.net_liquidation_value - self.margin_used)
