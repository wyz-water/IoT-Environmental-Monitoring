"""v0.7.3 analysis centre: static Agg charts and main-thread Qt operations."""
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QBrush, QPixmap, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QWidget, QLabel, QPushButton, QLineEdit, QComboBox, QTabWidget,
    QHBoxLayout, QVBoxLayout, QGridLayout, QTableView, QHeaderView,
    QAbstractItemView, QScrollArea, QFrame,
)

from common.gui_v04 import Window, run
from common.storage import initialize, store
from analysis.v07_data import (
    METRICS, NAMES, UNITS, snapshot, hourly, history_bundle, correlation_bundle,
)
from models.forecast_v07 import BASELINES, DEFAULT_SPLITS, experiment, one_step_experiment
from analysis.v07_charts import history_png, scatter_png, forecast_png, horizon_png


def label(text):
    widget = QLabel(text)
    widget.setWordWrap(True)
    return widget


def page(tabs, name):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    tabs.addTab(widget, name)
    return layout


def table_widget():
    t = QTableView()
    model = QStandardItemModel(t)
    t.setModel(model)
    t.data_model = model
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setAlternatingRowColors(True)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def format_cell(value):
    if pd.isna(value):
        return "—"
    if isinstance(value, (float, np.floating)):
        return f"{value:.4f}"
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def display_table(table, frame, headers=None):
    model = table.data_model
    model.clear()
    model.setColumnCount(len(frame.columns))
    model.setHorizontalHeaderLabels(headers or list(map(str, frame.columns)))
    for row in frame.itertuples(index=False, name=None):
        model.appendRow([QStandardItem(format_cell(val)) for val in row])


def chart_widget():
    """A regular QLabel inside a scroll area, not a QGraphicsScene."""
    area = QScrollArea()
    area.setWidgetResizable(False)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setAlignment(Qt.AlignmentFlag.AlignCenter)
    area.setMinimumHeight(140)
    image = QLabel("尚未生成图表")
    image.setAlignment(Qt.AlignmentFlag.AlignCenter)
    image.setStyleSheet("background:white;")
    image.setFixedSize(460, 130)
    area.setWidget(image)
    area.chart_label = image
    return area


def set_chart(area, data):
    pixmap = QPixmap()
    if not pixmap.loadFromData(data):
        raise ValueError("无法加载生成的 PNG 图表")
    area.chart_label.setPixmap(pixmap)
    area.chart_label.setFixedSize(pixmap.size())


class Analysis(Window):
    def __init__(self):
        super().__init__("环境监测 · 历史分析中心 v0.7.3")
        self.resize(1260, 860)
        self.db = Path("runtime/observations.db")
        self.db.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db)
        try:
            initialize(conn)
        finally:
            conn.close()

        self.connect_button.clicked.connect(lambda: self.connect_mqtt(True, self.persist))
        self.busy = False
        self.history_data = None
        self.forecast_data = None

        self.count = label(f"数据库：{self.db}")
        self.body.addWidget(self.count)
        self.operation = label("就绪 · 历史分析及预测可离线运行，无需启动 Broker。")
        self.body.addWidget(self.operation)
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs, 1)
        self.build_history()
        self.build_correlation()
        self.build_forecast()
        # Let the real window enter its event loop before the initial query.
        self.initial_query = QTimer(self)
        self.initial_query.setSingleShot(True)
        self.initial_query.timeout.connect(self.query)
        self.initial_query.start(120)

    def persist(self, record):
        conn = sqlite3.connect(self.db, timeout=10)
        try:
            store(conn, record)
        finally:
            conn.close()

    def build_history(self):
        layout = page(self.tabs, "历史查询")
        filters = QHBoxLayout()
        self.start = QLineEdit()
        self.end = QLineEdit()
        self.start.setPlaceholderText("YYYY-MM-DD（不限）")
        self.end.setPlaceholderText("YYYY-MM-DD（不限）")
        # QMainWindow inherits QPaintDevice.metric(); never shadow this
        # virtual method with an application-level widget attribute.
        self.metric_combo = QComboBox()
        self.metric_combo.addItem("全部参数", "all")
        for m in METRICS:
            self.metric_combo.addItem(f"{NAMES[m]} ({UNITS[m]})", m)
        self.refresh = QPushButton("查询 / 刷新")
        self.refresh.clicked.connect(self.query)
        self.export_history_button = QPushButton("导出历史与相关性")
        self.export_history_button.clicked.connect(self.save_history)
        for w in [QLabel("开始日期"), self.start, QLabel("结束日期（含）"), self.end,
                  self.metric_combo, self.refresh, self.export_history_button]:
            filters.addWidget(w)
        layout.addLayout(filters)
        self.history_note = label("按原始观测时间筛选；小时曲线使用有效观测均值，缺失小时保留断点。")
        layout.addWidget(self.history_note)
        tabs = QTabWidget()
        layout.addWidget(tabs, 1)
        tables = page(tabs, "统计与观测记录")
        self.stats = table_widget()
        self.stats.setMinimumHeight(150)
        tables.addWidget(QLabel("筛选范围内描述性统计"))
        tables.addWidget(self.stats, 1)
        tables.addWidget(QLabel("最近 500 条记录（导出包含全部筛选结果）"))
        self.records = table_widget()
        tables.addWidget(self.records, 3)
        self.history_tabs = tabs
        trends = page(tabs, "小时均值趋势")
        self.history_chart = chart_widget()
        trends.addWidget(self.history_chart, 1)

    def build_correlation(self):
        layout = page(self.tabs, "参数相关性")
        self.corr_note = label("与历史查询使用同一日期范围，但固定分析全部三个参数。")
        layout.addWidget(self.corr_note)
        self.corr_table = table_widget()
        self.corr_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.corr_table.setMaximumHeight(182)
        self.corr_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.corr_table)
        controls = QHBoxLayout()
        self.x_metric, self.y_metric = QComboBox(), QComboBox()
        for combo in (self.x_metric, self.y_metric):
            for m in METRICS:
                combo.addItem(NAMES[m], m)
        self.y_metric.setCurrentIndex(1)
        self.x_metric.currentIndexChanged.connect(self.draw_scatter)
        self.y_metric.currentIndexChanged.connect(self.draw_scatter)
        controls.addWidget(QLabel("横轴"))
        controls.addWidget(self.x_metric)
        controls.addWidget(QLabel("纵轴"))
        controls.addWidget(self.y_metric)
        controls.addStretch()
        layout.addLayout(controls)
        self.scatter = chart_widget()
        layout.addWidget(self.scatter, 1)
        layout.addWidget(label("Pearson 系数基于三参数同时间戳的完整案例；未控制日周期、季节性等因素，不代表因果关系。"))

    def build_forecast(self):
        layout = page(self.tabs, "温度预测")
        grid = QGridLayout()
        self.splits = []
        for i, (name, date) in enumerate(zip(
            ("验证起点", "校准起点", "测试起点", "测试结束（不含）"), DEFAULT_SPLITS
        )):
            edit = QLineEdit(date)
            self.splits.append(edit)
            grid.addWidget(QLabel(name), 0, i)
            grid.addWidget(edit, 1, i)
        self.run_button = QPushButton("运行预测实验")
        self.run_button.clicked.connect(self.run_forecast)
        self.export_forecast_button = QPushButton("导出预测报告")
        self.export_forecast_button.clicked.connect(self.save_forecast)
        self.export_forecast_button.setEnabled(False)
        grid.addWidget(self.run_button, 1, 4)
        grid.addWidget(self.export_forecast_button, 1, 5)
        layout.addLayout(grid)
        self.forecast_note = label(
            "默认使用课程数据时间范围；预测独立于历史查询日期筛选。"
            "每日在固定起点预测24小时，日内不使用真实温度；另保留 v0.5 单步结果用于对照。"
        )
        layout.addWidget(self.forecast_note)
        tabs = QTabWidget()
        layout.addWidget(tabs, 1)

        self.forecast_tabs = tabs
        comparison = page(tabs, "模型评价")
        comparison.addWidget(QLabel("验证期：候选模型选择（固定起点 24 小时）"))
        self.val_table = table_widget()
        comparison.addWidget(self.val_table, 2)
        comparison.addWidget(QLabel("测试期：冻结模型与两个基准（固定起点 24 小时）"))
        self.test_table = table_widget()
        comparison.addWidget(self.test_table, 2)
        self.interval_note = label("预测区间：尚未计算")
        comparison.addWidget(self.interval_note)

        single = page(tabs, "滚动单步（v0.5 对照）")
        self.single_table = table_widget()
        self.single_table.setMaximumHeight(170)
        single.addWidget(self.single_table)
        self.single_plot = chart_widget()
        single.addWidget(self.single_plot, 1)
        single.addWidget(label("每小时使用此前已观测的数据，不能与固定起点24小时结果直接比较。"))

        multi = page(tabs, "24 小时测试")
        self.multi_plot = chart_widget()
        multi.addWidget(self.multi_plot, 1)
        self.horizon_plot = chart_widget()
        multi.addWidget(self.horizon_plot, 1)

        future = page(tabs, "下一时段 24 小时")
        self.future_note = label("预测以数据库最后一个小时结束为起点；不代表当前自然日期的天气预报。")
        future.addWidget(self.future_note)
        self.future_plot = chart_widget()
        future.addWidget(self.future_plot, 2)
        self.future_table = table_widget()
        future.addWidget(self.future_table, 1)

    def set_busy(self, busy):
        self.busy = busy
        self.refresh.setEnabled(not busy)
        self.run_button.setEnabled(not busy)
        self.export_history_button.setEnabled(not busy and self.history_data is not None)
        self.export_forecast_button.setEnabled(not busy and self.forecast_data is not None)
        for control in (self.start, self.end, self.metric_combo, *self.splits):
            control.setEnabled(not busy)

    def start_job(self, kind, function):
        # All analysis actions are synchronous on the GUI thread.  No Qt
        # wrappers or data payloads are passed to/from an analysis worker.
        if self.busy:
            return
        self.set_busy(True)
        self.operation.setText("正在处理数据库快照与图表…")
        try:
            self.job_done(kind, function())
        except Exception as exc:
            self.job_failed(kind, str(exc))

    def query(self):
        start, end, metric = self.start.text().strip(), self.end.text().strip(), self.metric_combo.currentData()
        def task():
            frame = snapshot(self.db)
            return history_bundle(frame, start, end, metric), correlation_bundle(frame, start, end), (start, end, metric)
        self.start_job("history", task)

    def run_forecast(self):
        splits = tuple(e.text().strip() for e in self.splits)
        def task():
            frame = snapshot(self.db)
            if frame.empty:
                raise ValueError("数据库无记录，请先完成数据回放")
            t = hourly(frame)["temperature"]
            return experiment(t, splits), one_step_experiment(t, splits)
        self.start_job("forecast", task)

    def save_history(self):
        if self.history_data is None:
            return
        history, corr, _ = self.history_data
        def task():
            from analysis.v07_export import export_history, export_correlation
            out = Path("results/analysis_v07")
            export_history(history, out/"history")
            export_correlation(corr, out/"correlation")
            return str(out.resolve())
        self.start_job("export", task)

    def save_forecast(self):
        if self.forecast_data is None:
            return
        result, single = self.forecast_data
        def task():
            from analysis.v07_export import export_forecast
            return str(export_forecast(result, single, "results/analysis_v07/forecast").resolve())
        self.start_job("export", task)

    def job_done(self, kind, data):
        try:
            if kind == "history":
                self.show_history(*data)
                self.history_data = data
                self.operation.setText("历史查询完成 · 图表与统计已刷新。")
            elif kind == "forecast":
                self.show_forecast(*data)
                self.forecast_data = data
                self.operation.setText("预测完成 · 结果仅基于本次数据库快照。")
            elif kind == "export":
                self.operation.setText(f"本地导出完成：{data}（请勿上传课程数据明细）")
        except Exception as exc:
            self.operation.setText("显示结果失败：" + str(exc))
        finally:
            self.set_busy(False)

    def job_failed(self, kind, message):
        self.operation.setText(f"操作失败（保留上次成功结果）：{message}")
        self.set_busy(False)

    def show_history(self, history, corr, scope):
        self.count.setText(f"数据库：{self.db}  |  共 {history['total']:,} 条")
        start, end, metric = scope
        stats = history["stats"].copy()
        stats["metric"] = stats["metric"].map(lambda m: f"{NAMES[m]} ({UNITS[m]})")
        display_table(self.stats, stats,
                      ["参数", "记录数", "缺失数", "有效数", "均值", "标准差", "最小值", "最大值", "中位数"])
        rec = history["rows"].sort_values("observed_at", ascending=False).head(500).copy()
        rec["metric"] = rec["metric"].map(lambda m: f"{NAMES[m]} ({UNITS[m]})")
        rec["quality_flag"] = rec["quality_flag"].map({"valid": "有效", "missing": "缺失"})
        display_table(self.records, rec[["observed_at", "metric", "value", "quality_flag"]],
                      ["观测时间", "参数", "数值", "质量"])
        self.history_note.setText(
            f"实际筛选：{start or '不限'} 至 {end or '不限'}；"
            f"参数：{NAMES.get(metric, '全部')}；匹配 {len(history['rows']):,} 条记录。")
        set_chart(self.history_chart, history_png(history["hourly"]))
        matrix = corr["corr"]
        self.corr_note.setText(
            f"实际筛选：{start or '不限'} 至 {end or '不限'}；"
            f"三参数完整案例 N = {corr['n']:,}。颜色：蓝为负相关，红为正相关。")
        model = self.corr_table.data_model
        model.clear()
        model.setColumnCount(4)
        model.setHorizontalHeaderLabels(["参数"] + [NAMES[m] for m in METRICS])
        for i, m in enumerate(METRICS):
            items = [QStandardItem(NAMES[m])]
            for j in range(3):
                r = matrix.iloc[i, j]
                cell = QStandardItem(format_cell(r))
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if np.isfinite(r):
                    strength = min(abs(float(r)), 1)
                    target = (190, 65, 58) if r >= 0 else (50, 105, 180)
                    rgb = [int(255 + strength*(v-255)) for v in target]
                    cell.setBackground(QBrush(QColor(*rgb)))
                    cell.setForeground(QBrush(QColor("white" if strength > .66 else "#172B4D")))
                items.append(cell)
            model.appendRow(items)
        self.draw_scatter(corr=corr)

    def draw_scatter(self, _index=None, corr=None):
        if corr is None:
            if self.history_data is None:
                return
            corr = self.history_data[1]
        x, y = self.x_metric.currentData(), self.y_metric.currentData()
        try:
            set_chart(self.scatter, scatter_png(corr, x, y))
        except Exception as exc:
            # Let the full history refresh report a failure rather than
            # overwriting it with a success message.
            if self.busy:
                raise
            self.operation.setText("散点图显示失败：" + str(exc))

    def show_forecast(self, result, single):
        meta, interval = result["meta"], result["interval"]
        model = meta["selected"]
        self.forecast_note.setText(
            f"验证期选定：{model} | 最终拟合 N={meta['fit_n']} | "
            f"可用/计划起点：验证 {meta['validation_origins']}、校准 {meta['calibration_origins']}、"
            f"测试 {meta['test_origins']}。测试期已在 v0.5 观察过，本次为回顾性比较。")
        headers = ["Model", "N", "Days", "MAE (°C)", "RMSE (°C)", "Bias (°C)"]
        display_table(self.val_table, result["validation"], headers)
        display_table(self.test_table, result["test_metrics"], headers)
        display_table(self.single_table, single["metrics"], headers)
        self.interval_note.setText(
            f"名义 {interval['nominal']:.0%} 经验预测区间：校准 {interval['calibration_n']} 小时 / "
            f"{interval['calibration_days']} 天；测试覆盖率 {interval['coverage']:.1%}；"
            f"平均宽度 {interval['width']:.3f} °C。时间相关误差下不保证长期覆盖率。")
        names = BASELINES + (model,)
        set_chart(self.single_plot, forecast_png(single["predictions"],
                  BASELINES + ("LinearAR",), "Rolling one-hour forecasts"))
        set_chart(self.multi_plot, forecast_png(result["test"], names,
                  "Daily fixed-origin 24-hour forecasts", True))
        set_chart(self.horizon_plot, horizon_png(result["horizon_metrics"], names))
        set_chart(self.future_plot, forecast_png(result["future"], names,
                  "Next 24 hours after the last hourly bin", True))
        self.future_note.setText(
            f"起点 {meta['future_origin']}（源数据时钟）；"
            + ("使用冻结模型及最后连续48小时观测值。" if meta["future_available"]
               else "最近48小时存在缺失，不能生成可靠的初始特征。")
            + " 这是历史数据快照之后的24小时推演，非实时天气预报。")
        display_table(self.future_table, result["future"])

    def closeEvent(self, event):
        self.initial_query.stop()
        # Preserve MQTT cleanup. The default QWidget close handler accepts
        # the event; do so explicitly rather than chaining virtual handlers.
        Window.disconnect(self)
        event.accept()


if __name__ == "__main__":
    raise SystemExit(run(Analysis))
