STYLE = """
QWidget {font-family: 'Segoe UI'; font-size: 10pt; color: #253b49;}
QMainWindow, QDialog {background: #f3f6f8;}
QLabel {background: transparent;}
QLabel#pageTitle {font-size: 20pt; font-weight: 700; color: #12394a; padding-bottom: 8px;}
QLabel#metric {font-size: 24pt; font-weight: 700; color: #087e8b; padding: 10px 0;}
QLabel#reportPeriod {color: #284b5a; font-weight: 600; padding: 4px 0;}
QLabel#reportMessage {color: #98400e; background: #fff3e5; padding: 5px 8px; border-radius: 4px;}
QLabel#reportGroup {color: #244655; font-weight: 700;}
QPushButton#reportPreset {font-weight: 700;}
QPushButton#reportPreset:checked {background: #dceff0; border-color: #5c9fa8; color: #075562;}
QWidget#reportOverview {background: #f3f6f8;}
QFrame#metricCard {background: #fff; border: 1px solid #cbdde2; border-radius: 8px;}
QFrame#metricCard:hover, QFrame#metricCard:focus {border-color: #16808e;}
QFrame#metricCard[tone="warning"] {background: #fff3e7; border-color: #dc9c68;}
QFrame#metricCard[tone="danger"] {background: #fff0ef; border-color: #df9290;}
QLabel#metricName {color: #294b59; font-size: 9pt; font-weight: 700;}
QLabel#metricValue {color: #086571; font-size: 16pt; font-weight: 700;}
QFrame#metricCard[tone="warning"] QLabel#metricValue {color: #a74c16;}
QFrame#metricCard[tone="danger"] QLabel#metricValue {color: #a12f2d;}
QLabel#metricDetail {color: #3d5968; font-size: 8pt;}
QFrame#chartCard, QFrame#reportAlert {background: white; border: 1px solid #d0e0e5; border-radius: 7px;}
QLabel#reportEmpty {background: #f2f7f8; color: #395867; font-size: 11pt; border-radius: 6px; padding: 16px;}
QLabel#reportTotals {background: #e8f3f4; color: #184b56; border-radius: 5px; font-weight: 700; padding: 9px;}
QLabel#totalLabel {font-size: 11pt; font-weight: 600; color: #075e6c; padding: 12px; background: #e4f4f3; border-radius: 6px;}
QLabel[muted="true"] {color: #667d8b; font-size: 9pt;}
QFrame#sidebar {background: #113647;}
QFrame#sidebar QLabel {color: #eef7fa;}
QLabel#brand {font-size: 22pt; font-weight: 800; letter-spacing: 2px;}
QLabel#sideSubtitle {font-size: 8pt; color: #8eb4c3; letter-spacing: 2px;}
QLabel#sideUser {padding: 16px 0; color: #c8dde4;}
QListWidget#navigation {background: transparent; border: none; outline: none; color: #c5dce5; min-width: 0;}
QListWidget#navigation::item {padding: 10px 9px; border-radius: 6px; margin-bottom: 4px;}
QListWidget#navigation::item:selected {background: #087f8d; color: white; font-weight: 600;}
QListWidget#navigation::item:hover {background: #205167;}
QListWidget#navigation QScrollBar:horizontal {height: 0px;}
QPushButton {background: white; border: 1px solid #cbd9e1; border-radius: 5px; padding: 8px 12px; min-height: 20px;}
QPushButton:hover {background: #eaf4f6; border-color: #7bbbc2;}
QPushButton:pressed {background: #d4e9ed;}
QPushButton[primary="true"] {background: #087f8d; color: white; border-color: #087f8d; font-weight: 600;}
QPushButton[primary="true"]:hover {background: #066b77;}
QPushButton:disabled {color: #97a8b2; background: #e8eef1; border-color: #d9e2e7;}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTextEdit {background: white; border: 1px solid #cbd9e1; border-radius: 4px; padding: 7px; min-height: 20px; selection-background-color: #087f8d;}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {border-color: #087f8d;}
QTableWidget {background: white; alternate-background-color: #f5f9fb; border: 1px solid #dbe5eb; border-radius: 4px; gridline-color: #e7edf1; selection-background-color: #d6eeef; selection-color: #12394a;}
QHeaderView::section {background: #eaf0f4; color: #3b5666; padding: 10px 8px; border: none; border-right: 1px solid #dce6ec; font-weight: 600; text-align: left;}
QTabWidget::pane {border: 1px solid #dbe5eb; background: #f9fbfc; border-radius: 4px;}
QTabBar::tab {background: #e8eff3; padding: 11px 16px; margin-right: 3px; color: #536c7b; font-weight: 600;}
QTabBar::tab:selected {background: white; color: #087f8d; border-bottom: 3px solid #087f8d;}
QGroupBox {background: white; border: 1px solid #dbe5eb; border-radius: 7px; margin-top: 12px; padding: 18px 12px 5px;}
QGroupBox::title {subcontrol-origin: margin; left: 13px; padding: 0 5px; color: #667d8b;}
QStatusBar {background: #edf3f6; color: #667d8b; font-size: 8pt;}
QLabel#repairTitle {font-size: 17px; font-weight: 700; color: #173d4f;}
QLabel#repairBadge {background: #dfeff5; color: #18495d; padding: 5px 8px; border-radius: 5px; font-weight: 700;}
QLabel#repairBadge[tone="done"] {background: #d6f5e3; color: #0d6240;}
QLabel#repairBadge[tone="late"] {background: #fee5e2; color: #9c312c;}
QLabel#repairStep {padding: 5px 3px; border-radius: 4px; background: #e8eef2; color: #3c5968; font-size: 11px;}
QLabel#repairStep[step="done"] {background: #d9f4e5; color: #106041;}
QLabel#repairStep[step="current"] {background: #087684; color: white; font-weight: 700;}
QLabel#repairInfo {color: #324e5d;}
QLabel#repairNotice {background: #fff0d9; color: #723c09; padding: 5px; border-radius: 4px;}
QFrame#repairMoney {border: 1px solid #bdd6dc; border-radius: 5px; background: #eaf5f5;}
QLabel#repairMoneyTitle {color: #324e5d; font-size: 11px;}
QLabel#repairMoneyValue {font-weight: 600;}
QLabel#repairMoneyTotal {color: #0a5f6b; font-size: 16px; font-weight: 700;}
QPushButton#repairCancel {color: #a03332; border-color: #e8b7b2; background: #fff3f2;}
QPushButton#repairCancel:hover {background: #ffe5e3;}
QTabWidget#repairTabs QTabBar::tab {padding: 6px 8px;}
QTabWidget#repairTabs QHeaderView::section {padding: 4px; font-size: 11px;}
QProgressBar#repairProgress {border: 1px solid #b1cbd0; border-radius: 4px; text-align: center;}
QProgressBar#repairProgress::chunk {background: #9fdecf; border-radius: 3px;}
QDialogButtonBox QPushButton[primary="true"] {background: #087f8d; color: white; border-color: #087f8d; font-weight: 600; padding: 8px 20px;}
QDialogButtonBox QPushButton[primary="true"]:hover {background: #066b77;}
"""
