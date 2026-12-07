"""v0.8 real-time monitoring with a bounded, thread-safe cache."""
import numpy as np
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QComboBox, QPlainTextEdit, QScrollArea, QWidget

from common.gui_v08 import Window, run, button, text_label, StatCard, panel
from common.runtime_v08 import RecentBuffer, METRICS, NAMES, UNITS, COLORS, epoch_seconds
from common.plot_math_v08 import trace
from common.plot_v08 import PlotPanel


class Subscriber(Window):
    def __init__(self):
        super().__init__("实时监测中心", "02  /  SUBSCRIBER",
                         "独立订阅 · 最近观测值与时间序列 · 源数据时钟")
        self.buffer = RecentBuffer(capacity=2000)
        self.last_revision = -1
        self.force_redraw = True
        self.connect_button.clicked.connect(lambda:self.connect_mqtt(True,self.buffer.receive))
        cards = QHBoxLayout()
        self.value_cards = {}
        self.plot_panels = {}
        for m in METRICS:
            item = StatCard(f"{NAMES[m]}  /  {UNITS[m]}", "—", "尚无观测", COLORS[m])
            cards.addWidget(item,1)
            self.value_cards[m] = item
        self.body.addLayout(cards)

        box, content = panel()
        row = QHBoxLayout()
        self.counter_label = text_label("接收 0 · 缺失 0 · 缓存内重复 0","subtitle")
        row.addWidget(self.counter_label,1)
        row.addWidget(text_label("每参数显示"))
        self.limit_combo = QComboBox()
        for n in (200,500,1000,2000):
            self.limit_combo.addItem(f"{n:,} 点",n)
        self.limit_combo.setCurrentIndex(1)
        self.limit_combo.currentIndexChanged.connect(self.change_limit)
        row.addWidget(self.limit_combo)
        self.clear_button = button("清空显示","secondary")
        self.clear_button.clicked.connect(self.clear_view)
        row.addWidget(self.clear_button)
        reset_button = button("复位全部","secondary")
        reset_button.clicked.connect(self.reset_all_charts)
        row.addWidget(reset_button)
        content.addLayout(row)
        content.addWidget(text_label("滚轮缩放 · 拖动平移 · 悬停读数 · 双击复位单图","cardDetail",True))
        # Give charts real minimum space; use vertical scrolling on smaller displays.
        chart_scroll = QScrollArea()
        chart_scroll.setWidgetResizable(True)
        chart_host = QWidget()
        chart_layout = QVBoxLayout(chart_host)
        chart_layout.setContentsMargins(0,0,0,0)
        chart_layout.setSpacing(6)
        for m in METRICS:
            chart = PlotPanel(f"{m.title()} ({UNITS[m]})",True,compact=True)
            chart.canvas.setMinimumHeight(165)
            self.plot_panels[m] = chart
            chart_layout.addWidget(chart,1)
        chart_host.setMinimumHeight(3*165+12)
        chart_scroll.setWidget(chart_host)
        content.addWidget(chart_scroll,1)
        self.body.addWidget(box,1)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(95)
        log_toggle = button("展开 / 收起运行日志","secondary")
        log_toggle.setCheckable(True)
        log_toggle.toggled.connect(self.log_box.setVisible)
        self.body.addWidget(log_toggle)
        self.body.addWidget(self.log_box)
        self.log_box.hide()

    def reset_all_charts(self):
        for chart in self.plot_panels.values():
            chart.canvas.reset_view()

    def change_limit(self):
        self.force_redraw = True

    def clear_view(self):
        self.buffer.clear()
        self.force_redraw = True
        for chart in self.plot_panels.values():
            chart.canvas.reset_view()
        self.refresh_view()

    def refresh_view(self):
        snapshot = self.buffer.snapshot(-1 if self.force_redraw else self.last_revision)
        if snapshot is None:
            return
        reset = self.force_redraw
        self.force_redraw = False
        self.last_revision = snapshot["revision"]
        self.counter_label.setText(
            f"接收 {snapshot['total']:,}  ·  缺失 {snapshot['missing']:,}  ·  "
            f"缓存内重复 {snapshot['duplicates']:,}  ·  源时间"
        )
        n = int(self.limit_combo.currentData())
        for m in METRICS:
            pairs = snapshot["series"][m][-n:]
            if pairs:
                stamp,val = pairs[-1]
                shown = "缺失" if val is None else f"{val:g} {UNITS[m]}"
                self.value_cards[m].update_value(shown,stamp.replace("T"," "))
            else:
                self.value_cards[m].update_value("—","尚无观测")
            x = [epoch_seconds(stamp) for stamp,_ in pairs]
            y = [np.nan if val is None else val for _,val in pairs]
            self.plot_panels[m].set_traces([trace(m.title(),x,y,COLORS[m])],reset)
        self.log_box.setPlainText("\n".join(snapshot["logs"]))
        cursor = self.log_box.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.log_box.setTextCursor(cursor)


if __name__ == "__main__":
    raise SystemExit(run(Subscriber))
