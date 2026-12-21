"""
Order Book Table Widget with Trigger Price, Product, Rejection Tooltips & Flicker-Free Updates
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView
)
from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtGui import QColor, QFont
from engine.models import Order, OrderStatus, OrderAction, OrderType


class OrdersWidget(QWidget):
    cancel_order_requested = pyqtSignal(str)  # order_id

    def __init__(self, parent=None):
        super().__init__(parent)
        self._last_sig = None
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        title = QLabel("ORDER BOOK")
        title.setStyleSheet("font-weight: 800; color: #8b96ad; font-size: 11px; letter-spacing: 0.8px;")
        layout.addWidget(title)

        self.table = QTableWidget()
        self.table.setColumnCount(11)
        self.table.setHorizontalHeaderLabels([
            "Time", "Order ID", "Prod", "Symbol", "Side", "Type", "Qty",
            "Trigger", "Price", "Status", "Action"
        ])
        self.table.setWordWrap(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        # Flexible interactive resizable headers
        header = self.table.horizontalHeader()
        header.setSectionsMovable(True)
        for i in range(11):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)

        self.table.setColumnWidth(0, 74)   # Time
        self.table.setColumnWidth(1, 102)  # Order ID
        self.table.setColumnWidth(2, 56)   # Prod
        self.table.setColumnWidth(3, 195)  # Symbol
        self.table.setColumnWidth(4, 56)   # Side
        self.table.setColumnWidth(5, 68)   # Type
        self.table.setColumnWidth(6, 66)   # Qty
        self.table.setColumnWidth(7, 82)   # Trigger
        self.table.setColumnWidth(8, 82)   # Price
        self.table.setColumnWidth(9, 96)   # Status
        self.table.setColumnWidth(10, 72)  # Action

        layout.addWidget(self.table)

    def update_orders(self, orders: list):
        # Skip rebuild if order book state hasn't changed (prevents 10x/sec Cancel button flicker)
        sig = tuple(
            (
                o.order_id,
                o.status.value,
                o.triggered,
                round(o.filled_price, 4),
                round(o.trigger_price, 4),
                round(o.attach_sl_trigger, 4),
                o.rejection_reason,
            )
            for o in orders
        )
        if sig == self._last_sig:
            return
        self._last_sig = sig

        self.table.setRowCount(0)
        mono_font = QFont("JetBrains Mono", 10)
        bold_mono = QFont("JetBrains Mono", 10, QFont.Weight.Bold)

        for order in orders:
            row = self.table.rowCount()
            self.table.insertRow(row)

            # 0: Time
            time_str = order.created_at.strftime("%H:%M:%S")
            time_item = QTableWidgetItem(time_str)
            time_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            time_item.setFont(mono_font)
            self.table.setItem(row, 0, time_item)

            # 1: Order ID
            id_item = QTableWidgetItem(order.order_id)
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            id_item.setFont(mono_font)
            self.table.setItem(row, 1, id_item)

            # 2: Product
            prod_item = QTableWidgetItem(order.product.value)
            prod_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            prod_item.setFont(mono_font)
            prod_item.setForeground(QColor("#8b96ad"))
            self.table.setItem(row, 2, prod_item)

            # 3: Symbol
            sym_item = QTableWidgetItem(order.symbol)
            sym_item.setFont(bold_mono)
            self.table.setItem(row, 3, sym_item)

            # 4: Side (BUY / SELL)
            side_item = QTableWidgetItem(order.action.value)
            side_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            side_color = QColor("#00e676") if order.action == OrderAction.BUY else QColor("#ff5252")
            side_item.setForeground(side_color)
            side_item.setFont(bold_mono)
            self.table.setItem(row, 4, side_item)

            # 5: Type
            type_item = QTableWidgetItem(order.order_type.value)
            type_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            type_item.setFont(bold_mono if order.order_type in (OrderType.SL, OrderType.SL_M) else mono_font)
            if order.order_type in (OrderType.SL, OrderType.SL_M):
                type_item.setForeground(QColor("#ffb74d"))
            self.table.setItem(row, 5, type_item)

            # 6: Qty (with lots x lot_size tooltip)
            qty_item = QTableWidgetItem(str(order.quantity))
            qty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            qty_item.setFont(mono_font)
            qty_item.setToolTip(f"{order.lots} lot(s) × {order.lot_size} = {order.quantity}")
            self.table.setItem(row, 6, qty_item)

            # 7: Trigger Price
            if order.trigger_price > 0:
                trig_str = f"{order.trigger_price:.2f}"
                trig_col = QColor("#ffb74d")
            elif order.attach_sl_trigger > 0:
                trig_str = f"SL@{order.attach_sl_trigger:.2f}"
                trig_col = QColor("#90caf9")
            else:
                trig_str = "-"
                trig_col = QColor("#64748b")
            trig_item = QTableWidgetItem(trig_str)
            trig_item.setFont(mono_font)
            trig_item.setForeground(trig_col)
            trig_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 7, trig_item)

            # 8: Price (Filled / Limit / MKT)
            if order.status == OrderStatus.COMPLETE:
                p_str = f"{order.filled_price:.2f}"
            elif order.price > 0:
                p_str = f"{order.price:.2f}"
            else:
                p_str = "MKT"
            price_item = QTableWidgetItem(p_str)
            price_item.setFont(mono_font)
            price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 8, price_item)

            # 9: Status
            if order.status == OrderStatus.PENDING and order.triggered:
                st_text = "TRIGGERED"
                st_color = QColor("#ff9100")
            elif order.status == OrderStatus.COMPLETE:
                st_text = order.status.value
                st_color = QColor("#00e676")
            elif order.status == OrderStatus.PENDING:
                st_text = order.status.value
                st_color = QColor("#ffb74d")
            else:
                st_text = order.status.value
                st_color = QColor("#ff5252")

            status_item = QTableWidgetItem(st_text)
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            status_item.setFont(bold_mono)
            status_item.setForeground(st_color)
            if order.rejection_reason:
                status_item.setToolTip(f"Reason: {order.rejection_reason}")
            self.table.setItem(row, 9, status_item)

            # 10: Action
            if order.status == OrderStatus.PENDING:
                cancel_btn = QPushButton("Cancel")
                cancel_btn.setStyleSheet(
                    "background-color: #2b1f0c; color: #ffb74d; font-size: 10px; "
                    "padding: 2px 6px; border: 1px solid #ffb74d; border-radius: 3px; font-weight: bold;"
                )
                cancel_btn.clicked.connect(lambda _, oid=order.order_id: self.cancel_order_requested.emit(oid))
                self.table.setCellWidget(row, 10, cancel_btn)
            else:
                dash_item = QTableWidgetItem("-")
                dash_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, 10, dash_item)
