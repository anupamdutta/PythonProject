"""
GammaGrid Derivatives Scalper - Main Application Window
Professional institutional derivatives terminal with JetBrains Mono / Consolas typography,
custom terminal icon, lossless Dark / Soft Fog-Grey Light Mode switching, and responsive table columns.
"""
import json
import os
import re
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTabWidget, QSplitter, QFrame, QMessageBox,
    QDialog, QDoubleSpinBox, QCheckBox, QFormLayout, QHeaderView, QTableWidget
)
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QBrush, QFont

from engine.models import Quote, Order, OrderAction, OrderType, OrderStatus, ProductType, resolve_lot_size
from engine.paper_engine import PaperTradingEngine
from engine.data_feed import DataFeedManager

from .watchlist_widget import WatchlistWidget
from .order_panel import OrderPanel
from .positions_table import PositionsWidget, ClosedPositionsWidget
from .orders_table import OrdersWidget
from .login_dialog import SettingsLoginDialog
from .basket_order_dialog import BasketOrderDialog
from .styles import DARK_THEME_QSS, SLATE_LIGHT_THEME_QSS, FONT_STACK


CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")
ORIG_FG_ROLE = Qt.ItemDataRole.UserRole + 77
_HEX_RE = re.compile(r"#[0-9a-fA-F]{6}")

# Strict 1-to-1 color translation map from dark-mode inline styles to high-contrast fog-grey light mode
_DARK_TO_LIGHT_CSS = {
    "#f5f7fa": "#0f172a",
    "#ffffff": "#111827",
    "#e6edf3": "#1e293b",
    "#c9d1d9": "#273449",
    "#9aa5bd": "#334155",
    "#8b96ad": "#3b4a62",
    "#7d879e": "#475569",
    "#00e676": "#046c3b",
    "#4ade80": "#0a7542",
    "#69f0ae": "#0d8048",
    "#ff5252": "#b91c1c",
    "#ff8a80": "#991b1b",
    "#f87171": "#c22525",
    "#4fc3f7": "#0369a1",
    "#38bdf8": "#0284c7",
    "#ffb74d": "#92400e",
    "#fbbf24": "#a16207",
    "#ce93d8": "#6b21a8",
    "#10131b": "#cbd5e1",
    "#131620": "#dce2ec",
    "#131722": "#e2e7ef",
    "#171b26": "#d2d9e5",
    "#222938": "#aeb8c7",
}

_LIGHT_CONVERTED_HEXES = frozenset(_DARK_TO_LIGHT_CSS.values())


def _darken_for_light_mode(hex_color: str) -> str:
    """Maps a dark-theme foreground hex color to a high-contrast light-mode equivalent."""
    low = hex_color.lower()
    if low in _DARK_TO_LIGHT_CSS:
        return _DARK_TO_LIGHT_CSS[low]
    c = QColor(low)
    if not c.isValid():
        return low
    h, s, l, a = c.getHsl()
    # Any pale or mid-bright color (>115 lightness) gets deepened for crisp contrast on #eaeff6
    if l > 115:
        if s < 35:
            # Neutral grey/white -> crisp dark slate
            return "#0f172a" if l >= 200 else "#334155"
        new_l = max(58, min(95, int(l * 0.45)))
        new_s = min(255, int(s * 1.15))
        nc = QColor.fromHsl(h, new_s, new_l, a)
        return nc.name().lower()
    return low


def _build_terminal_icon() -> QIcon:
    """Renders a crisp institutional derivatives icon (Gamma grid + bull/bear candles) at multiple DPI sizes."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        pad = size * 0.06
        rect = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
        radius = size * 0.22

        p.setBrush(QBrush(QColor("#111827")))
        p.setPen(QPen(QColor("#38bdf8"), max(1.0, size * 0.045)))
        p.drawRoundedRect(rect, radius, radius)

        grid_pen = QPen(QColor("#1e293b"), max(1.0, size * 0.025))
        p.setPen(grid_pen)
        p.drawLine(int(size * 0.22), int(size * 0.35), int(size * 0.78), int(size * 0.35))
        p.drawLine(int(size * 0.22), int(size * 0.65), int(size * 0.78), int(size * 0.65))

        red_c = QColor("#ef4444")
        p.setPen(QPen(red_c, max(1.2, size * 0.045)))
        x1 = size * 0.34
        p.drawLine(int(x1), int(size * 0.22), int(x1), int(size * 0.76))
        p.setBrush(QBrush(red_c))
        p.drawRoundedRect(QRectF(x1 - size * 0.075, size * 0.34, size * 0.15, size * 0.28), 1.5, 1.5)

        green_c = QColor("#10b981")
        p.setPen(QPen(green_c, max(1.2, size * 0.045)))
        x2 = size * 0.66
        p.drawLine(int(x2), int(size * 0.20), int(x2), int(size * 0.78))
        p.setBrush(QBrush(green_c))
        p.drawRoundedRect(QRectF(x2 - size * 0.075, size * 0.28, size * 0.15, size * 0.34), 1.5, 1.5)

        p.end()
        icon.addPixmap(pm)
    return icon


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GammaGrid Derivatives Scalper - NFO | BFO | MCX (Zerodha Feed)")
        self.resize(1500, 900)

        term_icon = _build_terminal_icon()
        self.setWindowIcon(term_icon)
        app = QApplication.instance()
        if app is not None:
            app.setWindowIcon(term_icon)
            app.setFont(QFont("JetBrains Mono", 10))

        self.config = self._load_config()
        self.theme_mode = "light" if self.config.get("theme_mode", "dark") in ("light", "slate") else "dark"
        self.engine = PaperTradingEngine(initial_capital=self.config.get("initial_capital", 500000.0))
        self.feed = DataFeedManager(user_id=self.config.get("user_id", ""))
        self.engine.instrument_meta = self.feed.instrument_lookup

        self._init_ui()
        self._apply_theme(self.theme_mode)
        self._wire_signals()
        self._load_saved_state()

        self.feed.start()

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(8, 6, 8, 8)
        root_layout.setSpacing(6)

        header_card = QFrame()
        header_card.setObjectName("TopHeaderBar")
        header_card.setFixedHeight(54)
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(8, 2, 8, 2)
        h_layout.setSpacing(10)

        self.logo_lbl = QLabel("ΓG")
        self.logo_lbl.setObjectName("BrandLogoBadge")
        self.logo_lbl.setFixedSize(32, 32)
        self.logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_lbl.setStyleSheet(
            f"background-color: #111827; color: #38bdf8; border: 1px solid #38bdf8; "
            f"border-radius: 6px; font-weight: 900; font-size: 13px; font-family: {FONT_STACK};"
        )
        h_layout.addWidget(self.logo_lbl)

        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        self.app_title = QLabel("GAMMAGRID DERIVATIVES SCALPER")
        self.app_title.setObjectName("AppBrandTitle")
        self.sub_title = QLabel("Developed by Anupam Dutta")
        self.sub_title.setObjectName("AppBrandSubtitle")
        title_box.addWidget(self.app_title)
        title_box.addWidget(self.sub_title)
        h_layout.addLayout(title_box)

        esc_badge = QLabel("Esc: Exit All")
        esc_badge.setObjectName("EscBadge")
        h_layout.addWidget(esc_badge)

        h_layout.addSpacing(4)

        self.cash_val = self._create_metric_card(h_layout, "CAPITAL (CASH)", f"₹{self.engine.cash_balance:,.2f}")
        self.margin_val = self._create_metric_card(h_layout, "MARGIN USED", "₹0.00")
        self.avail_margin_val = self._create_metric_card(h_layout, "AVAIL MARGIN", f"₹{self.engine.available_margin:,.2f}")
        self.realized_val = self._create_metric_card(h_layout, "REALIZED P&L", "₹0.00")
        self.realized_val.setObjectName("RealizedMetricValue")

        mtm_box = QVBoxLayout()
        mtm_box.setSpacing(0)
        mtm_title = QLabel("NET P&L (MTM)")
        mtm_title.setObjectName("MetricTitle")
        self.mtm_val = QLabel("₹0.00")
        self.mtm_val.setObjectName("PositiveMTM")
        mtm_box.addWidget(mtm_title)
        mtm_box.addWidget(self.mtm_val)
        h_layout.addLayout(mtm_box)

        h_layout.addStretch()

        self.status_badge = QLabel("🟢 ZERODHA LIVE")
        self.status_badge.setObjectName("StatusPillLive")
        h_layout.addWidget(self.status_badge)

        self.theme_toggle_btn = QPushButton("Light Mode")
        self.theme_toggle_btn.setObjectName("SecondaryBtn")
        self.theme_toggle_btn.setToolTip("Switch between Dark Terminal and Soft Fog-Grey Light Mode")
        self.theme_toggle_btn.clicked.connect(self._toggle_theme)
        h_layout.addWidget(self.theme_toggle_btn)

        self.mode_toggle_btn = QPushButton("Toggle Feed")
        self.mode_toggle_btn.setObjectName("SecondaryBtn")
        self.mode_toggle_btn.setToolTip("Quick toggle between Live Feed and Offline Simulation Feed")
        self.mode_toggle_btn.clicked.connect(self._toggle_feed_mode)
        h_layout.addWidget(self.mode_toggle_btn)

        self.basket_btn = QPushButton("📦 Basket")
        self.basket_btn.setObjectName("SecondaryBtn")
        self.basket_btn.setToolTip("Place a multi-leg basket order (BUY/SELL options with LIMIT or MARKET orders)")
        self.basket_btn.clicked.connect(self._open_basket_order_dialog)
        h_layout.addWidget(self.basket_btn)

        self.settings_btn = QPushButton("⚙ Settings")
        self.settings_btn.setObjectName("SecondaryBtn")
        self.settings_btn.clicked.connect(self._open_settings)
        h_layout.addWidget(self.settings_btn)

        self.exit_all_btn = QPushButton("EXIT ALL (ESC)")
        self.exit_all_btn.setObjectName("ExitAllBtn")
        self.exit_all_btn.clicked.connect(self._confirm_or_exit_all)
        h_layout.addWidget(self.exit_all_btn)

        root_layout.addWidget(header_card)

        main_vertical_splitter = QSplitter(Qt.Orientation.Vertical)

        self.watchlist = WatchlistWidget(config=self.config)
        self.watchlist.setMinimumHeight(245)
        main_vertical_splitter.addWidget(self.watchlist)

        bottom_container = QWidget()
        bottom_layout = QHBoxLayout(bottom_container)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(8)

        bottom_splitter = QSplitter(Qt.Orientation.Horizontal)

        self.order_panel = OrderPanel()
        self.order_panel.set_engine(self.engine)
        self.order_panel.setMinimumWidth(340)
        self.order_panel.setMaximumWidth(385)
        bottom_splitter.addWidget(self.order_panel)

        self.tabs = QTabWidget()
        self.positions_widget = PositionsWidget()
        self.closed_positions_widget = ClosedPositionsWidget()
        self.orders_widget = OrdersWidget()

        self.tabs.addTab(self.positions_widget, "Open Positions (Live MTM)")
        self.tabs.addTab(self.closed_positions_widget, "Closed Positions")
        self.tabs.addTab(self.orders_widget, "OrderBook")
        bottom_splitter.addWidget(self.tabs)

        bottom_splitter.setStretchFactor(0, 2)
        bottom_splitter.setStretchFactor(1, 8)

        bottom_layout.addWidget(bottom_splitter)
        main_vertical_splitter.addWidget(bottom_container)

        main_vertical_splitter.setStretchFactor(0, 4)
        main_vertical_splitter.setStretchFactor(1, 6)

        root_layout.addWidget(main_vertical_splitter)
        self._configure_table_columns()

    def _configure_table_columns(self):
        """Sizes Open Positions, Closed Positions, and OrderBook columns so Action buttons never clip."""
        for widget in (self.positions_widget, self.closed_positions_widget, self.orders_widget):
            for table in widget.findChildren(QTableWidget):
                header = table.horizontalHeader()
                col_count = table.columnCount()
                if col_count <= 0:
                    continue
                header.setStretchLastSection(False)
                for c in range(col_count):
                    h_item = table.horizontalHeaderItem(c)
                    title = (h_item.text().strip().upper() if h_item else "")
                    if "SYMBOL" in title:
                        header.setSectionResizeMode(c, QHeaderView.ResizeMode.Stretch)
                    elif "ACTION" in title:
                        header.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
                        table.setColumnWidth(c, 132)
                    else:
                        header.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)

    def _convert_dark_css_to_light(self, css: str) -> str:
        def _repl(match: re.Match) -> str:
            return _darken_for_light_mode(match.group(0))
        return _HEX_RE.sub(_repl, css)

    def _sync_child_widget_themes(self):
        """
        Losslessly synchronizes external child widgets (Watchlist, Positions, Orders) to Dark or Light mode.
        Stores each widget's original dark inline CSS and each QTableWidgetItem's original dark foreground color
        so switching between Light and Dark never leaves invisible dark-on-dark or light-on-light text.
        """
        is_light = (self.theme_mode == "light")
        skip_names = {
            "BrandLogoBadge", "AppBrandTitle", "AppBrandSubtitle",
            "RealizedMetricValue", "PositiveMTM", "NegativeMTM",
            "BuyBtn", "SellBtn", "ExitAllBtn", "EscBadge",
            "StatusPillLive", "StatusPillSim",
        }

        # Sync inline stylesheets on non-OrderPanel child labels & frames (OrderPanel handles itself natively)
        for container in (self.watchlist, self.positions_widget, self.closed_positions_widget, self.orders_widget):
            for w in list(container.findChildren(QLabel)) + list(container.findChildren(QFrame)):
                if w.objectName() in skip_names:
                    continue
                cur_css = w.styleSheet() or ""
                if not cur_css:
                    continue

                # If widget was freshly updated by a child module with dark CSS, refresh the cached dark CSS
                last_applied_light = w.property("_applied_light_qss")
                if cur_css != last_applied_light:
                    w.setProperty("_orig_dark_qss", cur_css)

                orig_dark = w.property("_orig_dark_qss")
                if not orig_dark:
                    continue

                if is_light:
                    light_css = self._convert_dark_css_to_light(orig_dark)
                    if cur_css != light_css:
                        w.setProperty("_applied_light_qss", light_css)
                        w.setStyleSheet(light_css)
                else:
                    if cur_css != orig_dark:
                        w.setStyleSheet(orig_dark)

            # Sync QTableWidgetItem foreground colors reversibly
            for table in container.findChildren(QTableWidget):
                for r in range(table.rowCount()):
                    for c in range(table.columnCount()):
                        item = table.item(r, c)
                        if item is None:
                            continue
                        fg = item.foreground().color()
                        if not fg.isValid():
                            continue
                        cur_hex = fg.name().lower()
                        saved_orig = item.data(ORIG_FG_ROLE)

                        if is_light:
                            # Capture fresh dark color if item hasn't been converted yet or was freshly overwritten by a tick
                            last_light = item.data(ORIG_FG_ROLE + 1)
                            if saved_orig is None or cur_hex != last_light:
                                item.setData(ORIG_FG_ROLE, cur_hex)
                                saved_orig = cur_hex
                            light_hex = _darken_for_light_mode(saved_orig)
                            if cur_hex != light_hex:
                                item.setData(ORIG_FG_ROLE + 1, light_hex)
                                item.setForeground(QColor(light_hex))
                        else:
                            if saved_orig and cur_hex != saved_orig:
                                item.setForeground(QColor(saved_orig))

    def _apply_theme(self, mode: str):
        self.theme_mode = "light" if mode in ("light", "slate") else "dark"
        self.order_panel.set_theme(self.theme_mode)

        if self.theme_mode == "light":
            self.setStyleSheet(SLATE_LIGHT_THEME_QSS)
            self.app_title.setStyleSheet(
                f"font-weight: 900; font-size: 12px; color: #0f172a; letter-spacing: 0.4px; font-family: {FONT_STACK};"
            )
            self.sub_title.setStyleSheet(
                f"font-size: 9px; color: #334155; font-weight: 600; font-family: {FONT_STACK};"
            )
            self.theme_toggle_btn.setText("Dark Mode")
        else:
            self.setStyleSheet(DARK_THEME_QSS)
            self.app_title.setStyleSheet(
                f"font-weight: 900; font-size: 12px; color: #f5f7fa; letter-spacing: 0.4px; font-family: {FONT_STACK};"
            )
            self.sub_title.setStyleSheet(
                f"font-size: 9px; color: #8b96ad; font-weight: 600; font-family: {FONT_STACK};"
            )
            self.theme_toggle_btn.setText("Light Mode")

        self._refresh_portfolio_views()

    def _toggle_theme(self):
        next_mode = "light" if self.theme_mode == "dark" else "dark"
        self.config["theme_mode"] = next_mode
        self._save_config()
        self._apply_theme(next_mode)

    def _create_metric_card(self, parent_layout, title_text, init_value):
        box = QVBoxLayout()
        box.setSpacing(0)
        title = QLabel(title_text)
        title.setObjectName("MetricTitle")
        val = QLabel(init_value)
        val.setObjectName("MetricValue")
        box.addWidget(title)
        box.addWidget(val)
        parent_layout.addLayout(box)
        return val

    def _wire_signals(self):
        self.watchlist.symbol_selected.connect(self._on_watchlist_symbol_selected)
        self.watchlist.quick_order.connect(self._handle_quick_order)
        self.watchlist.symbol_added.connect(self._handle_symbol_added)
        self.watchlist.symbol_removed.connect(self._handle_symbol_removed)
        self.watchlist.watchlist_manually_saved.connect(self._save_watchlist_to_config)
        self.watchlist.watchlist_reloaded.connect(self._handle_watchlist_reloaded)

        self.order_panel.order_requested.connect(self._handle_order_placement)

        self.positions_widget.close_position_requested.connect(self.engine.close_position)
        self.positions_widget.set_sl_requested.connect(self._handle_set_position_sl)
        self.positions_widget.close_all_requested.connect(self._confirm_or_exit_all)

        self.orders_widget.cancel_order_requested.connect(self.engine.cancel_order)

        self.feed.quote_received.connect(self._on_quote_received)
        self.feed.connection_status.connect(self._on_feed_status)
        self.feed.instruments_loaded.connect(self._on_instruments_loaded)

        self.engine.on_portfolio_update = self._refresh_portfolio_views
        self.engine.on_order_update = self._on_order_updated

    def _on_instruments_loaded(self):
        """Keeps PaperTradingEngine instrument expiry & underlying futures links in sync."""
        self.engine.instrument_meta = self.feed.instrument_lookup
        self._subscribe_all_mcx_underlyings()
        self._refresh_portfolio_views()

    def _ensure_mcx_underlying_subscribed(self, symbol: str, exchange: str):
        """Silently subscribes to the underlying MCX futures contract for live ITM/CTM devolvement checks."""
        if (exchange or "").strip().upper() != "MCX":
            return
        fut_sym = self.feed.get_underlying_futures_symbol(symbol, "MCX")
        if fut_sym and fut_sym not in self.feed.subscribed_symbols:
            fut_lot = resolve_lot_size(fut_sym, "MCX")
            self.feed.subscribe(fut_sym, "MCX", fut_lot)

    def _subscribe_all_mcx_underlyings(self):
        for sym, d in self.watchlist.symbols_data.items():
            self._ensure_mcx_underlying_subscribed(sym, d.get("exchange", ""))
        for pos in self.engine.positions.values():
            if pos.net_qty != 0:
                self._ensure_mcx_underlying_subscribed(pos.symbol, pos.exchange)

    def _on_watchlist_symbol_selected(self, symbol: str, exchange: str, lot_size: int, ltp: float):
        resolved_lot = resolve_lot_size(symbol, exchange, lot_size)
        self._ensure_mcx_underlying_subscribed(symbol, exchange)
        self.order_panel.set_active_symbol(symbol, exchange, resolved_lot, ltp)
        q = self.feed.subscribed_symbols.get(symbol)
        if q:
            self.order_panel.update_quote(q)

    def _on_quote_received(self, quote: Quote):
        self.watchlist.update_quote(quote)
        self.order_panel.update_quote(quote)
        if quote.symbol not in ("NIFTY 50", "SENSEX"):
            self.engine.update_quote(quote)
        if self.theme_mode == "light":
            self._sync_child_widget_themes()
        self.order_panel.refresh_margin_estimate()

    def _on_feed_status(self, msg: str, is_active: bool):
        if "Live" in msg or "Connected" in msg:
            self.status_badge.setText("🟢 ZERODHA LIVE")
            self.status_badge.setObjectName("StatusPillLive")
        elif "Simulation" in msg:
            self.status_badge.setText("🟡 SIMULATION")
            self.status_badge.setObjectName("StatusPillSim")
        else:
            self.status_badge.setText(f"🔴 {msg[:20]}")
            self.status_badge.setObjectName("StatusPillSim")

        self.status_badge.style().unpolish(self.status_badge)
        self.status_badge.style().polish(self.status_badge)

    def _handle_order_placement(self, odata: dict):
        sym = odata["symbol"]
        exch = odata["exchange"]
        lot_size = resolve_lot_size(sym, exch, odata.get("lot_size"))
        if sym not in self.feed.subscribed_symbols:
            self.feed.subscribe(sym, exch, lot_size)
        order = self.engine.place_order(
            symbol=sym,
            exchange=exch,
            action=odata["action"],
            order_type=odata["order_type"],
            lots=odata["lots"],
            lot_size=lot_size,
            price=odata.get("price", 0.0),
            product=odata["product"],
            trigger_price=odata.get("trigger_price", 0.0),
            attach_sl_trigger=odata.get("attach_sl_trigger", 0.0),
        )
        if order.status == OrderStatus.REJECTED and order.rejection_reason:
            QMessageBox.warning(self, "Order Rejected", f"{order.symbol}: {order.rejection_reason}")
        self._refresh_portfolio_views()

    def _handle_set_position_sl(self, pos_key: str):
        pos = self.engine.positions.get(pos_key)
        if not pos or pos.net_qty == 0:
            return
        existing_sl = self.engine.get_active_sl_order(pos.symbol, pos.product)
        ref_ltp = pos.current_ltp or pos.current_bid or pos.current_ask or pos.avg_buy_price or pos.avg_sell_price or 1.0
        is_long = pos.net_qty > 0

        dlg = QDialog(self)
        dlg.setWindowTitle(f"Stop-Loss — {pos.symbol}")
        dlg.setFixedWidth(380)
        vbox = QVBoxLayout(dlg)
        vbox.setContentsMargins(14, 14, 14, 14)
        vbox.setSpacing(10)

        side_txt = "LONG" if is_long else "SHORT"
        sl_side_txt = "SELL" if is_long else "BUY"
        header = QLabel(
            f"{pos.symbol} [{pos.product.value}]\n"
            f"Position: {side_txt} {abs(pos.net_qty)} qty  |  LTP: ₹{ref_ltp:.2f}\n"
            f"Protective {sl_side_txt} SL triggers when price {'<= Trigger' if is_long else '>= Trigger'}."
        )
        header.setStyleSheet(f"font-family: {FONT_STACK}; font-size: 11px; font-weight: 700;")
        vbox.addWidget(header)

        form = QFormLayout()
        trig_spin = QDoubleSpinBox()
        trig_spin.setRange(0.05, 1000000.0)
        trig_spin.setSingleStep(0.05)
        trig_spin.setDecimals(2)
        if existing_sl and existing_sl.trigger_price > 0:
            default_trig = existing_sl.trigger_price
        else:
            mult = 0.90 if is_long else 1.10
            default_trig = max(0.05, round(ref_ltp * mult * 20.0) / 20.0)
        trig_spin.setValue(default_trig)
        form.addRow("SL Trigger Price (₹):", trig_spin)

        use_limit_chk = QCheckBox("Use SL Limit (otherwise SL-M Market)")
        use_limit_chk.setChecked(bool(existing_sl and existing_sl.order_type == OrderType.SL and existing_sl.price > 0))
        form.addRow(use_limit_chk)

        limit_spin = QDoubleSpinBox()
        limit_spin.setRange(0.05, 1000000.0)
        limit_spin.setSingleStep(0.05)
        limit_spin.setDecimals(2)
        limit_spin.setValue(existing_sl.price if (existing_sl and existing_sl.price > 0) else default_trig)
        limit_spin.setEnabled(use_limit_chk.isChecked())
        use_limit_chk.toggled.connect(limit_spin.setEnabled)
        form.addRow("SL Limit Price (₹):", limit_spin)
        vbox.addLayout(form)

        btn_row = QHBoxLayout()
        apply_btn = QPushButton("Set / Update SL")
        apply_btn.setObjectName("BuyBtn")
        remove_btn = QPushButton("Remove SL")
        remove_btn.setObjectName("SellBtn")
        remove_btn.setEnabled(existing_sl is not None)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryBtn")

        result = {"action": None}

        def _on_apply():
            result["action"] = "set"
            dlg.accept()

        def _on_remove():
            result["action"] = "remove"
            dlg.accept()

        apply_btn.clicked.connect(_on_apply)
        remove_btn.clicked.connect(_on_remove)
        cancel_btn.clicked.connect(dlg.reject)

        btn_row.addWidget(apply_btn)
        btn_row.addWidget(remove_btn)
        btn_row.addWidget(cancel_btn)
        vbox.addLayout(btn_row)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            if result["action"] == "remove":
                self.engine.set_position_sl(pos_key, 0.0, 0.0)
            elif result["action"] == "set":
                trig_v = trig_spin.value()
                lim_v = limit_spin.value() if use_limit_chk.isChecked() else 0.0
                if pos.symbol not in self.feed.subscribed_symbols:
                    self.feed.subscribe(pos.symbol, pos.exchange, pos.lot_size)
                self.engine.set_position_sl(pos_key, trig_v, lim_v)
            self._refresh_portfolio_views()

    def _handle_quick_order(self, symbol: str, exchange: str, action_str: str):
        quote = self.feed.subscribed_symbols.get(symbol)
        lot_size = resolve_lot_size(symbol, exchange, quote.lot_size if quote else None)

        action = OrderAction.BUY if action_str == "BUY" else OrderAction.SELL
        order = self.engine.place_order(
            symbol=symbol,
            exchange=exchange,
            action=action,
            order_type=OrderType.MARKET,
            lots=1,
            lot_size=lot_size,
            price=0.0,
            product=ProductType.NRML
        )
        if order.status == OrderStatus.REJECTED and order.rejection_reason:
            QMessageBox.warning(self, "Order Rejected", f"{order.symbol}: {order.rejection_reason}")
        self._refresh_portfolio_views()

    def _handle_symbol_added(self, symbol: str, exchange: str, lot_size: int):
        resolved_lot = resolve_lot_size(symbol, exchange, lot_size)
        self.feed.subscribe(symbol, exchange, resolved_lot)
        self._ensure_mcx_underlying_subscribed(symbol, exchange)
        self._save_watchlist_to_config()

    def _handle_symbol_removed(self, symbol: str):
        has_open_pos = any(p.symbol == symbol and p.net_qty != 0 for p in self.engine.positions.values())
        has_pending_ord = any(o.symbol == symbol and o.status == OrderStatus.PENDING for o in self.engine.orders)
        needed_as_fut = any(
            self.feed.get_underlying_futures_symbol(p.symbol, p.exchange) == symbol
            for p in self.engine.positions.values() if p.net_qty != 0
        )
        if not has_open_pos and not has_pending_ord and not needed_as_fut:
            self.feed.unsubscribe(symbol)
        self._save_watchlist_to_config()

    def _handle_watchlist_reloaded(self, new_symbols: list):
        for item in new_symbols:
            sym = item["symbol"]
            exch = item.get("exchange", "MCX")
            lot = resolve_lot_size(sym, exch, item.get("lot_size", 1))
            self.feed.subscribe(sym, exch, lot)
            self._ensure_mcx_underlying_subscribed(sym, exch)
        self._save_watchlist_to_config()

    def _refresh_portfolio_views(self):
        pos_color = "#046c3b" if self.theme_mode == "light" else "#00e676"
        neg_color = "#b91c1c" if self.theme_mode == "light" else "#ff5252"

        self.cash_val.setText(f"₹{self.engine.cash_balance:,.2f}")
        mb = self.engine.margin_breakdown
        self.margin_val.setText(f"₹{mb['total']:,.2f}")
        dev_m = mb.get("devolvement_margin", 0.0)
        dev_str = f" | MCX Devolvement: ₹{dev_m:,.2f}" if dev_m > 0 else ""
        self.margin_val.setToolTip(
            f"Buy Prem: ₹{mb['buy_premium']:,.2f} | Sell Margin: ₹{mb['sell_margin']:,.2f}"
            f"{dev_str} | Hedge Benefit: ₹{mb['hedge_benefit']:,.2f}"
        )
        self.avail_margin_val.setText(f"₹{self.engine.available_margin:,.2f}")

        realized = self.engine.total_realized_pnl
        real_sign = "+" if realized >= 0 else ""
        self.realized_val.setText(f"₹{real_sign}{realized:,.2f}")
        self.realized_val.setStyleSheet(
            f"color: {pos_color if realized >= 0 else neg_color}; font-size: 14px; font-weight: 800; font-family: {FONT_STACK};"
        )

        tot_mtm = self.engine.total_mtm
        mtm_sign = "+" if tot_mtm >= 0 else ""
        self.mtm_val.setText(f"₹{mtm_sign}{tot_mtm:,.2f}")
        self.mtm_val.setObjectName("PositiveMTM" if tot_mtm >= 0 else "NegativeMTM")
        self.mtm_val.style().unpolish(self.mtm_val)
        self.mtm_val.style().polish(self.mtm_val)

        self.positions_widget.update_positions(self.engine.positions, self.engine.orders)
        self.closed_positions_widget.update_positions(self.engine.positions)
        self.orders_widget.update_orders(self.engine.orders)
        self._configure_table_columns()
        self._sync_child_widget_themes()

    def _on_order_updated(self, order: Order):
        self._refresh_portfolio_views()

    def _toggle_feed_mode(self):
        if self.feed.mode == "LIVE":
            self.feed.set_simulation_mode()
            self.config["feed_mode"] = "SIMULATION"
        else:
            if not self.feed.enctoken:
                QMessageBox.warning(self, "No enctoken", "Please enter your Zerodha enctoken under 'Settings' first.")
                return
            self.feed.set_live_zerodha_session(self.feed.enctoken, self.feed.user_id)
            self.config["feed_mode"] = "LIVE"
        self._save_config()

    def _open_basket_order_dialog(self):
        dlg = BasketOrderDialog(
            all_symbols=self.feed.all_symbols_list,
            instrument_lookup=self.feed.instrument_lookup,
            quotes=self.feed.subscribed_symbols,
            parent=self,
        )
        dlg.basket_submitted.connect(self._handle_basket_order)
        dlg.exec()

    def _handle_basket_order(self, legs: list):
        for leg in legs:
            self.feed.subscribe(leg["symbol"], leg["exchange"], leg["lot_size"])
        placed = self.engine.place_basket_order(legs)
        self._refresh_portfolio_views()
        rejected = [o for o in placed if o.status == OrderStatus.REJECTED]
        if rejected:
            msg = "\n".join(f"{o.symbol}: {o.rejection_reason}" for o in rejected)
            QMessageBox.warning(self, "Basket Partially Rejected", f"{len(rejected)} leg(s) rejected:\n{msg}")

    def _open_settings(self):
        dlg = SettingsLoginDialog(
            current_mode=self.feed.mode,
            current_enctoken=self.feed.enctoken,
            current_capital=self.engine.initial_capital,
            current_user_id=self.feed.user_id,
            parent=self
        )
        dlg.session_configured.connect(self._apply_feed_config)
        dlg.capital_reset.connect(self._apply_capital_reset)
        dlg.instruments_updated.connect(self._reload_instruments_master)
        dlg.exec()

    def _reload_instruments_master(self):
        self.feed._load_local_instruments()
        self.engine.instrument_meta = self.feed.instrument_lookup
        self._subscribe_all_mcx_underlyings()
        self.watchlist._setup_autocomplete()
        self.feed._resubscribe_all_ws()
        self._refresh_portfolio_views()

    def _apply_feed_config(self, mode: str, enctoken: str, user_id: str):
        self.config["feed_mode"] = mode
        self.config["enctoken"] = enctoken
        self.config["user_id"] = user_id
        self._save_config()

        if mode == "LIVE" and enctoken:
            self.feed.set_live_zerodha_session(enctoken, user_id)
        else:
            self.feed.set_simulation_mode()

    def _apply_capital_reset(self, capital: float):
        self.config["initial_capital"] = capital
        self._save_config()
        self.engine.reset_account(capital)
        self._refresh_portfolio_views()

    def _confirm_or_exit_all(self):
        open_count = sum(1 for p in self.engine.positions.values() if p.net_qty != 0)
        if open_count == 0:
            return
        reply = QMessageBox.question(
            self,
            "Exit All Positions",
            f"Close all {open_count} open position(s) at market price?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.engine.close_all_positions()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._confirm_or_exit_all()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self._save_watchlist_to_config()
        self.engine.cancel_all_pending_orders(reason="Auto-cancelled on app exit")
        self.engine.save_state_to_file()
        self.feed.stop()
        event.accept()

    def _load_config(self) -> dict:
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r") as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "initial_capital": 500000.0,
            "feed_mode": "LIVE",
            "theme_mode": "dark",
            "enctoken": "",
            "user_id": "",
            "watchlist": []
        }

    def _save_config(self):
        try:
            with open(CONFIG_PATH, "w") as f:
                json.dump(self.config, f, indent=2)
        except Exception as e:
            print("Failed to save config:", e)

    def _save_watchlist_to_config(self):
        saved_list = []
        for sym, d in self.watchlist.symbols_data.items():
            saved_list.append({
                "symbol": sym,
                "exchange": d["exchange"],
                "lot_size": d["lot_size"]
            })
        self.config["watchlist"] = saved_list
        self._save_config()

    def _load_saved_state(self):
        token = self.config.get("enctoken", "")
        uid = self.config.get("user_id", "") or self.feed.user_id
        if self.config.get("feed_mode") == "LIVE" and token:
            self.feed.set_live_zerodha_session(token, uid)
        else:
            self.feed.set_simulation_mode()

        wl = self.config.get("watchlist", [])
        healed_config = False
        first_item = None
        for item in wl[:WatchlistWidget.MAX_SYMBOLS]:
            sym = item.get("symbol")
            if not sym:
                continue
            exch = item.get("exchange", "MCX")
            raw_lot = item.get("lot_size", 1)
            lot = resolve_lot_size(sym, exch, raw_lot)
            if lot != raw_lot:
                healed_config = True
            self.watchlist.add_symbol(sym, exch, lot)
            self.feed.subscribe(sym, exch, lot)
            if first_item is None:
                first_item = (sym, exch, lot)

        if healed_config:
            self._save_watchlist_to_config()

        if first_item is not None:
            sym, exch, lot = first_item
            q = self.feed.subscribed_symbols.get(sym)
            self.order_panel.set_active_symbol(sym, exch, lot, q.ltp if q else 0.0)

        for pos_key, pos in self.engine.positions.items():
            if pos.net_qty != 0:
                lot = resolve_lot_size(pos.symbol, pos.exchange, pos.lot_size)
                self.feed.subscribe(pos.symbol, pos.exchange, lot)

        for ord_item in self.engine.orders:
            if ord_item.status == OrderStatus.PENDING:
                lot = resolve_lot_size(ord_item.symbol, ord_item.exchange, ord_item.lot_size)
                self.feed.subscribe(ord_item.symbol, ord_item.exchange, lot)

        self.feed.subscribe("NIFTY 50", "NSE", 1)
        self.feed.subscribe("SENSEX", "BSE", 1)
        self._subscribe_all_mcx_underlyings()

        self._refresh_portfolio_views()
