import threading
from PySide6.QtWidgets import (
    QHBoxLayout, QPushButton, QLabel, QFileDialog, QSpinBox,
    QTableWidget, QTableWidgetItem, QProgressBar, QPlainTextEdit
)
from common.gui_v04 import Window, run, NAMES
from common.data_reader import read_dataset
from common.protocol_v02 import encode

class Publisher(Window):
    def __init__(self):
        super().__init__("环境监测 · 数据发布中心")
        self.rows = []
        self.worker = None
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.connect_button.clicked.connect(lambda: self.connect_mqtt())

        bar = QHBoxLayout()
        self.choose = QPushButton("选择数据目录")
        self.choose.clicked.connect(self.load)
        self.path = QLabel("请选择包含三个 TXT 文件的目录")
        self.interval = QSpinBox()
        self.interval.setRange(0, 10000)
        self.interval.setValue(100)
        self.interval.setSuffix(" ms")
        self.start = QPushButton("开始回放")
        self.start.clicked.connect(self.publish)
        self.hold = QPushButton("暂停 / 恢复")
        self.hold.clicked.connect(self.toggle)
        self.cancel = QPushButton("停止")
        self.cancel.clicked.connect(self.stop_playback)
        for widget in [self.choose, self.path, QLabel("间隔"), self.interval,
                       self.start, self.hold, self.cancel]:
            bar.addWidget(widget)
        self.body.addLayout(bar)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["观测时间", "参数", "数值"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.body.addWidget(self.table)
        self.progress = QProgressBar()
        self.body.addWidget(self.progress)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.document().setMaximumBlockCount(300)
        self.body.addWidget(self.log)

        self.events.loaded.connect(self.show_rows)
        self.events.finished.connect(self.finished)
        self.events.progress.connect(self.update_progress)
        self.events.ready.connect(self.update_controls)
        self.hold.setEnabled(False)
        self.cancel.setEnabled(False)

    def update_controls(self, connected):
        self.start.setEnabled(connected and bool(self.rows) and not self.is_worker_running())
        self.choose.setEnabled(not self.is_worker_running())

    def is_worker_running(self):
        return self.worker is not None and self.worker.is_alive()

    def load(self):
        path = QFileDialog.getExistingDirectory(self, "选择数据目录")
        if not path:
            return
        self.path.setText(path)
        self.choose.setEnabled(False)
        self.start.setEnabled(False)

        def task():
            try:
                self.events.loaded.emit(read_dataset(path))
            except Exception as exc:
                self.events.finished.emit("数据加载失败：" + str(exc))

        self.worker = threading.Thread(target=task, daemon=True)
        self.worker.start()

    def show_rows(self, rows):
        self.rows = rows
        self.table.setRowCount(min(100, len(rows)))
        for index, row in enumerate(rows[:100]):
            values = [row["observed_at"], NAMES[row["metric"]], row["value"]]
            for column, value in enumerate(values):
                self.table.setItem(
                    index, column,
                    QTableWidgetItem("缺失" if value is None else str(value))
                )
        self.finished(f"已加载 {len(rows)} 条；预览前 100 条")
        self.start.setEnabled(self.connected and bool(self.rows))

    def update_progress(self, count, total):
        self.progress.setRange(0, total)
        self.progress.setValue(count)

    def toggle(self):
        if not self.is_worker_running():
            return
        if self.pause_event.is_set():
            self.pause_event.clear()
            self.log.appendPlainText("已恢复发布")
        else:
            self.pause_event.set()
            self.log.appendPlainText("已暂停发布")

    def stop_playback(self):
        self.stop_event.set()
        self.pause_event.clear()
        self.log.appendPlainText("正在停止发布…")

    def publish(self):
        if not self.connected or not self.rows:
            self.log.appendPlainText("请先连接 Broker 并加载数据")
            return
        if self.is_worker_running():
            self.log.appendPlainText("当前已有发布任务")
            return

        client = self.client
        rows = list(self.rows)
        delay = self.interval.value() / 1000.0
        self.stop_event.clear()
        self.pause_event.clear()
        self.start.setEnabled(False)
        self.choose.setEnabled(False)
        self.hold.setEnabled(True)
        self.cancel.setEnabled(True)
        self.update_progress(0, len(rows))

        def task():
            acknowledged = 0
            try:
                for row in rows:
                    while self.pause_event.is_set() and not self.stop_event.wait(.1):
                        pass
                    if self.stop_event.is_set():
                        break
                    if client is None or not self.connected:
                        raise RuntimeError("MQTT 连接已断开")
                    topic, payload = encode(row)
                    info = client.publish(topic, payload, qos=1, retain=False)
                    info.wait_for_publish(timeout=10)
                    if not info.is_published():
                        raise RuntimeError("发布确认超时")
                    acknowledged += 1
                    self.events.progress.emit(acknowledged, len(rows))
                    if self.stop_event.wait(delay):
                        break
                self.events.finished.emit(
                    f"Broker 确认 {acknowledged}/{len(rows)} 条"
                    + ("（用户停止）" if self.stop_event.is_set() else "")
                )
            except Exception as exc:
                self.events.finished.emit(
                    f"已确认 {acknowledged} 条；发布异常：{exc}"
                )

        self.worker = threading.Thread(target=task, daemon=True)
        self.worker.start()

    def finished(self, message):
        self.log.appendPlainText(message)
        # The completion signal may be delivered just before the Python thread
        # has fully returned. Restore controls from the completion event itself.
        self.hold.setEnabled(False)
        self.cancel.setEnabled(False)
        self.choose.setEnabled(True)
        self.start.setEnabled(self.connected and bool(self.rows))

    def disconnect(self):
        self.stop_event.set()
        self.pause_event.clear()
        super().disconnect()

    def closeEvent(self, event):
        self.stop_event.set()
        self.pause_event.clear()
        super().closeEvent(event)

if __name__ == "__main__":
    run(Publisher)
