import uuid
import paho.mqtt.client as mqtt
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QSpinBox, QPushButton, QLabel
)
from common.protocol_v02 import decode

COLORS = {"temperature": "#E58A35", "humidity": "#3284D6", "pressure": "#159A8C"}
NAMES = {"temperature": "温度", "humidity": "湿度", "pressure": "气压"}
UNITS = {"temperature": "℃", "humidity": "% RH", "pressure": "hPa"}

def pressure_to_hpa(value):
    """Normalize display-only pressure values to hPa; stored/published data are untouched."""
    if value is None:
        return None
    value = float(value)
    # Some earlier GUI builds plotted kPa while the project data contract is hPa.
    # Atmospheric pressure near 1 is interpreted as kPa and converted for display.
    return value * 1000.0 if 0 < abs(value) < 10 else value

STYLE = """
QWidget {background:#F4F6FA;color:#172B4D;font-family:'Microsoft YaHei UI','Segoe UI';font-size:13px;}
QLineEdit,QSpinBox,QPlainTextEdit,QTableWidget {background:white;border:1px solid #CBD5E1;border-radius:5px;padding:5px;}
QPushButton {background:#2563EB;color:white;border:0;border-radius:5px;padding:8px 15px;}
QPushButton:disabled {background:#CBD5E1;color:#64748B;}
QLabel#heading {font-size:25px;font-weight:bold;}
QLabel#status {color:#2563EB;font-weight:bold;}
"""

class Events(QObject):
    message = Signal(object)
    status = Signal(str)
    ready = Signal(bool)
    progress = Signal(int, int)
    finished = Signal(str)
    loaded = Signal(object)

class Window(QMainWindow):
    def __init__(self, title):
        super().__init__()
        self.setWindowTitle(title)
        self.resize(1100, 760)
        self.events = Events()
        self.client = None
        self.connected = False
        self.body = QVBoxLayout()
        central = QWidget()
        central.setLayout(self.body)
        self.setCentralWidget(central)
        self.body.setContentsMargins(24, 20, 24, 20)

        heading = QLabel(title)
        heading.setObjectName("heading")
        self.body.addWidget(heading)

        bar = QHBoxLayout()
        self.host = QLineEdit("127.0.0.1")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(1883)
        self.user = QLineEdit()
        self.user.setPlaceholderText("用户名（可选）")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("密码")
        self.connect_button = QPushButton("连接")
        self.disconnect_button = QPushButton("断开")
        self.disconnect_button.setEnabled(False)
        for widget in [QLabel("Broker"), self.host, self.port, self.user,
                       self.password, self.connect_button, self.disconnect_button]:
            bar.addWidget(widget)
        self.body.addLayout(bar)

        self.status = QLabel("未连接")
        self.status.setObjectName("status")
        self.body.addWidget(self.status)
        self.events.status.connect(self.status.setText)
        self.events.ready.connect(self.set_ready)
        self.disconnect_button.clicked.connect(self.disconnect)

    def set_ready(self, ready):
        self.connected = ready
        self.connect_button.setEnabled(not ready and self.client is None)
        self.disconnect_button.setEnabled(self.client is not None)

    def connect_mqtt(self, subscribe=False, handler=None):
        if self.client is not None:
            return
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="gui-" + uuid.uuid4().hex[:12],
            protocol=mqtt.MQTTv311
        )
        if self.user.text().strip():
            client.username_pw_set(self.user.text().strip(), self.password.text())

        def on_connect(c, userdata, flags, reason_code, properties):
            if reason_code.is_failure:
                self.events.status.emit("连接失败：" + str(reason_code))
                self.events.ready.emit(False)
                return
            if subscribe:
                result, _mid = c.subscribe("iot/environment/#", qos=1)
                if result != mqtt.MQTT_ERR_SUCCESS:
                    self.events.status.emit("订阅请求失败：" + str(result))
                    self.events.ready.emit(False)
            else:
                self.events.ready.emit(True)
                self.events.status.emit("已连接")

        def on_subscribe(c, userdata, mid, reason_codes, properties):
            ok = bool(reason_codes) and not any(code.is_failure for code in reason_codes)
            self.events.ready.emit(ok)
            self.events.status.emit("订阅就绪" if ok else "订阅失败")

        def on_disconnect(c, userdata, disconnect_flags, reason_code, properties):
            self.events.ready.emit(False)
            self.events.status.emit("连接已断开")

        def on_message(c, userdata, message):
            try:
                row = decode(message.topic, message.payload)
                if handler:
                    handler(row)
                self.events.message.emit(row)
            except Exception as exc:
                self.events.status.emit("处理失败：" + str(exc))

        client.on_connect = on_connect
        client.on_subscribe = on_subscribe
        client.on_disconnect = on_disconnect
        client.on_message = on_message
        self.client = client
        self.connect_button.setEnabled(False)
        self.disconnect_button.setEnabled(True)
        self.status.setText("正在连接…")
        try:
            client.connect_async(self.host.text().strip(), self.port.value(), 60)
            client.loop_start()
        except Exception as exc:
            self.disconnect()
            self.status.setText("连接异常：" + str(exc))

    def disconnect(self):
        client = self.client
        self.client = None
        self.connected = False
        if client is not None:
            try:
                client.disconnect()
            finally:
                client.loop_stop()
        self.connect_button.setEnabled(True)
        self.disconnect_button.setEnabled(False)
        self.status.setText("未连接")

    def closeEvent(self, event):
        self.disconnect()
        super().closeEvent(event)

def run(window_class):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = window_class()
    window.show()
    return app.exec()
