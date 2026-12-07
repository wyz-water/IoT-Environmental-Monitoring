"""Shared v0.8 window. No overrides of QObject.connect/disconnect or metric."""
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QSpinBox, QPushButton, QLabel, QFrame, QTableView, QHeaderView,
    QAbstractItemView, QSizePolicy,
)
from PySide6.QtGui import QStandardItemModel, QStandardItem, QFont

from common.runtime_v08 import BrokerSession, METRICS, NAMES, UNITS, COLORS

STYLE = """
QWidget { color:#20354A; font-family:'Microsoft YaHei UI','Segoe UI'; font-size:13px; }
QMainWindow,QWidget#surface {background:#F0F4F8;}
QFrame#panel { background:#FFFFFF; border:1px solid #DCE5ED; border-radius:9px; }
QLabel#heading {font-size:25px;font-weight:700;color:#17344A;}
QLabel#eyebrow {font-size:11px;font-weight:600;color:#557286;}
QLabel#subtitle {color:#61788B;font-size:12px;}
QLabel#section {font-size:15px;font-weight:600;color:#17344A;}
QLabel#cardTitle {font-size:12px;color:#61788B;}
QLabel#cardValue {font-size:24px;font-weight:700;color:#17344A;}
QLabel#cardDetail {font-size:11px;color:#61788B;}
QLineEdit,QSpinBox,QComboBox,QDateEdit {
 background:white;border:1px solid #CCD8E3;border-radius:5px;padding:6px;min-height:23px;
 selection-background-color:#237D85;
}
QLineEdit:focus,QSpinBox:focus,QComboBox:focus,QDateEdit:focus {border:1px solid #237D85;}
QPushButton {background:#166F78;color:white;border:1px solid #166F78;border-radius:5px;
 padding:7px 12px;min-height:22px;font-weight:600;}
QPushButton:hover {background:#125C64;}
QPushButton:pressed {background:#0C4952;}
QPushButton[role="secondary"] {background:white;color:#28516A;border:1px solid #CAD8E3;}
QPushButton[role="secondary"]:hover {background:#EAF1F6;}
QPushButton[role="danger"] {background:#FFF4F0;color:#A44435;border:1px solid #E7C4BA;}
QPushButton:disabled {background:#E6EDF2;color:#8B9DAD;border-color:#E0E7ED;}
QTableView,QPlainTextEdit {background:white;alternate-background-color:#F4F8FB;
 border:1px solid #DCE5ED;border-radius:5px;gridline-color:#E7EDF2;
 selection-background-color:#D5EAE9;selection-color:#17344A;}
QHeaderView::section {background:#E8EFF5;color:#35536B;border:0;
 border-bottom:1px solid #DCE5ED;padding:7px;font-weight:600;}
QTabWidget::pane {border:1px solid #DCE5ED;border-radius:7px;background:white;top:-1px;}
QTabBar::tab {background:#E5EDF3;color:#486378;padding:8px 17px;margin-right:3px;
 border-top-left-radius:5px;border-top-right-radius:5px;}
QTabBar::tab:selected {background:#FFFFFF;color:#166F78;font-weight:700;}
QProgressBar {border:1px solid #DCE5ED;border-radius:5px;background:#EAF0F5;
 color:#17344A;text-align:center;min-height:16px;}
QProgressBar::chunk {background:#26878A;border-radius:4px;}
QScrollArea {border:0;background:white;}
QToolTip {background:#FFFFFF;color:#20354A;border:1px solid #CCD8E3;padding:4px;}
"""


def text_label(text="", name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text, role="primary"):
    w = QPushButton(text)
    w.setProperty("role", role)
    return w


def panel():
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(12, 10, 12, 10)
    layout.setSpacing(7)
    return frame, layout


class StatCard(QFrame):
    def __init__(self, title, value="—", detail="", color=None):
        super().__init__()
        self.setObjectName("panel")
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 10, 14, 10)
        box.setSpacing(2)
        self.value_label = text_label(value, "cardValue")
        if color:
            self.value_label.setStyleSheet(f"color:{color};")
        self.detail_label = text_label(detail, "cardDetail")
        box.addWidget(text_label(title, "cardTitle"))
        box.addWidget(self.value_label)
        box.addWidget(self.detail_label)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def update_value(self, value, detail=None):
        self.value_label.setText(str(value))
        if detail is not None:
            self.detail_label.setText(str(detail))


def table_view():
    table = QTableView()
    table.setModel(QStandardItemModel(table))
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setAlternatingRowColors(True)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(29)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.horizontalHeader().setMinimumSectionSize(50)
    return table


def fill_table(table, headers, rows, widths=None):
    model = table.model()
    model.clear()
    model.setColumnCount(len(headers))
    model.setHorizontalHeaderLabels(list(headers))
    for row in rows:
        model.appendRow([QStandardItem(str(x)) for x in row])
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    if widths:
        for col, width in widths.items():
            if col < len(headers):
                header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
                table.setColumnWidth(col, width)


class Window(QMainWindow):
    """Single closeEvent implementation; workers never call any Qt method."""
    def __init__(self, title, section, subtitle):
        super().__init__()
        self.setWindowTitle(title)
        self.resize(1220, 820)
        self.setMinimumSize(900, 620)
        self.session = BrokerSession()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="iot-v08")
        self.pending_job = None
        self.pending_kind = None
        self.close_requested = False
        self.shutdown_done = False
        self.connection_error = ""
        central = QWidget()
        central.setObjectName("surface")
        self.setCentralWidget(central)
        self.body = QVBoxLayout(central)
        self.body.setContentsMargins(20, 15, 20, 15)
        self.body.setSpacing(9)
        top = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.addWidget(text_label("ENVIRONMENTAL MONITORING  /  " + section, "eyebrow"))
        heading.addWidget(text_label(title, "heading"))
        heading.addWidget(text_label(subtitle, "subtitle", True))
        top.addLayout(heading, 1)
        top.addWidget(text_label("v0.8  ·  MQTT 3.1.1", "eyebrow"))
        self.body.addLayout(top)

        frame, controls = panel()
        line = QHBoxLayout()
        self.host = QLineEdit("127.0.0.1")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(1883)
        self.port.setFixedWidth(92)
        self.user = QLineEdit()
        self.user.setPlaceholderText("用户名（可选）")
        self.password = QLineEdit()
        self.password.setPlaceholderText("密码")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.connect_button = button("连接 Broker")
        self.disconnect_button = button("断开", "secondary")
        self.disconnect_button.setEnabled(False)
        line.addWidget(text_label("Broker"))
        for item in (self.host, self.port, self.user, self.password,
                     self.connect_button, self.disconnect_button):
            line.addWidget(item, 1 if item in (self.host, self.user, self.password) else 0)
        controls.addLayout(line)
        self.status_label = text_label("● 未连接", "subtitle")
        controls.addWidget(self.status_label)
        self.body.addWidget(frame)
        self.disconnect_button.clicked.connect(self.disconnect_mqtt)
        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(150)
        self.poll_timer.timeout.connect(self.poll_state)
        self.poll_timer.start()

    @property
    def connected(self):
        return self.session.ready()

    def connect_mqtt(self, subscribe=False, handler=None):
        self.connection_error = ""
        try:
            self.session.start(self.host.text(), self.port.value(), self.user.text().strip(),
                               self.password.text(), subscribe, handler)
            self.render_connection()
        except Exception as exc:
            self.connection_error = "连接异常：" + str(exc)
            self.render_connection()

    def disconnect_mqtt(self):
        self.connection_error = ""
        self.before_disconnect()
        try:
            self.session.stop()
        except Exception as exc:
            self.connection_error = "断开异常：" + str(exc)
        self.render_connection()

    def before_disconnect(self):
        pass

    def render_connection(self):
        state = self.session.state()
        active = self.session.client() is not None
        self.connect_button.setEnabled(not active and not self.close_requested)
        self.disconnect_button.setEnabled(active and not self.close_requested)
        for field in (self.host, self.port, self.user, self.password):
            field.setEnabled(not active and not self.close_requested)
        color = {"ready": "#16877B", "connecting": "#AA7329", "error": "#A44435"}.get(state.phase, "#61788B")
        self.status_label.setStyleSheet("color:" + color + ";font-weight:600;")
        detail = self.connection_error or state.detail
        if self.close_requested:
            detail = "正在结束后台任务，完成后自动关闭"
        self.status_label.setText("● " + detail + (f"  |  处理异常 {state.errors}" if state.errors else ""))

    def start_task(self, kind, function):
        if self.pending_job is not None or self.close_requested:
            return False
        self.pending_kind = kind
        self.pending_job = self.pool.submit(function)
        return True

    def poll_state(self):
        if self.shutdown_done:
            return
        self.render_connection()
        future = self.pending_job
        if future is not None and future.done():
            kind = self.pending_kind
            self.pending_job = self.pending_kind = None
            if not self.close_requested:
                try:
                    self.task_result(kind, future.result())
                except Exception as exc:
                    self.task_error(kind, str(exc))
        if self.close_requested:
            if self.pending_job is None:
                self.close()
            return
        self.refresh_view()

    def task_result(self, kind, result):
        pass

    def task_error(self, kind, error):
        self.status_label.setText("任务失败：" + error)

    def refresh_view(self):
        pass

    def request_task_stop(self):
        pass

    def closeEvent(self, event):
        if self.shutdown_done:
            event.accept()
            return
        self.close_requested = True
        self.request_task_stop()
        if self.pending_job is not None and not self.pending_job.done():
            self.status_label.setText("正在结束后台任务，完成后自动关闭")
            event.ignore()
            return
        self.poll_timer.stop()
        try:
            self.session.stop()
        except Exception as exc:
            # No exception may escape into Qt's native close callback.
            print("MQTT shutdown:", exc, flush=True)
        finally:
            self.pool.shutdown(wait=True, cancel_futures=True)
            self.shutdown_done = True
            event.accept()


def run(window_class):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(STYLE)
    window = window_class()
    window.show()
    return app.exec()
