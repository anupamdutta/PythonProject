"""
Order Entry Panel with Level-2 Bid/Ask Execution Display, Live Portfolio Margin Preview,
SL/SL-M Support, Attached Protective SL, and native Dark / Soft Fog-Grey Light theme awareness.
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QRadioButton, QButtonGroup,
    QSpinBox, QDoubleSpinBox, QComboBox, QPushButton, QFrame, QCheckBox, QMessageBox
)
from PyQt6.QtCore import pyqtSignal
from engine.models import OrderAction, OrderType, ProductType, resolve_lot_size
from engine.margin import simulate_order_margin_delta, parse_option_symbol, get_mcx_devolvement_info
from .styles import FONT_STACK


class OrderPanel(QWidget):
    order_requested = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.engine = None
        self.theme_mode: str = "dark"
        self.current_symbol: str = "CRUDEOIL26NOV9150PE"
        self.current_exchange: str = "MCX"
        self.current_lot_size: int = 100
        self.current_ltp: float = 0.0
        self.current_bid: float = 0.0
        self.current_ask: float = 0.0
        self._init_ui()

    def set_engine(self, engine):
        """Binds PaperTradingEngine so the panel computes live portfolio-aware margin requirements."""
        self.engine = engine
        self._recalculate_estimate()

    def refresh_margin_estimate(self):
        """Refreshes margin preview whenever portfolio positions or available margin change."""
        self._recalculate_estimate()

    def _palette(self) -> dict[str, str]:
        if self.theme_mode == "light":
            return {
                "primary": "#0f172a",
                "secondary": "#334155",
                "muted": "#475569",
                "green": "#046c3b",
                "red": "#b91c1c",
                "ask": "#b91c1c",
                "bid": "#0369a1",
                "amber": "#92400e",
                "purple": "#6b21a8",
                "badge_bg": "#cbd5e1",
            }
        return {
            "primary": "#f5f7fa",
            "secondary": "#9aa5bd",
            "muted": "#8b96ad",
            "green": "#00e676",
            "red": "#ff5252",
            "ask": "#ff8a80",
            "bid": "#4fc3f7",
            "amber": "#ffb74d",
            "purple": "#ce93d8",
            "badge_bg": "#10131b",
        }

    def set_theme(self, mode: str):
        """Updates all OrderPanel labels and accents cleanly for Dark or Light mode."""
        self.theme_mode = "light" if mode in ("light", "slate") else "dark"
        self._apply_panel_colors()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(6)

        info_frame = QFrame()
        info_frame.setObjectName("MetricCard")
        info_vbox = QVBoxLayout(info_frame)
        info_vbox.setContentsMargins(8, 5, 8, 5)
        info_vbox.setSpacing(2)

        r1_layout = QHBoxLayout()
        self.symbol_label = QLabel(self.current_symbol)
        self.exch_badge = QLabel(self.current_exchange)

        r1_layout.addWidget(self.symbol_label)
        r1_layout.addSpacing(6)
        r1_layout.addWidget(self.exch_badge)
        r1_layout.addStretch()
        info_vbox.addLayout(r1_layout)

        r2_layout = QHBoxLayout()
        self.bid_lbl = QLabel("Bid: --")
        self.ask_lbl = QLabel("Ask: --")
        self.ltp_label = QLabel("LTP: --")

        r2_layout.addWidget(self.bid_lbl)
        r2_layout.addSpacing(8)
        r2_layout.addWidget(self.ask_lbl)
        r2_layout.addSpacing(8)
        r2_layout.addWidget(self.ltp_label)
        r2_layout.addStretch()
        info_vbox.addLayout(r2_layout)

        layout.addWidget(info_frame)

        action_layout = QHBoxLayout()
        self.buy_radio = QRadioButton("Buy")
        self.buy_radio.setChecked(True)
        self.sell_radio = QRadioButton("Sell")

        self.action_group = QButtonGroup(self)
        self.action_group.addButton(self.buy_radio)
        self.action_group.addButton(self.sell_radio)
        self.action_group.buttonClicked.connect(self._update_submit_button_style)

        action_layout.addWidget(self.buy_radio)
        action_layout.addWidget(self.sell_radio)
        action_layout.addStretch()
        layout.addLayout(action_layout)

        qty_layout = QHBoxLayout()
        self.lots_label = QLabel("Lots:")
        self.lots_spin = QSpinBox()
        self.lots_spin.setRange(1, 1000)
        self.lots_spin.setValue(1)
        self.lots_spin.setFixedWidth(72)
        self.lots_spin.valueChanged.connect(self._recalculate_estimate)

        self.qty_summary = QLabel(f"Qty: {self.current_lot_size} (1 x {self.current_lot_size})")

        qty_layout.addWidget(self.lots_label)
        qty_layout.addWidget(self.lots_spin)
        qty_layout.addWidget(self.qty_summary)
        qty_layout.addStretch()
        layout.addLayout(qty_layout)

        type_layout = QHBoxLayout()
        self.prod_label = QLabel("Prod:")
        self.product_combo = QComboBox()
        self.product_combo.addItems(["NRML (Carryforward)", "MIS (Intraday)"])
        self.product_combo.currentIndexChanged.connect(self._recalculate_estimate)

        self.ord_label = QLabel("Type:")
        self.order_type_combo = QComboBox()
        self.order_type_combo.addItems(["MARKET", "LIMIT", "SL-M", "SL"])
        self.order_type_combo.currentIndexChanged.connect(self._on_type_changed)

        type_layout.addWidget(self.prod_label)
        type_layout.addWidget(self.product_combo)
        type_layout.addSpacing(8)
        type_layout.addWidget(self.ord_label)
        type_layout.addWidget(self.order_type_combo)
        type_layout.addStretch()
        layout.addLayout(type_layout)

        price_trig_layout = QHBoxLayout()
        self.price_label = QLabel("Limit (₹):")
        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.05, 1000000.0)
        self.price_spin.setSingleStep(0.05)
        self.price_spin.setValue(0.05)
        self.price_spin.setDecimals(2)
        self.price_spin.setEnabled(False)
        self.price_spin.valueChanged.connect(self._recalculate_estimate)

        self.trig_label = QLabel("Trigger (₹):")
        self.trigger_spin = QDoubleSpinBox()
        self.trigger_spin.setRange(0.05, 1000000.0)
        self.trigger_spin.setSingleStep(0.05)
        self.trigger_spin.setValue(0.05)
        self.trigger_spin.setDecimals(2)
        self.trigger_spin.setEnabled(False)
        self.trigger_spin.valueChanged.connect(self._recalculate_estimate)

        price_trig_layout.addWidget(self.price_label)
        price_trig_layout.addWidget(self.price_spin)
        price_trig_layout.addSpacing(6)
        price_trig_layout.addWidget(self.trig_label)
        price_trig_layout.addWidget(self.trigger_spin)
        layout.addLayout(price_trig_layout)

        attach_sl_layout = QHBoxLayout()
        self.attach_sl_chk = QCheckBox("Attach SL-M (₹):")
        self.attach_sl_chk.setToolTip("Automatically places a protective SL-M exit order once this entry fills")
        self.attach_sl_chk.toggled.connect(self._on_attach_sl_toggled)

        self.attach_sl_spin = QDoubleSpinBox()
        self.attach_sl_spin.setRange(0.05, 1000000.0)
        self.attach_sl_spin.setSingleStep(0.05)
        self.attach_sl_spin.setValue(0.05)
        self.attach_sl_spin.setDecimals(2)
        self.attach_sl_spin.setEnabled(False)

        attach_sl_layout.addWidget(self.attach_sl_chk)
        attach_sl_layout.addWidget(self.attach_sl_spin)
        layout.addLayout(attach_sl_layout)

        # Row 1: Execution note & Premium/Notional Value
        calc_box = QHBoxLayout()
        self.exec_note = QLabel("Execution at Best Ask")
        self.estimate_label = QLabel("Prem: ₹0.00")

        calc_box.addWidget(self.exec_note)
        calc_box.addStretch()
        calc_box.addWidget(self.estimate_label)
        layout.addLayout(calc_box)

        # Row 2: Live Margin Required + Status Tag (Naked / Hedged / Exit / Low Margin)
        margin_frame = QFrame()
        margin_frame.setObjectName("MetricCard")
        margin_row = QHBoxLayout(margin_frame)
        margin_row.setContentsMargins(8, 4, 8, 4)
        margin_row.setSpacing(6)

        self.margin_req_label = QLabel("Margin Req: ₹0.00")
        self.margin_tag_label = QLabel("")

        margin_row.addWidget(self.margin_req_label)
        margin_row.addStretch()
        margin_row.addWidget(self.margin_tag_label)
        layout.addWidget(margin_frame)

        self.submit_btn = QPushButton("BUY")
        self.submit_btn.setObjectName("BuyBtn")
        self.submit_btn.setFixedHeight(36)
        self.submit_btn.clicked.connect(self._on_submit_order)
        layout.addWidget(self.submit_btn)

        self._apply_panel_colors()
        self._recalculate_estimate()

    def _apply_panel_colors(self):
        pal = self._palette()
        self.symbol_label.setStyleSheet(
            f"font-weight: 800; font-size: 12px; color: {pal['primary']}; font-family: {FONT_STACK};"
        )
        self._style_exchange_badge(self.current_exchange)
        self.bid_lbl.setStyleSheet(
            f"font-weight: 700; font-size: 11px; color: {pal['bid']}; font-family: {FONT_STACK};"
        )
        self.ask_lbl.setStyleSheet(
            f"font-weight: 700; font-size: 11px; color: {pal['ask']}; font-family: {FONT_STACK};"
        )
        self.ltp_label.setStyleSheet(
            f"font-weight: 800; font-size: 11px; color: {pal['green']}; font-family: {FONT_STACK};"
        )
        self.buy_radio.setStyleSheet(f"font-weight: 800; color: {pal['green']}; font-size: 12px;")
        self.sell_radio.setStyleSheet(f"font-weight: 800; color: {pal['red']}; font-size: 12px;")

        lbl_css = f"color: {pal['secondary']}; font-weight: 700; font-size: 11px; font-family: {FONT_STACK};"
        self.lots_label.setStyleSheet(lbl_css)
        self.prod_label.setStyleSheet(lbl_css)
        self.ord_label.setStyleSheet(lbl_css)
        self.price_label.setStyleSheet(lbl_css)

        self.qty_summary.setStyleSheet(
            f"color: {pal['muted']}; font-size: 11px; font-weight: 700; font-family: {FONT_STACK};"
        )
        self.trig_label.setStyleSheet(
            f"color: {pal['amber']}; font-weight: 700; font-size: 11px; font-family: {FONT_STACK};"
        )
        self.attach_sl_chk.setStyleSheet(
            f"color: {pal['amber']}; font-weight: 700; font-size: 11px; font-family: {FONT_STACK};"
        )
        self.estimate_label.setStyleSheet(
            f"color: {pal['secondary']}; font-size: 10px; font-weight: 700; font-family: {FONT_STACK};"
        )
        self._update_submit_button_style()

    def _style_exchange_badge(self, exchange: str):
        pal = self._palette()
        ex = (exchange or "").upper()
        color = pal["amber"] if ex == "MCX" else (pal["purple"] if ex == "BFO" else pal["bid"])
        self.exch_badge.setStyleSheet(
            f"color: {color}; font-weight: 800; font-size: 10px; background: {pal['badge_bg']}; "
            f"padding: 2px 6px; border-radius: 3px; font-family: {FONT_STACK};"
        )

    def set_active_symbol(self, symbol: str, exchange: str, lot_size: int, ltp: float):
        changed_symbol = (symbol != self.current_symbol)
        self.current_symbol = symbol
        self.current_exchange = exchange
        self.current_lot_size = resolve_lot_size(symbol, exchange, lot_size)
        self.current_ltp = ltp if ltp and ltp > 0 else 0.0

        if changed_symbol:
            self.current_bid = 0.0
            self.current_ask = 0.0
            self.bid_lbl.setText("Bid: --")
            self.ask_lbl.setText("Ask: --")
            self.attach_sl_chk.setChecked(False)

        self.symbol_label.setText(symbol)
        self.exch_badge.setText(exchange)
        self._style_exchange_badge(exchange)
        self.ltp_label.setText(f"LTP: ₹{self.current_ltp:.2f}" if self.current_ltp > 0 else "LTP: --")

        if self.current_ltp > 0:
            if not self.price_spin.isEnabled() or changed_symbol:
                self.price_spin.setValue(self.current_ltp)
            if not self.trigger_spin.isEnabled() or changed_symbol:
                self.trigger_spin.setValue(self.current_ltp)
            if not self.attach_sl_chk.isChecked():
                self._prefill_attach_sl()

        self._recalculate_estimate()

    def update_quote(self, quote):
        if quote.symbol == self.current_symbol:
            self.current_ltp = quote.ltp
            self.current_bid = quote.bid
            self.current_ask = quote.ask
            if quote.lot_size and quote.lot_size > 0:
                self.current_lot_size = resolve_lot_size(quote.symbol, quote.exchange, quote.lot_size)

            self.ltp_label.setText(f"LTP: ₹{quote.ltp:.2f}" if quote.ltp > 0 else "LTP: --")
            if quote.bid > 0:
                self.bid_lbl.setText(f"Bid: ₹{quote.bid:.2f}")
            if quote.ask > 0:
                self.ask_lbl.setText(f"Ask: ₹{quote.ask:.2f}")

            if quote.ltp > 0:
                if not self.price_spin.isEnabled():
                    self.price_spin.setValue(quote.ltp)
                if not self.trigger_spin.isEnabled():
                    self.trigger_spin.setValue(quote.ltp)
                if not self.attach_sl_chk.isChecked():
                    self._prefill_attach_sl()
            self._recalculate_estimate()

    def _prefill_attach_sl(self):
        if self.current_ltp <= 0:
            return
        mult = 0.90 if self.buy_radio.isChecked() else 1.10
        suggested = max(0.05, round(self.current_ltp * mult * 20.0) / 20.0)
        self.attach_sl_spin.setValue(suggested)

    def _on_attach_sl_toggled(self, checked: bool):
        otype = self.order_type_combo.currentText()
        can_attach = otype in ("MARKET", "LIMIT")
        self.attach_sl_spin.setEnabled(checked and can_attach)
        if checked and self.current_ltp > 0:
            self._prefill_attach_sl()

    def _on_type_changed(self, idx):
        otype = self.order_type_combo.currentText()
        need_limit = otype in ("LIMIT", "SL")
        need_trig = otype in ("SL-M", "SL")
        can_attach = otype in ("MARKET", "LIMIT")

        self.price_spin.setEnabled(need_limit)
        self.trigger_spin.setEnabled(need_trig)
        self.attach_sl_chk.setEnabled(can_attach)
        if not can_attach:
            self.attach_sl_chk.setChecked(False)
        self.attach_sl_spin.setEnabled(can_attach and self.attach_sl_chk.isChecked())

        if self.current_ltp > 0:
            if not need_limit:
                self.price_spin.setValue(self.current_ltp)
            if not need_trig:
                self.trigger_spin.setValue(self.current_ltp)

        self._update_submit_button_style()

    def _update_submit_button_style(self):
        pal = self._palette()
        otype = self.order_type_combo.currentText()
        is_buy = self.buy_radio.isChecked()

        if is_buy:
            btn_txt = "BUY" if otype in ("MARKET", "LIMIT") else f"BUY {otype}"
            self.submit_btn.setText(btn_txt)
            self.submit_btn.setObjectName("BuyBtn")
            if otype == "MARKET":
                self.exec_note.setText("Execution at Best Ask")
                note_color = pal["ask"]
            elif otype == "LIMIT":
                self.exec_note.setText("Fills at Limit or lower")
                note_color = pal["bid"]
            elif otype == "SL-M":
                self.exec_note.setText("Triggers >= Trigger → Market Buy")
                note_color = pal["amber"]
            else:
                self.exec_note.setText("Triggers >= Trigger → Limit Buy")
                note_color = pal["amber"]
        else:
            btn_txt = "SELL" if otype in ("MARKET", "LIMIT") else f"SELL {otype}"
            self.submit_btn.setText(btn_txt)
            self.submit_btn.setObjectName("SellBtn")
            if otype == "MARKET":
                self.exec_note.setText("Execution at Best Bid")
                note_color = pal["bid"]
            elif otype == "LIMIT":
                self.exec_note.setText("Fills at Limit or higher")
                note_color = pal["ask"]
            elif otype == "SL-M":
                self.exec_note.setText("Triggers <= Trigger → Market Sell")
                note_color = pal["amber"]
            else:
                self.exec_note.setText("Triggers <= Trigger → Limit Sell")
                note_color = pal["amber"]

        self.exec_note.setStyleSheet(
            f"color: {note_color}; font-size: 10px; font-weight: 600; font-style: italic; font-family: {FONT_STACK};"
        )

        if not self.attach_sl_chk.isChecked():
            self._prefill_attach_sl()

        self.submit_btn.style().unpolish(self.submit_btn)
        self.submit_btn.style().polish(self.submit_btn)
        self._recalculate_estimate()

    def _recalculate_estimate(self):
        pal = self._palette()
        lots = self.lots_spin.value()
        lot_size = resolve_lot_size(self.current_symbol, self.current_exchange, self.current_lot_size)
        self.current_lot_size = lot_size
        total_qty = lots * lot_size
        self.qty_summary.setText(f"Qty: {total_qty} ({lots} x {lot_size})")

        is_buy = self.buy_radio.isChecked()
        action = OrderAction.BUY if is_buy else OrderAction.SELL
        product = ProductType.MIS if "MIS" in self.product_combo.currentText() else ProductType.NRML

        otype = self.order_type_combo.currentText()
        if otype in ("LIMIT", "SL"):
            price = self.price_spin.value()
        elif otype == "SL-M":
            price = self.trigger_spin.value()
        else:
            if is_buy:
                price = self.current_ask if self.current_ask > 0 else self.current_ltp
            else:
                price = self.current_bid if self.current_bid > 0 else self.current_ltp

        parsed = parse_option_symbol(self.current_symbol)
        is_option = bool(parsed.opt_type)
        approx_val = total_qty * price
        val_prefix = "Prem" if is_option else "Notional"
        self.estimate_label.setText(f"{val_prefix}: ₹{approx_val:,.2f}")

        # Portfolio-aware incremental margin requirement via engine.margin (includes MCX devolvement)
        positions = self.engine.positions if self.engine is not None else {}
        inst_meta = self.engine.instrument_meta if self.engine is not None else None
        quotes = self.engine.quotes if self.engine is not None else None
        avail = self.engine.available_margin if self.engine is not None else None
        req_margin, _ = simulate_order_margin_delta(
            positions,
            self.current_symbol,
            self.current_exchange,
            action,
            total_qty,
            price,
            product,
            instrument_meta=inst_meta,
            quotes=quotes,
        )
        dev_info = get_mcx_devolvement_info(
            self.current_symbol,
            self.current_exchange,
            product,
            total_qty,
            instrument_meta=inst_meta,
            quotes=quotes,
        ) if (action == OrderAction.BUY and is_option) else {"applies": False}

        # Determine context tag (Exit / Hedged / Naked Short / Buy Prem / Low Margin)
        pos_key = f"{self.current_symbol}_{product.value}"
        cur_pos = positions.get(pos_key)
        is_closing_same_leg = bool(
            cur_pos is not None and (
                (cur_pos.net_qty > 0 and action == OrderAction.SELL and total_qty <= cur_pos.net_qty)
                or (cur_pos.net_qty < 0 and action == OrderAction.BUY and total_qty <= abs(cur_pos.net_qty))
            )
        )

        insufficient = (avail is not None and req_margin > avail + 1e-6)
        if insufficient:
            tag_text = "LOW MARGIN"
            margin_color = pal["red"]
            tag_color = pal["red"]
            dev_note = ""
            if dev_info.get("applies"):
                pct = int(round(dev_info["rate"] * 100))
                dev_note = (
                    f" | Includes {dev_info['moneyness']} MCX Devolvement ({pct}%): "
                    f"₹{dev_info['devolvement_margin']:,.2f}"
                )
            self.margin_req_label.setToolTip(
                f"Additional margin needed: ₹{req_margin:,.2f} | Available: ₹{avail:,.2f}{dev_note}"
            )
        elif req_margin <= 0.0:
            tag_text = "EXIT / RELEASE" if is_closing_same_leg else "₹0 ADDL"
            margin_color = pal["green"]
            tag_color = pal["green"]
            self.margin_req_label.setToolTip("Reduces or exits an existing position without adding margin")
        elif is_closing_same_leg and req_margin > 0.0:
            tag_text = "UNHEDGES SHORT"
            margin_color = pal["amber"]
            tag_color = pal["amber"]
            self.margin_req_label.setToolTip("Exiting this long leg removes hedge cover from an open short leg")
        elif action == OrderAction.SELL and is_option:
            standalone, _ = simulate_order_margin_delta(
                {}, self.current_symbol, self.current_exchange, action, total_qty, price, product
            )
            if req_margin + 1.0 < standalone:
                tag_text = "HEDGED"
                margin_color = pal["bid"]
                tag_color = pal["green"]
                self.margin_req_label.setToolTip(
                    f"Hedged spread margin (standalone naked: ₹{standalone:,.2f})"
                )
            else:
                tag_text = "NAKED SHORT"
                margin_color = pal["primary"]
                tag_color = pal["amber"]
                self.margin_req_label.setToolTip("Uncovered option sell margin requirement")
        elif not is_option:
            tag_text = "FUT MARGIN"
            margin_color = pal["primary"]
            tag_color = pal["bid"]
            self.margin_req_label.setToolTip("Futures initial margin requirement")
        elif dev_info.get("applies"):
            pct = int(round(dev_info["rate"] * 100))
            m_tag = dev_info.get("moneyness", "ITM")
            dte_v = dev_info.get("dte", 0)
            fut_s = dev_info.get("fut_symbol", "FUT")
            fut_p = dev_info.get("fut_ltp", 0.0)
            dev_m = dev_info.get("devolvement_margin", 0.0)
            tag_text = f"{m_tag} DEVOLVE {pct}%"
            margin_color = pal["amber"]
            tag_color = pal["amber"]
            self.margin_req_label.setToolTip(
                f"MCX NRML Devolvement ({dte_v} DTE, {fut_s} @ ₹{fut_p:,.2f}): "
                f"Prem ₹{approx_val:,.2f} + Devolvement ₹{dev_m:,.2f} (switch to MIS to avoid delivery margin)"
            )
        else:
            tag_text = "BUY PREM"
            margin_color = pal["primary"]
            tag_color = pal["muted"]
            self.margin_req_label.setToolTip("Upfront option buying premium")

        self.margin_req_label.setText(f"Margin Req: ₹{req_margin:,.2f}")
        self.margin_req_label.setStyleSheet(
            f"color: {margin_color}; font-size: 11px; font-weight: 800; font-family: {FONT_STACK};"
        )
        self.margin_tag_label.setText(tag_text)
        self.margin_tag_label.setStyleSheet(
            f"color: {tag_color}; font-size: 10px; font-weight: 800; font-family: {FONT_STACK};"
        )

    def _on_submit_order(self):
        action = OrderAction.BUY if self.buy_radio.isChecked() else OrderAction.SELL
        otype_str = self.order_type_combo.currentText()
        otype_map = {
            "MARKET": OrderType.MARKET,
            "LIMIT": OrderType.LIMIT,
            "SL-M": OrderType.SL_M,
            "SL": OrderType.SL,
        }
        order_type = otype_map.get(otype_str, OrderType.MARKET)
        product = ProductType.MIS if "MIS" in self.product_combo.currentText() else ProductType.NRML
        lots = self.lots_spin.value()
        lot_size = resolve_lot_size(self.current_symbol, self.current_exchange, self.current_lot_size)

        price = self.price_spin.value() if order_type in (OrderType.LIMIT, OrderType.SL) else 0.0
        trigger_price = self.trigger_spin.value() if order_type in (OrderType.SL_M, OrderType.SL) else 0.0
        attach_sl_trigger = (
            self.attach_sl_spin.value()
            if (self.attach_sl_chk.isChecked() and order_type in (OrderType.MARKET, OrderType.LIMIT))
            else 0.0
        )

        if attach_sl_trigger > 0:
            ref_price = price if order_type == OrderType.LIMIT else (
                (self.current_ask if self.current_ask > 0 else self.current_ltp)
                if action == OrderAction.BUY
                else (self.current_bid if self.current_bid > 0 else self.current_ltp)
            )
            if ref_price > 0:
                if action == OrderAction.BUY and attach_sl_trigger >= ref_price:
                    QMessageBox.warning(
                        self,
                        "Invalid Protective SL",
                        f"For a BUY entry (~₹{ref_price:.2f}), protective SL trigger (₹{attach_sl_trigger:.2f}) must be BELOW entry price."
                    )
                    return
                if action == OrderAction.SELL and attach_sl_trigger <= ref_price:
                    QMessageBox.warning(
                        self,
                        "Invalid Protective SL",
                        f"For a SELL entry (~₹{ref_price:.2f}), protective SL trigger (₹{attach_sl_trigger:.2f}) must be ABOVE entry price."
                    )
                    return

        order_data = {
            "symbol": self.current_symbol,
            "exchange": self.current_exchange,
            "action": action,
            "order_type": order_type,
            "lots": lots,
            "lot_size": lot_size,
            "price": price,
            "trigger_price": trigger_price,
            "attach_sl_trigger": attach_sl_trigger,
            "product": product,
        }
        self.order_requested.emit(order_data)
