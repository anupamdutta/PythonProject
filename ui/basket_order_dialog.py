"""
Multi-Leg Basket Order Dialog (supports LIMIT & MARKET orders, BUY legs executed first)
"""
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QHeaderView,
    QAbstractItemView, QMessageBox, QCompleter
)
from PyQt6.QtCore import Qt, pyqtSignal
from engine.models import OrderAction, OrderType, ProductType, resolve_lot_size


class BasketOrderDialog(QDialog):
    basket_submitted = pyqtSignal(list)  # list of leg dicts

    def __init__(self, all_symbols=None, instrument_lookup=None, quotes=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Basket Order (Multi-Leg)")
        self.resize(980, 440)
        self.all_symbols = all_symbols or []
        self.instrument_lookup = instrument_lookup or {}
        self.quotes = quotes or {}
        self._init_ui()
        # Start with 2 legs (e.g., Buy Hedge + Sell Option)
        self._add_leg_row(default_action="BUY")
        self._add_leg_row(default_action="SELL")

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("MULTI-LEG BASKET ORDER")
        title.setStyleSheet("font-weight: 800; font-size: 13px; color: #388bfd; letter-spacing: 0.6px;")
        hint = QLabel("BUY legs execute before SELL legs for hedge margin benefit.")
        hint.setStyleSheet("color: #8b96ad; font-size: 11px;")
        header.addWidget(title)
        header.addSpacing(12)
        header.addWidget(hint)
        header.addStretch()

        self.add_leg_btn = QPushButton("+ Add Leg")
        self.add_leg_btn.setObjectName("SecondaryBtn")
        self.add_leg_btn.clicked.connect(lambda: self._add_leg_row(default_action="BUY"))
        header.addWidget(self.add_leg_btn)
        layout.addLayout(header)

        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "Exch", "Symbol", "Side", "Product", "Order Type", "Lots", "Qty", "Limit Price (₹)", ""
        ])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in range(2, 9):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)

        self.table.setColumnWidth(0, 74)
        self.table.setColumnWidth(2, 82)
        self.table.setColumnWidth(3, 86)
        self.table.setColumnWidth(4, 96)
        self.table.setColumnWidth(5, 70)
        self.table.setColumnWidth(6, 70)
        self.table.setColumnWidth(7, 120)
        self.table.setColumnWidth(8, 44)
        layout.addWidget(self.table)

        footer = QHBoxLayout()
        self.summary_lbl = QLabel("Legs: 0")
        self.summary_lbl.setStyleSheet("font-weight: 700; color: #e2e6f0; font-size: 11px;")
        footer.addWidget(self.summary_lbl)
        footer.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryBtn")
        cancel_btn.clicked.connect(self.reject)

        self.place_btn = QPushButton("Place Basket Order")
        self.place_btn.setStyleSheet("""
            QPushButton {
                background-color: #1d4ed8; color: #ffffff; font-weight: 800;
                padding: 7px 18px; border-radius: 4px; font-size: 12px;
            }
            QPushButton:hover { background-color: #2563eb; }
        """)
        self.place_btn.clicked.connect(self._on_place_basket)

        footer.addWidget(cancel_btn)
        footer.addWidget(self.place_btn)
        layout.addLayout(footer)

    def _add_leg_row(self, default_action="BUY"):
        row = self.table.rowCount()
        self.table.insertRow(row)

        exch_cb = QComboBox()
        exch_cb.addItems(["NFO", "BFO", "MCX"])

        sym_edit = QLineEdit()
        sym_edit.setPlaceholderText("e.g. NIFTY26N0924900CE")
        if self.all_symbols:
            completer = QCompleter(self.all_symbols, sym_edit)
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            completer.setFilterMode(Qt.MatchFlag.MatchContains)
            sym_edit.setCompleter(completer)

        side_cb = QComboBox()
        side_cb.addItems(["BUY", "SELL"])
        side_cb.setCurrentText(default_action)

        prod_cb = QComboBox()
        prod_cb.addItems(["NRML", "MIS"])

        type_cb = QComboBox()
        type_cb.addItems(["LIMIT", "MARKET"])

        lots_sb = QSpinBox()
        lots_sb.setRange(1, 500)
        lots_sb.setValue(1)

        qty_lbl = QLabel("1")
        qty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        price_sb = QDoubleSpinBox()
        price_sb.setRange(0.0, 1000000.0)
        price_sb.setDecimals(2)
        price_sb.setSingleStep(0.05)

        del_btn = QPushButton("✕")
        del_btn.setStyleSheet("color: #ff5252; font-weight: bold;")

        def sync_row():
            sym = sym_edit.text().strip().upper()
            exch = exch_cb.currentText()
            meta = self.instrument_lookup.get(f"{exch}:{sym}") or self.instrument_lookup.get(sym)
            if meta and meta.get("exchange") in ("NFO", "BFO", "MCX"):
                exch = meta["exchange"]
                if exch_cb.currentText() != exch:
                    exch_cb.setCurrentText(exch)
            raw_lot = meta.get("lot", 1) if meta else 1
            lot_size = resolve_lot_size(sym, exch, raw_lot) if sym else 1
            qty_lbl.setText(str(lots_sb.value() * lot_size))
            is_limit = type_cb.currentText() == "LIMIT"
            price_sb.setEnabled(is_limit)
            if is_limit and price_sb.value() == 0.0 and sym in self.quotes:
                q = self.quotes[sym]
                if q.ltp > 0:
                    price_sb.setValue(q.ltp)
            self._update_summary()

        sym_edit.editingFinished.connect(sync_row)
        exch_cb.currentTextChanged.connect(sync_row)
        type_cb.currentTextChanged.connect(sync_row)
        lots_sb.valueChanged.connect(sync_row)
        price_sb.valueChanged.connect(self._update_summary)
        side_cb.currentTextChanged.connect(self._update_summary)
        del_btn.clicked.connect(lambda: self._remove_row_for_widget(del_btn))

        self.table.setCellWidget(row, 0, exch_cb)
        self.table.setCellWidget(row, 1, sym_edit)
        self.table.setCellWidget(row, 2, side_cb)
        self.table.setCellWidget(row, 3, prod_cb)
        self.table.setCellWidget(row, 4, type_cb)
        self.table.setCellWidget(row, 5, lots_sb)
        self.table.setCellWidget(row, 6, qty_lbl)
        self.table.setCellWidget(row, 7, price_sb)
        self.table.setCellWidget(row, 8, del_btn)

        self._update_summary()

    def _remove_row_for_widget(self, btn):
        for r in range(self.table.rowCount()):
            if self.table.cellWidget(r, 8) is btn:
                self.table.removeRow(r)
                break
        self._update_summary()

    def _update_summary(self):
        count = self.table.rowCount()
        buys = 0
        sells = 0
        for r in range(count):
            side_cb = self.table.cellWidget(r, 2)
            if side_cb:
                if side_cb.currentText() == "BUY":
                    buys += 1
                else:
                    sells += 1
        self.summary_lbl.setText(f"Legs: {count}  (BUY: {buys} | SELL: {sells})")

    def _on_place_basket(self):
        legs = []
        for r in range(self.table.rowCount()):
            exch = self.table.cellWidget(r, 0).currentText()
            sym = self.table.cellWidget(r, 1).text().strip().upper()
            side_str = self.table.cellWidget(r, 2).currentText()
            prod_str = self.table.cellWidget(r, 3).currentText()
            type_str = self.table.cellWidget(r, 4).currentText()
            lots = self.table.cellWidget(r, 5).value()
            price = self.table.cellWidget(r, 7).value()

            if not sym:
                QMessageBox.warning(self, "Missing Symbol", f"Please enter a symbol for leg #{r + 1}.")
                return

            if type_str == "LIMIT" and price <= 0:
                QMessageBox.warning(self, "Invalid Limit Price", f"Please enter a valid Limit Price (> 0) for leg #{r + 1} ({sym}).")
                return

            meta = self.instrument_lookup.get(f"{exch}:{sym}") or self.instrument_lookup.get(sym)
            raw_lot = meta.get("lot", 1) if meta else 1
            lot_size = resolve_lot_size(sym, exch, raw_lot)

            legs.append({
                "symbol": sym,
                "exchange": exch,
                "action": OrderAction.BUY if side_str == "BUY" else OrderAction.SELL,
                "product": ProductType.MIS if prod_str == "MIS" else ProductType.NRML,
                "order_type": OrderType.LIMIT if type_str == "LIMIT" else OrderType.MARKET,
                "lots": lots,
                "lot_size": lot_size,
                "price": price if type_str == "LIMIT" else 0.0,
            })

        if not legs:
            QMessageBox.warning(self, "Empty Basket", "Add at least one leg to place a basket order.")
            return

        self.basket_submitted.emit(legs)
        self.accept()
