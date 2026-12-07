"""v0.8 publisher: file preview, paced QoS 1 playback, cooperative shutdown."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout, QFileDialog, QSpinBox, QPlainTextEdit, QProgressBar,
)
from common.gui_v08 import Window, run, panel, button, text_label, StatCard, table_view, fill_table
from common.runtime_v08 import Playback, NAMES, UNITS
from common.data_reader import read_dataset
from common.protocol_v02 import encode


class Publisher(Window):
    def __init__(self):
        super().__init__("数据发布中心", "01  /  PUBLISHER",
                         "历史环境观测回放 · MQTT QoS 1 · 可独立部署")
        self.records = []
        self.data_folder = None
        self.playback = Playback()
        self.connect_button.clicked.connect(lambda: self.connect_mqtt())
        cards = QHBoxLayout()
        self.data_card = StatCard("已加载记录", "0", "等待选择数据目录")
        self.valid_card = StatCard("有效观测", "0", "缺失值保留为 NULL")
        self.ack_card = StatCard("Broker 已确认", "0 / 0", "非端到端存储确认", "#16877B")
        for card in (self.data_card,self.valid_card,self.ack_card):
            cards.addWidget(card,1)
        self.body.addLayout(cards)

        box, controls = panel()
        row = QHBoxLayout()
        self.choose_button = button("选择数据目录","secondary")
        self.choose_button.clicked.connect(self.choose_folder)
        self.folder_label = text_label("请选择 temperature / humidity / pressure 三个 TXT 文件所在目录", "subtitle",True)
        self.delay_ms = QSpinBox()
        self.delay_ms.setRange(0,10000)
        self.delay_ms.setValue(100)
        self.delay_ms.setSuffix(" ms")
        self.start_button = button("开始回放")
        self.pause_button = button("暂停","secondary")
        self.stop_button = button("停止","danger")
        self.start_button.clicked.connect(self.begin_playback)
        self.pause_button.clicked.connect(self.toggle_playback)
        self.stop_button.clicked.connect(self.stop_playback)
        row.addWidget(self.choose_button)
        row.addWidget(self.folder_label,1)
        controls.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(text_label("逐条发布间隔"))
        row.addWidget(self.delay_ms)
        row.addStretch()
        for item in (self.start_button,self.pause_button,self.stop_button):
            row.addWidget(item)
        controls.addLayout(row)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0,1)
        self.progress_bar.setValue(0)
        controls.addWidget(self.progress_bar)
        self.body.addWidget(box)

        box, content = panel()
        content.addWidget(text_label("数据预览 · 前 200 条", "section"))
        self.preview_table = table_view()
        fill_table(self.preview_table,["观测时间","参数","数值","数据质量"],[])
        content.addWidget(self.preview_table,1)
        content.addWidget(text_label("运行日志","section"))
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.document().setMaximumBlockCount(200)
        self.log_box.setMaximumHeight(115)
        content.addWidget(self.log_box)
        self.body.addWidget(box,1)
        self.refresh_view()

    def choose_folder(self):
        if self.pending_job is not None:
            return
        path = QFileDialog.getExistingDirectory(self,"选择观测数据目录",
                                                str(self.data_folder or Path("data/raw")))
        if path:
            self.load_folder(path)

    def load_folder(self, path):
        folder = Path(path).resolve()
        if self.start_task("load",lambda: (folder,read_dataset(folder))):
            self.log_box.appendPlainText("正在读取：" + str(folder))
            self.refresh_view()

    def begin_playback(self):
        client = self.session.client()
        if self.pending_job is not None or not self.records or not self.connected or client is None:
            return
        rows = tuple(self.records)
        delay = self.delay_ms.value()/1000
        self.playback.begin(len(rows))
        if self.start_task("play",lambda:self.playback.run(rows,client,encode,delay)):
            self.log_box.appendPlainText(f"开始发布：{len(rows):,} 条")
            self.refresh_view()

    def toggle_playback(self):
        if self.pending_kind != "play":
            return
        if self.playback.pause_flag.is_set():
            self.playback.pause_flag.clear()
            self.log_box.appendPlainText("已恢复")
        else:
            self.playback.pause_flag.set()
            self.log_box.appendPlainText("已暂停；当前在途消息仍可能完成确认")
        self.refresh_view()

    def stop_playback(self):
        if self.pending_kind == "play":
            self.playback.stop()
            self.log_box.appendPlainText("已请求停止")
            self.refresh_view()

    def before_disconnect(self):
        self.playback.stop()

    def request_task_stop(self):
        self.playback.stop()

    def task_result(self, kind, result):
        if kind == "load":
            folder, rows = result
            self.records = rows
            self.data_folder = folder
            self.folder_label.setText(str(folder))
            missing = sum(row["value"] is None for row in rows)
            self.data_card.update_value(f"{len(rows):,}", folder.name)
            self.valid_card.update_value(f"{len(rows)-missing:,}",f"缺失 {missing:,} 条")
            self.playback.begin(0)
            self.ack_card.update_value(f"0 / {len(rows):,}")
            self.progress_bar.setRange(0,max(1,len(rows)))
            self.progress_bar.setValue(0)
            preview = []
            for row in rows[:200]:
                m = row["metric"]
                value = row["value"]
                preview.append((row["observed_at"].replace("T"," "), NAMES[m],
                                "—" if value is None else f"{value:g} {UNITS[m]}",
                                "缺失" if value is None else "有效"))
            fill_table(self.preview_table,["观测时间","参数","数值","数据质量"],preview,{0:205})
            self.log_box.appendPlainText(f"加载完成：{len(rows):,} 条")
        elif kind == "play":
            text = f"Broker 确认 {result['ack']:,}/{result['total']:,} 条"
            if result["error"]:
                text += "；发布异常：" + result["error"]
            elif result["stopped"]:
                text += "；用户停止（在途消息可能已发送）"
            else:
                text += "；回放完成"
            self.log_box.appendPlainText(text)
        self.refresh_view()

    def task_error(self, kind, error):
        self.log_box.appendPlainText("操作失败：" + error)
        self.refresh_view()

    def refresh_view(self):
        active = self.pending_job is not None
        playing = self.pending_kind == "play"
        stopped = self.playback.stop_flag.is_set()
        self.choose_button.setEnabled(not active and not self.close_requested)
        self.start_button.setEnabled(not active and self.connected and bool(self.records))
        self.delay_ms.setEnabled(not active)
        self.pause_button.setEnabled(playing and not stopped)
        self.pause_button.setText("恢复" if self.playback.pause_flag.is_set() else "暂停")
        self.stop_button.setEnabled(playing and not stopped)
        ack,total = self.playback.progress()
        if total:
            self.progress_bar.setRange(0,total)
            self.progress_bar.setValue(ack)
            self.ack_card.update_value(f"{ack:,} / {total:,}")


if __name__ == "__main__":
    raise SystemExit(run(Publisher))
