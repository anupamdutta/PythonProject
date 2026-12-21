"""
Application QSS Themes: Dark Terminal Theme & Soft Fog-Grey Light Mode
Typography: JetBrains Mono, Consolas, monospace
"""

FONT_STACK = "'JetBrains Mono', 'Consolas', 'Courier New', monospace"

DARK_THEME_QSS = f"""
QMainWindow, QDialog {{
    background-color: #0d1017;
    color: #e6edf3;
    font-family: {FONT_STACK};
}}

QWidget {{
    color: #e6edf3;
    font-family: {FONT_STACK};
}}

QToolTip {{
    background-color: #161b26;
    color: #f5f7fa;
    border: 1px solid #388bfd;
    padding: 4px 8px;
    border-radius: 4px;
    font-family: {FONT_STACK};
    font-size: 11px;
}}

QFrame#TopHeaderBar, QFrame#MetricCard {{
    background-color: #131722;
    border: 1px solid #222938;
    border-radius: 6px;
}}

QLabel#MetricTitle {{
    color: #8b96ad;
    font-size: 9px;
    font-weight: 800;
    letter-spacing: 0.5px;
}}

QLabel#MetricValue {{
    color: #f5f7fa;
    font-size: 14px;
    font-weight: 700;
    font-family: {FONT_STACK};
}}

QLabel#PositiveMTM {{
    color: #00e676;
    font-size: 14px;
    font-weight: 800;
    font-family: {FONT_STACK};
}}

QLabel#NegativeMTM {{
    color: #ff5252;
    font-size: 14px;
    font-weight: 800;
    font-family: {FONT_STACK};
}}

QLabel#EscBadge {{
    background-color: #3a181c;
    color: #ff8a80;
    border: 1px solid #7f2a32;
    border-radius: 4px;
    padding: 3px 8px;
    font-size: 10px;
    font-weight: 700;
}}

QLabel#StatusPillLive {{
    background-color: #102a1e;
    color: #00e676;
    border: 1px solid #1e523a;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 800;
}}

QLabel#StatusPillSim {{
    background-color: #2c2310;
    color: #ffb74d;
    border: 1px solid #5c481d;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 800;
}}

QRadioButton::indicator, QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid #4b5873;
    background-color: #131722;
}}

QRadioButton::indicator {{
    border-radius: 8px;
}}

QCheckBox::indicator {{
    border-radius: 3px;
}}

QRadioButton::indicator:checked {{
    background-color: #388bfd;
    border: 2px solid #93c5fd;
}}

QCheckBox::indicator:checked {{
    background-color: #ffb74d;
    border: 1px solid #ffd580;
}}

QPushButton {{
    background-color: #1c2230;
    color: #e6edf3;
    border: 1px solid #2d364a;
    border-radius: 4px;
    padding: 5px 10px;
    font-weight: 700;
    font-size: 11px;
    font-family: {FONT_STACK};
}}

QPushButton:hover {{
    background-color: #262e40;
    border-color: #3d4963;
}}

QPushButton#SecondaryBtn {{
    background-color: #191f2c;
    color: #c9d1d9;
    border: 1px solid #2b3447;
}}

QPushButton#SecondaryBtn:hover {{
    background-color: #232b3d;
}}

QPushButton#BuyBtn {{
    background-color: #008952;
    color: #ffffff;
    border: 1px solid #00b36b;
    font-weight: 800;
}}

QPushButton#BuyBtn:hover {{
    background-color: #00a362;
}}

QPushButton#SellBtn, QPushButton#ExitAllBtn {{
    background-color: #c62828;
    color: #ffffff;
    border: 1px solid #ef5350;
    font-weight: 800;
}}

QPushButton#SellBtn:hover, QPushButton#ExitAllBtn:hover {{
    background-color: #d32f2f;
}}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: #131722;
    color: #f5f7fa;
    border: 1px solid #2a3244;
    border-radius: 4px;
    padding: 4px 8px;
    font-family: {FONT_STACK};
    font-size: 11px;
}}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border-color: #388bfd;
}}

QComboBox QAbstractItemView {{
    background-color: #161b26;
    color: #f5f7fa;
    selection-background-color: #264f78;
    font-family: {FONT_STACK};
}}

QTabWidget::pane {{
    border: 1px solid #222938;
    background-color: #11151f;
    border-radius: 4px;
}}

QTabBar::tab {{
    background-color: #161b26;
    color: #8b96ad;
    padding: 7px 14px;
    border: 1px solid #222938;
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    font-weight: 700;
    font-size: 11px;
    font-family: {FONT_STACK};
}}

QTabBar::tab:selected {{
    background-color: #1c2333;
    color: #4fc3f7;
    border-top: 2px solid #388bfd;
}}

QTableWidget, QTableView {{
    background-color: #11151f;
    alternate-background-color: #151a26;
    color: #e6edf3;
    gridline-color: #1e2534;
    border: 1px solid #222938;
    font-family: {FONT_STACK};
    font-size: 11px;
    selection-background-color: #1f3352;
}}

QHeaderView::section {{
    background-color: #171c28;
    color: #9aa5bd;
    padding: 5px 6px;
    border: none;
    border-right: 1px solid #222938;
    border-bottom: 1px solid #222938;
    font-weight: 800;
    font-size: 10px;
    font-family: {FONT_STACK};
}}

QSplitter::handle {{
    background-color: #1d2433;
}}

QScrollBar:vertical, QScrollBar:horizontal {{
    background: #11151f;
    width: 8px;
    height: 8px;
}}

QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
    background: #2c3548;
    border-radius: 4px;
}}
"""

# Soft Fog-Grey Light Mode (Calm, anti-glare cool-grey canvas with crisp high-contrast dark ink)
SLATE_LIGHT_THEME_QSS = f"""
QMainWindow, QDialog {{
    background-color: #cfd6e0;
    color: #0f172a;
    font-family: {FONT_STACK};
}}

QWidget {{
    color: #0f172a;
    font-family: {FONT_STACK};
}}

QToolTip {{
    background-color: #1e293b;
    color: #f8fafc;
    border: 1px solid #475569;
    padding: 4px 8px;
    border-radius: 4px;
    font-family: {FONT_STACK};
    font-size: 11px;
}}

QFrame#TopHeaderBar, QFrame#MetricCard {{
    background-color: #e2e7ef;
    border: 1px solid #aeb8c7;
    border-radius: 6px;
}}

QLabel#MetricTitle {{
    color: #334155;
    font-size: 9px;
    font-weight: 800;
    letter-spacing: 0.5px;
}}

QLabel#MetricValue {{
    color: #0f172a;
    font-size: 14px;
    font-weight: 800;
    font-family: {FONT_STACK};
}}

QLabel#PositiveMTM {{
    color: #046c3b;
    font-size: 14px;
    font-weight: 800;
    font-family: {FONT_STACK};
}}

QLabel#NegativeMTM {{
    color: #b91c1c;
    font-size: 14px;
    font-weight: 800;
    font-family: {FONT_STACK};
}}

QLabel#EscBadge {{
    background-color: #f3d4d7;
    color: #88131d;
    border: 1px solid #d49ba1;
    border-radius: 4px;
    padding: 3px 8px;
    font-size: 10px;
    font-weight: 800;
}}

QLabel#StatusPillLive {{
    background-color: #cbe7d8;
    color: #065f35;
    border: 1px solid #88c4a4;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 800;
}}

QLabel#StatusPillSim {{
    background-color: #f0dfb9;
    color: #7c4600;
    border: 1px solid #cfa968;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 800;
}}

QRadioButton::indicator, QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid #64748b;
    background-color: #edf1f7;
}}

QRadioButton::indicator {{
    border-radius: 8px;
}}

QCheckBox::indicator {{
    border-radius: 3px;
}}

QRadioButton::indicator:checked {{
    background-color: #1d4ed8;
    border: 2px solid #93c5fd;
}}

QCheckBox::indicator:checked {{
    background-color: #b45309;
    border: 1px solid #78350f;
}}

QPushButton {{
    background-color: #dce2ec;
    color: #0f172a;
    border: 1px solid #9faac0;
    border-radius: 4px;
    padding: 5px 10px;
    font-weight: 700;
    font-size: 11px;
    font-family: {FONT_STACK};
}}

QPushButton:hover {{
    background-color: #cdd5e3;
    border-color: #7e8da6;
}}

QPushButton#SecondaryBtn {{
    background-color: #dde3ed;
    color: #0f172a;
    border: 1px solid #9faac0;
}}

QPushButton#SecondaryBtn:hover {{
    background-color: #cdd6e4;
}}

QPushButton#BuyBtn {{
    background-color: #0a7542;
    color: #ffffff;
    border: 1px solid #065730;
    font-weight: 800;
}}

QPushButton#BuyBtn:hover {{
    background-color: #086136;
}}

QPushButton#SellBtn, QPushButton#ExitAllBtn {{
    background-color: #c22525;
    color: #ffffff;
    border: 1px solid #961818;
    font-weight: 800;
}}

QPushButton#SellBtn:hover, QPushButton#ExitAllBtn:hover {{
    background-color: #a61d1d;
}}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: #edf1f7;
    color: #0f172a;
    border: 1px solid #9ca8bd;
    border-radius: 4px;
    padding: 4px 8px;
    font-family: {FONT_STACK};
    font-size: 11px;
}}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border-color: #1d4ed8;
    background-color: #f4f7fb;
}}

QComboBox QAbstractItemView {{
    background-color: #e8edf5;
    color: #0f172a;
    selection-background-color: #bfd0eb;
    selection-color: #0f172a;
    font-family: {FONT_STACK};
}}

QTabWidget::pane {{
    border: 1px solid #aeb8c7;
    background-color: #dfe4ed;
    border-radius: 4px;
}}

QTabBar::tab {{
    background-color: #cfd6e2;
    color: #334155;
    padding: 7px 14px;
    border: 1px solid #aeb8c7;
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    font-weight: 700;
    font-size: 11px;
    font-family: {FONT_STACK};
}}

QTabBar::tab:selected {{
    background-color: #e6ebf3;
    color: #1e40af;
    border-top: 2px solid #1d4ed8;
}}

QTableWidget, QTableView {{
    background-color: #eaeff6;
    alternate-background-color: #dfe5ef;
    color: #0f172a;
    gridline-color: #c2cbd9;
    border: 1px solid #aeb8c7;
    font-family: {FONT_STACK};
    font-size: 11px;
    selection-background-color: #c3d3ec;
    selection-color: #0f172a;
}}

QHeaderView::section {{
    background-color: #d2d9e5;
    color: #1e293b;
    padding: 5px 6px;
    border: none;
    border-right: 1px solid #aeb8c7;
    border-bottom: 1px solid #aeb8c7;
    font-weight: 800;
    font-size: 10px;
    font-family: {FONT_STACK};
}}

QSplitter::handle {{
    background-color: #b4becd;
}}

QScrollBar:vertical, QScrollBar:horizontal {{
    background: #d2d9e5;
    width: 8px;
    height: 8px;
}}

QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
    background: #94a1b5;
    border-radius: 4px;
}}
"""
