"""SEBI / Zerodha-aligned option & futures margin calculator for paper trading (NFO / BFO / MCX).

MCX Devolvement Margin Rules (Zerodha):
- Applies to MCX NRML long option positions approaching expiry (MIS is exempt on expiry day).
- Schedule (trading days before expiry):
    * 2 days before expiry: 25% of underlying futures margin (ITM long options)
    * 1 day before expiry:  50% of underlying futures margin (ITM long options)
    * Expiry day (0 DTE):  100% of underlying futures margin (ITM long options)
                            50% of underlying futures margin (CTM long options: within 1% of underlying LTP)
- Short option positions already carry SPAN/SOMM coverage for futures devolvement (no extra charge).
- Offsetting devolved futures legs (e.g. ITM long CE + ITM short CE, or ITM long CE + short FUT) net off.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Optional

from .models import OrderAction, Position, ProductType

INDEX_UNDERLYINGS = frozenset({
    "NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX", "BANKEX", "NIFTYNXT50"
})

MCX_SHORT_RATES: dict[str, float] = {
    "CRUDEOILM": 0.30,
    "CRUDEOIL": 0.30,
    "NATGASMINI": 0.25,
    "NATURALGAS": 0.25,
    "SILVERMIC": 0.14,
    "SILVERM": 0.14,
    "SILVER": 0.14,
    "GOLDGUINEA": 0.10,
    "GOLDPETAL": 0.10,
    "GOLDTEN": 0.10,
    "GOLDM": 0.10,
    "GOLD": 0.10,
    "COPPER": 0.12,
    "ZINCMINI": 0.12,
    "ZINC": 0.12,
    "ALUMINI": 0.12,
    "ALUMINIUM": 0.12,
    "LEADMINI": 0.12,
    "LEAD": 0.12,
    "NICKEL": 0.15,
}

# Zerodha CTM threshold: strikes within 1% of underlying futures LTP on expiry day
MCX_CTM_PCT_BAND = 0.01

_OPT_RE = re.compile(
    r"^([A-Z]+?(?:50)?)"
    r"(\d{2}(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC|[1-9OND]\d{2}))"
    r"(\d+(?:\.\d+)?)(CE|PE)$"
)
_FUT_SUFFIX_RE = re.compile(r"\d{2}[A-Z0-9]*FUT$")


@dataclass(frozen=True)
class ParsedOption:
    underlying: str
    expiry_tag: str
    strike: float
    opt_type: str


def _mcx_rate_for_underlying(underlying: str) -> float:
    u = (underlying or "").strip().upper()
    for prefix in sorted(MCX_SHORT_RATES.keys(), key=len, reverse=True):
        if u.startswith(prefix):
            return MCX_SHORT_RATES[prefix]
    return 0.20


def parse_option_symbol(symbol: str) -> ParsedOption:
    s = (symbol or "").strip().upper()
    m = _OPT_RE.match(s)
    if m:
        return ParsedOption(
            underlying=m.group(1),
            expiry_tag=m.group(2),
            strike=float(m.group(3)),
            opt_type=m.group(4),
        )

    if s.endswith(("CE", "PE")):
        print(f"[margin] Warning: could not parse option symbol '{s}', treating as non-option fallback.")
    cleaned = _FUT_SUFFIX_RE.sub("", s)
    und = re.sub(r"\d.*$", "", cleaned) or cleaned or s
    return ParsedOption(underlying=und, expiry_tag="", strike=0.0, opt_type="")


def _is_mcx_contract(exchange: str, underlying: str) -> bool:
    if (exchange or "").strip().upper() == "MCX":
        return True
    u = (underlying or "").strip().upper()
    return any(u.startswith(p) for p in MCX_SHORT_RATES)


def _futures_margin(ref_price: float, qty: int, exchange: str, underlying: str) -> float:
    if ref_price <= 0 or qty <= 0:
        return 0.0
    if _is_mcx_contract(exchange, underlying):
        rate = _mcx_rate_for_underlying(underlying)
    elif underlying in INDEX_UNDERLYINGS:
        rate = 0.12
    else:
        rate = 0.18
    return ref_price * qty * rate


def _naked_option_short_margin(
    strike: float,
    ltp: float,
    qty: int,
    exchange: str,
    underlying: str,
) -> float:
    if qty <= 0:
        return 0.0
    ref_px = strike if strike > 0 else ltp
    if ref_px <= 0:
        return 0.0

    if _is_mcx_contract(exchange, underlying):
        rate = _mcx_rate_for_underlying(underlying)
        span_like = ref_px * qty * rate
        min_floor = ref_px * qty * (rate * 0.85) + max(0.0, ltp * qty * 0.5)
        return max(span_like, min_floor)

    rate = 0.15 if underlying in INDEX_UNDERLYINGS else 0.20
    base_margin = ref_px * qty * rate
    prem_buffer = max(0.0, ltp * qty * 0.25)
    return base_margin + prem_buffer


def _vertical_spread_margin(
    s_strike: float,
    l_strike: float,
    s_ltp: float,
    matched_qty: int,
    exchange: str,
    underlying: str,
) -> float:
    naked = _naked_option_short_margin(s_strike, s_ltp, matched_qty, exchange, underlying)
    spread_width = abs(s_strike - l_strike)

    if _is_mcx_contract(exchange, underlying):
        somm_floor = naked * 0.75
        capped_width = (spread_width * matched_qty) + (0.04 * max(s_strike, s_ltp) * matched_qty)
        return max(somm_floor, min(naked, capped_width))

    capped_width = (spread_width * matched_qty) + (0.02 * max(s_strike, s_ltp) * matched_qty)
    return min(naked, capped_width)


def _lookup_meta(
    symbol: str,
    exchange: str,
    instrument_meta: Optional[dict[str, dict]],
) -> dict:
    if not instrument_meta:
        return {}
    sym = (symbol or "").strip().upper()
    exch = (exchange or "").strip().upper()
    return instrument_meta.get(f"{exch}:{sym}") or instrument_meta.get(sym) or {}


def _parse_expiry_date(expiry_str: str) -> Optional[date]:
    s = (expiry_str or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def _trading_days_to_expiry(expiry_date: Optional[date], today: Optional[date] = None) -> Optional[int]:
    """Counts weekday trading days between today and expiry_date (0 = expiry day, 1 = 1 day before, etc.)."""
    if expiry_date is None:
        return None
    ref_day = today or date.today()
    if expiry_date < ref_day:
        return -1
    if expiry_date == ref_day:
        return 0
    days = 0
    cur = ref_day
    while cur < expiry_date:
        cur += timedelta(days=1)
        if cur.weekday() < 5:  # Mon-Fri
            days += 1
    return days


def _get_underlying_futures_price(
    symbol: str,
    exchange: str,
    parsed: ParsedOption,
    instrument_meta: Optional[dict[str, dict]],
    quotes: Optional[dict[str, Any]],
) -> tuple[str, float]:
    """Resolves the underlying MCX futures symbol and its best available price (live quote -> CSV last_price)."""
    meta = _lookup_meta(symbol, exchange, instrument_meta)
    fut_sym = meta.get("underlying_fut") or ""
    if not fut_sym and parsed.underlying and parsed.expiry_tag:
        fut_sym = f"{parsed.underlying}{parsed.expiry_tag}FUT"

    fut_px = 0.0
    if fut_sym and quotes:
        q = quotes.get(fut_sym)
        if q is not None:
            ltp = getattr(q, "ltp", 0.0) or 0.0
            if ltp > 0:
                fut_px = float(ltp)
            else:
                bid = getattr(q, "bid", 0.0) or 0.0
                ask = getattr(q, "ask", 0.0) or 0.0
                if bid > 0 and ask > 0:
                    fut_px = (bid + ask) / 2.0

    if fut_px <= 0 and fut_sym and instrument_meta:
        f_meta = _lookup_meta(fut_sym, "MCX", instrument_meta)
        lp = float(f_meta.get("last_price") or 0.0)
        if lp > 0:
            fut_px = lp

    # Fallback: synthetic forward from live option quotes if same-strike CE & PE are both quoted
    if fut_px <= 0 and quotes and parsed.opt_type in ("CE", "PE") and parsed.strike > 0:
        opp_type = "PE" if parsed.opt_type == "CE" else "CE"
        opp_sym = symbol[:-2] + opp_type
        q_self = quotes.get(symbol)
        q_opp = quotes.get(opp_sym)
        if q_self and q_opp and getattr(q_self, "ltp", 0) > 0 and getattr(q_opp, "ltp", 0) > 0:
            c_px = q_self.ltp if parsed.opt_type == "CE" else q_opp.ltp
            p_px = q_opp.ltp if parsed.opt_type == "CE" else q_self.ltp
            fut_px = max(0.0, parsed.strike + c_px - p_px)

    return fut_sym, fut_px


def _classify_mcx_moneyness(opt_type: str, strike: float, fut_px: float) -> str:
    """Returns 'ITM', 'CTM' (within 1% of underlying LTP), or 'OTM'."""
    if fut_px <= 0 or strike <= 0 or opt_type not in ("CE", "PE"):
        return ""
    if opt_type == "CE" and fut_px > strike:
        return "ITM"
    if opt_type == "PE" and fut_px < strike:
        return "ITM"
    if abs(strike - fut_px) / fut_px <= MCX_CTM_PCT_BAND:
        return "CTM"
    return "OTM"


def _devolvement_rate(dte: Optional[int], moneyness: str) -> float:
    """Returns Zerodha MCX devolvement margin multiplier of full futures margin (0.0 to 1.0)."""
    if dte is None or dte < 0 or dte > 2:
        return 0.0
    if moneyness == "ITM":
        if dte == 0:
            return 1.00
        if dte == 1:
            return 0.50
        if dte == 2:
            return 0.25
    elif moneyness == "CTM" and dte == 0:
        return 0.50
    return 0.0


def get_mcx_devolvement_info(
    symbol: str,
    exchange: str,
    product: ProductType,
    qty: int,
    instrument_meta: Optional[dict[str, dict]] = None,
    quotes: Optional[dict[str, Any]] = None,
    today: Optional[date] = None,
) -> dict[str, Any]:
    """Returns detailed MCX devolvement status and standalone devolvement margin for an option leg."""
    parsed = parse_option_symbol(symbol)
    base = {
        "applies": False,
        "moneyness": "",
        "dte": None,
        "rate": 0.0,
        "fut_symbol": "",
        "fut_ltp": 0.0,
        "devolvement_margin": 0.0,
    }
    if not parsed.opt_type or not _is_mcx_contract(exchange, parsed.underlying):
        return base
    # Zerodha rule: fresh MIS positions on expiry day do NOT attract devolvement margin
    if product != ProductType.NRML:
        return base

    meta = _lookup_meta(symbol, exchange, instrument_meta)
    exp_date = _parse_expiry_date(meta.get("expiry", ""))
    dte = _trading_days_to_expiry(exp_date, today=today)
    fut_sym, fut_px = _get_underlying_futures_price(symbol, exchange, parsed, instrument_meta, quotes)
    moneyness = _classify_mcx_moneyness(parsed.opt_type, parsed.strike, fut_px)
    rate = _devolvement_rate(dte, moneyness)

    base.update({
        "moneyness": moneyness,
        "dte": dte,
        "rate": rate,
        "fut_symbol": fut_sym,
        "fut_ltp": round(fut_px, 2),
    })
    if rate > 0 and qty > 0 and fut_px > 0:
        full_fut_margin = _futures_margin(fut_px, qty, "MCX", parsed.underlying)
        base["applies"] = True
        base["devolvement_margin"] = round(full_fut_margin * rate, 2)
    return base


def _calculate_mcx_devolvement_margin(
    positions: dict[str, Position],
    instrument_meta: Optional[dict[str, dict]] = None,
    quotes: Optional[dict[str, Any]] = None,
    today: Optional[date] = None,
) -> float:
    """
    Computes total MCX NRML devolvement margin across the portfolio,
    accounting for futures/ITM-short netting per underlying futures contract.
    """
    if not instrument_meta and not quotes:
        return 0.0

    # Per target futures symbol: track offsetting futures/ITM-short supply by direction (+1 long fut, -1 short fut)
    # Direction of devolved futures:
    #   CE long -> +1, PE long -> -1, CE short -> -1, PE short -> +1, FUT long -> +1, FUT short -> -1
    offset_supply: dict[str, dict[int, int]] = {}
    # Pending NRML long option devolvement demands: (target_fut_key, dev_dir, qty, rate, fut_px, underlying)
    long_demands: list[tuple[str, int, int, float, float, str]] = []

    for pos in positions.values():
        if pos.net_qty == 0:
            continue
        parsed = parse_option_symbol(pos.symbol)
        if not _is_mcx_contract(pos.exchange, parsed.underlying):
            continue

        if not parsed.opt_type:
            # Existing MCX futures position can net off opposite-direction option devolvement
            fut_key = pos.symbol.strip().upper()
            fut_dir = 1 if pos.net_qty > 0 else -1
            offset_supply.setdefault(fut_key, {1: 0, -1: 0})
            offset_supply[fut_key][fut_dir] += abs(pos.net_qty)
            continue

        meta = _lookup_meta(pos.symbol, pos.exchange, instrument_meta)
        exp_date = _parse_expiry_date(meta.get("expiry", ""))
        dte = _trading_days_to_expiry(exp_date, today=today)
        if dte is None or dte < 0 or dte > 2:
            continue

        fut_sym, fut_px = _get_underlying_futures_price(pos.symbol, pos.exchange, parsed, instrument_meta, quotes)
        if fut_px <= 0:
            continue

        moneyness = _classify_mcx_moneyness(parsed.opt_type, parsed.strike, fut_px)
        target_key = (fut_sym or f"{parsed.underlying}{parsed.expiry_tag}FUT").upper()

        if pos.net_qty < 0:
            # Short ITM option devolves into opposite futures direction (CE short -> -1, PE short -> +1)
            # Only ITM short options devolve (OTM expire worthless)
            if moneyness == "ITM":
                short_dev_dir = -1 if parsed.opt_type == "CE" else 1
                offset_supply.setdefault(target_key, {1: 0, -1: 0})
                offset_supply[target_key][short_dev_dir] += abs(pos.net_qty)
        elif pos.net_qty > 0 and pos.product == ProductType.NRML:
            rate = _devolvement_rate(dte, moneyness)
            if rate > 0:
                long_dev_dir = 1 if parsed.opt_type == "CE" else -1
                long_demands.append((target_key, long_dev_dir, pos.net_qty, rate, fut_px, parsed.underlying))

    # Apply highest-rate demands first so netting uses offsets efficiently
    long_demands.sort(key=lambda x: x[3], reverse=True)
    dev_total = 0.0
    for target_key, dev_dir, qty, rate, fut_px, underlying in long_demands:
        opp_dir = -dev_dir
        avail_offset = offset_supply.get(target_key, {}).get(opp_dir, 0)
        netted = min(qty, avail_offset)
        if netted > 0:
            offset_supply[target_key][opp_dir] -= netted
        remaining_qty = qty - netted
        if remaining_qty > 0:
            full_fut_margin = _futures_margin(fut_px, remaining_qty, "MCX", underlying)
            dev_total += full_fut_margin * rate

    return dev_total


def calculate_portfolio_margin(
    positions: dict[str, Position],
    instrument_meta: Optional[dict[str, dict]] = None,
    quotes: Optional[dict[str, Any]] = None,
    today: Optional[date] = None,
) -> dict[str, float]:
    """Computes total margin used, buying premium, selling margin, MCX devolvement margin, and hedge benefit."""
    buy_premium = 0.0
    sell_margin = 0.0
    hedge_benefit = 0.0

    opt_groups: dict[tuple[str, str, str], list[tuple[Position, ParsedOption]]] = {}
    naked_by_pair: dict[tuple[str, str], dict[str, float]] = {}

    for pos in positions.values():
        if pos.net_qty == 0:
            continue
        parsed = parse_option_symbol(pos.symbol)

        if pos.net_qty > 0:
            px = pos.avg_buy_price if pos.avg_buy_price > 0 else pos.current_ltp
            if parsed.opt_type:
                buy_premium += max(0.0, px) * pos.net_qty
                opt_groups.setdefault((parsed.underlying, parsed.expiry_tag, parsed.opt_type), []).append((pos, parsed))
            else:
                fut_px = pos.current_ltp if pos.current_ltp > 0 else pos.avg_buy_price
                sell_margin += _futures_margin(fut_px, pos.net_qty, pos.exchange, parsed.underlying)
        else:
            short_qty = abs(pos.net_qty)
            if parsed.opt_type:
                opt_groups.setdefault((parsed.underlying, parsed.expiry_tag, parsed.opt_type), []).append((pos, parsed))
            else:
                fut_px = pos.current_ltp if pos.current_ltp > 0 else pos.avg_sell_price
                sell_margin += _futures_margin(fut_px, short_qty, pos.exchange, parsed.underlying)

    for (und, exp, opt_type), items in opt_groups.items():
        longs = [(p, po, p.net_qty) for p, po in items if p.net_qty > 0]
        shorts = [(p, po, abs(p.net_qty)) for p, po in items if p.net_qty < 0]
        if not shorts:
            continue

        l_rem = [[p, po, q] for p, po, q in longs]
        for s_pos, s_po, s_qty in shorts:
            ltp = s_pos.current_ltp if s_pos.current_ltp > 0 else s_pos.avg_sell_price
            rem_s = s_qty
            leg_margin = 0.0

            for l_entry in l_rem:
                if rem_s <= 0:
                    break
                if l_entry[2] <= 0:
                    continue
                matched = min(rem_s, l_entry[2])
                l_entry[2] -= matched
                rem_s -= matched

                naked_part = _naked_option_short_margin(s_po.strike, ltp, matched, s_pos.exchange, und)
                spread_part = _vertical_spread_margin(
                    s_po.strike, l_entry[1].strike, ltp, matched, s_pos.exchange, und
                )
                hedge_benefit += max(0.0, naked_part - spread_part)
                leg_margin += spread_part

            if rem_s > 0:
                rem_naked = _naked_option_short_margin(s_po.strike, ltp, rem_s, s_pos.exchange, und)
                leg_margin += rem_naked
                if not _is_mcx_contract(s_pos.exchange, und):
                    naked_by_pair.setdefault((und, exp), {}).setdefault(opt_type, 0.0)
                    naked_by_pair[(und, exp)][opt_type] += rem_naked

            sell_margin += leg_margin

    for pair_key, sides in naked_by_pair.items():
        ce_m = sides.get("CE", 0.0)
        pe_m = sides.get("PE", 0.0)
        if ce_m > 0 and pe_m > 0:
            benefit = min(ce_m, pe_m) * 0.20
            sell_margin -= benefit
            hedge_benefit += benefit

    devolvement_margin = _calculate_mcx_devolvement_margin(
        positions, instrument_meta=instrument_meta, quotes=quotes, today=today
    )

    total = max(0.0, buy_premium + sell_margin + devolvement_margin)
    return {
        "total": round(total, 2),
        "buy_premium": round(buy_premium, 2),
        "sell_margin": round(max(0.0, sell_margin), 2),
        "devolvement_margin": round(max(0.0, devolvement_margin), 2),
        "hedge_benefit": round(hedge_benefit, 2),
    }


def simulate_order_margin_delta(
    positions: dict[str, Position],
    symbol: str,
    exchange: str,
    action: OrderAction,
    qty: int,
    est_price: float,
    product: ProductType = ProductType.MIS,
    instrument_meta: Optional[dict[str, dict]] = None,
    quotes: Optional[dict[str, Any]] = None,
    today: Optional[date] = None,
) -> tuple[float, float]:
    """Returns (additional_margin_required, new_total_margin) if the order fills."""
    before = calculate_portfolio_margin(
        positions, instrument_meta=instrument_meta, quotes=quotes, today=today
    )["total"]
    sim: dict[str, Position] = {}
    for k, p in positions.items():
        sim[k] = Position(
            symbol=p.symbol,
            exchange=p.exchange,
            product=p.product,
            lot_size=p.lot_size,
            buy_qty=p.buy_qty,
            buy_value=p.buy_value,
            avg_buy_price=p.avg_buy_price,
            sell_qty=p.sell_qty,
            sell_value=p.sell_value,
            avg_sell_price=p.avg_sell_price,
            net_qty=p.net_qty,
            current_ltp=p.current_ltp,
            current_bid=p.current_bid,
            current_ask=p.current_ask,
        )

    key = f"{symbol}_{product.value}"
    pos = sim.get(key)
    if pos is None:
        pos = Position(
            symbol=symbol,
            exchange=exchange,
            product=product,
            lot_size=1,
            current_ltp=est_price,
            avg_buy_price=est_price if action == OrderAction.BUY else 0.0,
            avg_sell_price=est_price if action == OrderAction.SELL else 0.0,
        )
        sim[key] = pos

    if action == OrderAction.BUY:
        prev_buy_qty = max(0, pos.net_qty)
        pos.buy_qty += qty
        pos.buy_value += est_price * qty
        pos.net_qty += qty
        if pos.net_qty > 0:
            total_cost = (pos.avg_buy_price * prev_buy_qty) + (est_price * qty)
            pos.avg_buy_price = total_cost / pos.net_qty
    else:
        prev_sell_qty = max(0, -pos.net_qty)
        pos.sell_qty += qty
        pos.sell_value += est_price * qty
        pos.net_qty -= qty
        if pos.net_qty < 0:
            total_credit = (pos.avg_sell_price * prev_sell_qty) + (est_price * qty)
            pos.avg_sell_price = total_credit / abs(pos.net_qty)

    if pos.current_ltp <= 0:
        pos.current_ltp = est_price

    after = calculate_portfolio_margin(
        sim, instrument_meta=instrument_meta, quotes=quotes, today=today
    )["total"]
    return round(max(0.0, after - before), 2), after
