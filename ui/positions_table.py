"""
Professional Positions & Live MTM Tracker Table with Per-Position Stop-Loss & Flicker-Free Updates
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView
)
from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtGui import QColor, QFont
from engine.models import Position, OrderStatus, OrderType


class PositionsWidget(QWidget):
    close_position_requested = pyqtSignal(str)   # pos_key
    set_sl_requested = pyqtSignal(str)           # pos_key
    close_all_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._row_keys: list = []
        self._sl_buttons: dict = {}
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Top Bar
        top_bar = QHBoxLayout()
        title = QLabel("OPEN POSITIONS BOOK")
        title.setStyleSheet("font-weight: 800; color: #8b96ad; font-size: 11px; letter-spacing: 0.8px;")

        self.live_pnl_lbl = QLabel("Live P&L (Open): ₹0.00")
        self.live_pnl_lbl.setStyleSheet("font-weight: 700; color: #8b96ad; font-size: 11px; font-family: 'JetBrains Mono', monospace;")

        self.exit_all_btn = QPushButton("EXIT ALL")
        self.exit_all_btn.setObjectName("ExitAllBtn")
        self.exit_all_btn.setFixedHeight(26)
        self.exit_all_btn.clicked.connect(self.close_all_requested.emit)

        top_bar.addWidget(title)
        top_bar.addStretch()
        top_bar.addWidget(self.live_pnl_lbl)
        top_bar.addSpacing(12)
        top_bar.addWidget(self.exit_all_btn)
        layout.addLayout(top_bar)

        # Table (12 columns including SL)
        self.table = QTableWidget()
        self.table.setColumnCount(12)
        self.table.setHorizontalHeaderLabels([
            "Prod", "Symbol", "Net Qty", "Avg Buy", "Avg Sell", "Bid", "Ask", "LTP",
            "Stop-Loss", "Realized P&L", "Unrealized MTM", "Action"
        ])
        self.table.setWordWrap(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

        # Flexible interactive resizable headers
        header = self.table.horizontalHeader()
        header.setSectionsMovable(True)
        for i in range(12):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)

        self.table.setColumnWidth(0, 60)   # Prod
        self.table.setColumnWidth(1, 200)  # Symbol
        self.table.setColumnWidth(2, 72)   # Net Qty
        self.table.setColumnWidth(3, 80)   # Avg Buy
        self.table.setColumnWidth(4, 80)   # Avg Sell
        self.table.setColumnWidth(5, 76)   # Bid
        self.table.setColumnWidth(6, 76)   # Ask
        self.table.setColumnWidth(7, 76)   # LTP
        self.table.setColumnWidth(8, 105)  # Stop-Loss
        self.table.setColumnWidth(9, 92)   # Realized P&L
        self.table.setColumnWidth(10, 102) # Unrealized MTM
        self.table.setColumnWidth(11, 118) # Action (SL + EXIT)

        layout.addWidget(self.table)

    def _build_sl_lookup(self, orders) -> dict:
        sl_map = {}
        if not orders:
            return sl_map
        for o in orders:
            if o.status == OrderStatus.PENDING and o.order_type in (OrderType.SL, OrderType.SL_M):
                key = (o.symbol, o.product)
                if key not in sl_map:
                    sl_map[key] = o
        return sl_map

    def _format_sl_cell(self, sl_order):
        if sl_order is None:
            return "--", QColor("#64748b"), "No active stop-loss"
        if sl_order.triggered:
            txt = f"TRIG ₹{sl_order.trigger_price:.2f}"
            tip = f"{sl_order.order_type.value} Triggered @ ₹{sl_order.trigger_price:.2f}"
            if sl_order.price > 0:
                tip += f" (Limit ₹{sl_order.price:.2f})"
            return txt, QColor("#ff9100"), tip
        if sl_order.order_type == OrderType.SL and sl_order.price > 0:
            txt = f"SL ₹{sl_order.trigger_price:.2f}"
            tip = f"SL Limit: Trigger ₹{sl_order.trigger_price:.2f} / Limit ₹{sl_order.price:.2f} (Qty {sl_order.quantity})"
            return txt, QColor("#ffb74d"), tip
        txt = f"SL-M ₹{sl_order.trigger_price:.2f}"
        tip = f"SL-Market: Trigger ₹{sl_order.trigger_price:.2f} (Qty {sl_order.quantity})"
        return txt, QColor("#ffb74d"), tip

    def _update_live_pnl_label(self, open_positions: dict):
        total_unrealized = sum(p.unrealized_pnl for p in open_positions.values())
        sign = "+" if total_unrealized >= 0 else ""
        color = "#00e676" if total_unrealized > 0 else ("#ff5252" if total_unrealized < 0 else "#8b96ad")
        self.live_pnl_lbl.setText(f"Live P&L (Open): ₹{sign}{total_unrealized:,.2f}")
        self.live_pnl_lbl.setStyleSheet(
            f"font-weight: 700; color: {color}; font-size: 11px; font-family: 'JetBrains Mono', monospace;"
        )

    def update_positions(self, positions: dict, orders: list = None):
        """Refreshes open positions list, live MTM, and SL badges without flickering action buttons."""
        open_positions = {k: p for k, p in positions.items() if p.net_qty != 0}
        self._update_live_pnl_label(open_positions)
        new_keys = list(open_positions.keys())
        sl_map = self._build_sl_lookup(orders)

        if new_keys == self._row_keys and self.table.rowCount() == len(new_keys):
            # In-place update: preserves buttons and avoids 10x/sec flicker on live ticks
            for row, pos_key in enumerate(new_keys):
                pos = open_positions[pos_key]
                sl_order = sl_map.get((pos.symbol, pos.product))
                self._update_row_cells(row, pos_key, pos, sl_order)
            return

        # Structural change (position opened or closed): rebuild rows cleanly
        self._row_keys = new_keys
        self._sl_buttons.clear()
        self.table.setRowCount(0)
        mono_font = QFont("JetBrains Mono", 10)
        bold_mono = QFont("JetBrains Mono", 10, QFont.Weight.Bold)

        for pos_key, pos in open_positions.items():
            row = self.table.rowCount()
            self.table.insertRow(row)
            sl_order = sl_map.get((pos.symbol, pos.product))

            # 0: Product
            prod_item = QTableWidgetItem(pos.product.value)
            prod_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            prod_item.setFont(bold_mono)
            self.table.setItem(row, 0, prod_item)

            # 1: Symbol
            sym_item = QTableWidgetItem(pos.symbol)
            sym_item.setFont(bold_mono)
            self.table.setItem(row, 1, sym_item)

            # 2: Net Qty
            qty_item = QTableWidgetItem()
            qty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            qty_item.setFont(bold_mono)
            self.table.setItem(row, 2, qty_item)

            # 3: Avg Buy Price
            buy_item = QTableWidgetItem()
            buy_item.setFont(mono_font)
            buy_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 3, buy_item)

            # 4: Avg Sell Price
            sell_item = QTableWidgetItem()
            sell_item.setFont(mono_font)
            sell_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 4, sell_item)

            # 5: Bid
            bid_item = QTableWidgetItem()
            bid_item.setFont(mono_font)
            bid_item.setForeground(QColor("#4fc3f7"))
            bid_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 5, bid_item)

            # 6: Ask
            ask_item = QTableWidgetItem()
            ask_item.setFont(mono_font)
            ask_item.setForeground(QColor("#ff8a80"))
            ask_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 6, ask_item)

            # 7: LTP
            ltp_item = QTableWidgetItem()
            ltp_item.setFont(bold_mono)
            ltp_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 7, ltp_item)

            # 8: Stop-Loss
            sl_item = QTableWidgetItem()
            sl_item.setFont(bold_mono)
            sl_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 8, sl_item)

            # 9: Realized P&L
            real_item = QTableWidgetItem()
            real_item.setFont(bold_mono)
            real_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 9, real_item)

            # 10: Unrealized MTM
            unreal_item = QTableWidgetItem()
            unreal_item.setFont(bold_mono)
            unreal_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 10, unreal_item)

            # 11: Action buttons (SL + EXIT)
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(3, 2, 3, 2)
            action_layout.setSpacing(4)

            sl_btn = QPushButton("Mod SL" if sl_order else "Set SL")
            sl_btn.setStyleSheet("""
                QPushButton {
                    background-color: #2b1f0c; color: #ffb74d; font-size: 10px;
                    font-weight: 800; padding: 2px 6px; border: 1px solid #ffb74d; border-radius: 3px;
                }
                QPushButton:hover { background-color: #ff9800; color: #10131b; }
            """)
            sl_btn.setFixedHeight(26)
            sl_btn.setToolTip(f"Set or modify protective Stop-Loss for {pos.symbol}")
            sl_btn.clicked.connect(lambda _, k=pos_key: self.set_sl_requested.emit(k))
            self._sl_buttons[pos_key] = sl_btn

            exit_btn = QPushButton("EXIT")
            exit_btn.setStyleSheet("""
                QPushButton {
                    background-color: #c62828; color: white; font-size: 10px;
                    font-weight: 800; padding: 2px 7px; border-radius: 3px;
                }
                QPushButton:hover { background-color: #b71c1c; }
            """)
            exit_btn.setFixedHeight(26)
            exit_btn.setToolTip(f"Market exit {pos.symbol} immediately")
            exit_btn.clicked.connect(lambda _, k=pos_key: self.close_position_requested.emit(k))

            action_layout.addWidget(sl_btn)
            action_layout.addWidget(exit_btn)
            self.table.setCellWidget(row, 11, action_widget)

            self._update_row_cells(row, pos_key, pos, sl_order)

    def _update_row_cells(self, row: int, pos_key: str, pos: Position, sl_order):
        qty_item = self.table.item(row, 2)
        if qty_item:
            qty_item.setText(f"{pos.net_qty:+d}")
            qty_item.setForeground(QColor("#00e676") if pos.net_qty > 0 else QColor("#ff5252"))
            lots_est = (abs(pos.net_qty) / pos.lot_size) if pos.lot_size > 0 else abs(pos.net_qty)
            qty_item.setToolTip(f"{lots_est:g} lot(s) × {pos.lot_size}")

        buy_item = self.table.item(row, 3)
        if buy_item:
            buy_item.setText(f"{pos.avg_buy_price:.2f}" if pos.avg_buy_price > 0 else "-")

        sell_item = self.table.item(row, 4)
        if sell_item:
            sell_item.setText(f"{pos.avg_sell_price:.2f}" if pos.avg_sell_price > 0 else "-")

        bid_item = self.table.item(row, 5)
        if bid_item:
            bid_item.setText(f"{pos.current_bid:.2f}" if pos.current_bid > 0 else "-")

        ask_item = self.table.item(row, 6)
        if ask_item:
            ask_item.setText(f"{pos.current_ask:.2f}" if pos.current_ask > 0 else "-")

        ltp_item = self.table.item(row, 7)
        if ltp_item:
            ltp_item.setText(f"{pos.current_ltp:.2f}")

        sl_item = self.table.item(row, 8)
        if sl_item:
            sl_txt, sl_col, sl_tip = self._format_sl_cell(sl_order)
            sl_item.setText(sl_txt)
            sl_item.setForeground(sl_col)
            sl_item.setToolTip(sl_tip)

        sl_btn = self._sl_buttons.get(pos_key)
        if sl_btn is not None:
            want_txt = "Mod SL" if sl_order else "Set SL"
            if sl_btn.text() != want_txt:
                sl_btn.setText(want_txt)

        real_item = self.table.item(row, 9)
        if real_item:
            real_item.setText(f"{pos.realized_pnl:+,.2f}")
            real_color = QColor("#00e676") if pos.realized_pnl > 0 else (QColor("#ff5252") if pos.realized_pnl < 0 else QColor("#8b96ad"))
            real_item.setForeground(real_color)

        unreal_item = self.table.item(row, 10)
        if unreal_item:
            unreal_item.setText(f"{pos.unrealized_pnl:+,.2f}")
            unreal_color = QColor("#00e676") if pos.unrealized_pnl > 0 else (QColor("#ff5252") if pos.unrealized_pnl < 0 else QColor("#8b96ad"))
            unreal_item.setForeground(unreal_color)


class ClosedPositionsWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._last_sig = None
        self._row_keys: list[str] = []
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Top Bar
        top_bar = QHBoxLayout()
        title = QLabel("CLOSED POSITIONS BOOK")
        title.setStyleSheet("font-weight: 800; color: #8b96ad; font-size: 11px; letter-spacing: 0.8px;")

        self.summary_lbl = QLabel("Total Closed P&L: ₹0.00")
        self.summary_lbl.setStyleSheet("font-weight: 700; color: #8b96ad; font-size: 11px; font-family: 'JetBrains Mono', monospace;")

        top_bar.addWidget(title)
        top_bar.addStretch()
        top_bar.addWidget(self.summary_lbl)
        layout.addLayout(top_bar)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            "Prod", "Symbol", "Closed Qty", "Avg Buy", "Avg Sell", "LTP",
            "Realized P&L", "Status"
        ])
        self.table.setWordWrap(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

        # Flexible interactive resizable headers
        header = self.table.horizontalHeader()
        header.setSectionsMovable(True)
        for i in range(8):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)

        self.table.setColumnWidth(0, 65)   # Prod
        self.table.setColumnWidth(1, 230)  # Symbol
        self.table.setColumnWidth(2, 90)   # Closed Qty
        self.table.setColumnWidth(3, 95)   # Avg Buy
        self.table.setColumnWidth(4, 95)   # Avg Sell
        self.table.setColumnWidth(5, 90)   # LTP
        self.table.setColumnWidth(6, 120)  # Realized P&L
        self.table.setColumnWidth(7, 85)   # Status

        layout.addWidget(self.table)

    def update_positions(self, positions: dict):
        """Refreshes closed positions list and realized P&L in-place so scrolling never resets on LTP ticks."""
        closed_positions = {
            k: p for k, p in positions.items()
            if p.net_qty == 0 and (p.buy_qty > 0 or p.sell_qty > 0 or p.realized_pnl != 0)
        }
        sig = tuple(
            (k, p.buy_qty, p.sell_qty, round(p.realized_pnl, 2), round(p.current_ltp, 2))
            for k, p in closed_positions.items()
        )
        if sig == self._last_sig:
            return
        self._last_sig = sig

        keys = list(closed_positions.keys())
        total_realized = sum(p.realized_pnl for p in closed_positions.values())

        if keys == self._row_keys and self.table.rowCount() == len(keys):
            for row, pos_key in enumerate(keys):
                pos = closed_positions[pos_key]
                c_qty = max(pos.buy_qty, pos.sell_qty)
                avg_buy = (pos.buy_value / pos.buy_qty) if pos.buy_qty > 0 else pos.avg_buy_price
                avg_sell = (pos.sell_value / pos.sell_qty) if pos.sell_qty > 0 else pos.avg_sell_price
                self.table.item(row, 2).setText(str(c_qty))
                self.table.item(row, 3).setText(f"{avg_buy:.2f}" if avg_buy > 0 else "-")
                self.table.item(row, 4).setText(f"{avg_sell:.2f}" if avg_sell > 0 else "-")
                self.table.item(row, 5).setText(f"{pos.current_ltp:.2f}" if pos.current_ltp > 0 else "-")
                real_item = self.table.item(row, 6)
                real_item.setText(f"{pos.realized_pnl:+,.2f}")
                real_color = QColor("#00e676") if pos.realized_pnl > 0 else (QColor("#ff5252") if pos.realized_pnl < 0 else QColor("#8b96ad"))
                real_item.setForeground(real_color)
        else:
            self._row_keys = keys
            vscroll = self.table.verticalScrollBar().value()
            self.table.setRowCount(0)
            mono_font = QFont("JetBrains Mono", 10)
            bold_mono = QFont("JetBrains Mono", 10, QFont.Weight.Bold)

            for pos_key in keys:
                pos = closed_positions[pos_key]
                row = self.table.rowCount()
                self.table.insertRow(row)

                # 0: Product
                prod_item = QTableWidgetItem(pos.product.value)
                prod_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                prod_item.setFont(bold_mono)
                self.table.setItem(row, 0, prod_item)

                # 1: Symbol
                sym_item = QTableWidgetItem(pos.symbol)
                sym_item.setFont(bold_mono)
                self.table.setItem(row, 1, sym_item)

                # 2: Closed Qty
                c_qty = max(pos.buy_qty, pos.sell_qty)
                qty_item = QTableWidgetItem(str(c_qty))
                qty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                qty_item.setFont(bold_mono)
                self.table.setItem(row, 2, qty_item)

                # 3: Avg Buy Price
                avg_buy = (pos.buy_value / pos.buy_qty) if pos.buy_qty > 0 else pos.avg_buy_price
                buy_p = f"{avg_buy:.2f}" if avg_buy > 0 else "-"
                buy_item = QTableWidgetItem(buy_p)
                buy_item.setFont(mono_font)
                buy_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, 3, buy_item)

                # 4: Avg Sell Price
                avg_sell = (pos.sell_value / pos.sell_qty) if pos.sell_qty > 0 else pos.avg_sell_price
                sell_p = f"{avg_sell:.2f}" if avg_sell > 0 else "-"
                sell_item = QTableWidgetItem(sell_p)
                sell_item.setFont(mono_font)
                sell_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, 4, sell_item)

                # 5: LTP
                ltp_p = f"{pos.current_ltp:.2f}" if pos.current_ltp > 0 else "-"
                ltp_item = QTableWidgetItem(ltp_p)
                ltp_item.setFont(bold_mono)
                ltp_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, 5, ltp_item)

                # 6: Realized P&L
                real_item = QTableWidgetItem(f"{pos.realized_pnl:+,.2f}")
                real_item.setFont(bold_mono)
                real_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                real_color = QColor("#00e676") if pos.realized_pnl > 0 else (QColor("#ff5252") if pos.realized_pnl < 0 else QColor("#8b96ad"))
                real_item.setForeground(real_color)
                self.table.setItem(row, 6, real_item)

                # 7: Status
                status_lbl = QLabel("CLOSED")
                status_lbl.setStyleSheet("color: #7d879e; font-size: 10px; font-weight: bold; letter-spacing: 0.5px;")
                status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setCellWidget(row, 7, status_lbl)

            self.table.verticalScrollBar().setValue(vscroll)

        # Update summary label
        sign = "+" if total_realized >= 0 else ""
        color = "#00e676" if total_realized >= 0 else "#ff5252"
        self.summary_lbl.setText(f"Total Closed P&L: ₹{sign}{total_realized:,.2f}")
        self.summary_lbl.setStyleSheet(f"font-weight: 700; color: {color}; font-size: 11px; font-family: 'JetBrains Mono', monospace;")
