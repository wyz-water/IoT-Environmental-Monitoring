"""v0.8 history analysis: database snapshots, background jobs, interactive charts."""
from contextlib import closing
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
from PySide6.QtCore import QDate, QTimer, Qt
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QTabWidget, QComboBox,
    QDateEdit, QCheckBox, QScrollArea, QHeaderView,
)

from common.gui_v08 import Window, run, button, text_label, StatCard, panel, table_view, fill_table
from common.runtime_v08 import METRICS, NAMES, UNITS, COLORS
from common.plot_v08 import PlotPanel
from common.plot_math_v08 import trace
from common.storage import initialize, store
from analysis.v07_data import snapshot, history_bundle, correlation_bundle, hourly
from models.forecast_v07 import BASELINES, DEFAULT_SPLITS, experiment, one_step_experiment

MODEL_COLORS = {
    "actual": "#253954", "Persistence": "#D49129", "SeasonalNaive_24h": "#8A79B7",
    "LinearAR": "#16877B", "RidgeAR": "#16877B", "RidgeARClock": "#16877B",
}


def page(tabs, title):
    w = QWidget()
    layout = QVBoxLayout(w)
    layout.setContentsMargins(10,10,10,10)
    layout.setSpacing(7)
    tabs.addTab(w,title)
    return layout


def scrolling(parent_layout):
    area = QScrollArea()
    area.setWidgetResizable(True)
    content = QWidget()
    inner = QVBoxLayout(content)
    inner.setContentsMargins(0,0,0,0)
    inner.setSpacing(8)
    area.setWidget(content)
    parent_layout.addWidget(area,1)
    return inner


def date_input(value):
    edit = QDateEdit(QDate.fromString(value,"yyyy-MM-dd"))
    edit.setDisplayFormat("yyyy-MM-dd")
    edit.setCalendarPopup(True)
    edit.setMinimumDate(QDate(1900,1,1))
    edit.setMaximumDate(QDate(2100,12,31))
    return edit


def date_text(edit):
    return edit.date().toString("yyyy-MM-dd")


def value_text(v):
    if pd.isna(v):
        return "—"
    if isinstance(v,(float,np.floating)):
        return f"{v:.4f}"
    if isinstance(v,pd.Timestamp):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    return str(v)


def frame_table(table, df, headers=None, widths=None):
    fill_table(table, headers or list(map(str,df.columns)),
               ([value_text(v) for v in row] for row in df.itertuples(index=False,name=None)), widths)


def dates_to_x(times):
    return np.asarray((pd.DatetimeIndex(times)-pd.Timestamp("1970-01-01")).total_seconds(),dtype=float)


def forecast_traces(frame, names, interval=False):
    if frame.empty:
        return []
    chart = frame.set_index("observed_at").sort_index().asfreq("h")
    x = dates_to_x(chart.index)
    result = []
    if interval:
        result.append(trace("Empirical interval",x,chart.lower,"#16877B","band",chart.upper))
    if "actual" in chart:
        result.append(trace("Observed",x,chart.actual,MODEL_COLORS["actual"]))
    for name in names:
        result.append(trace(name,x,chart[name],MODEL_COLORS.get(name,"#16877B")))
    return result


class Analysis(Window):
    def __init__(self):
        super().__init__("历史分析中心", "03  /  ANALYSIS",
                         "SQLite 历史观测 · 统计与相关性 · 温度时间序列预测")
        self.resize(1300,880)
        self.db = Path("runtime/observations.db").resolve()
        self.db.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.db)) as conn:
            initialize(conn)
        self.history_data = None
        self.forecast_data = None
        self.initial_dates_set = False
        self.connect_button.clicked.connect(lambda:self.connect_mqtt(True,self.persist))
        cards = QHBoxLayout()
        self.record_card = StatCard("数据库记录","—","SQLite · 本地持久化")
        self.quality_card = StatCard("筛选范围有效率","—","有效 / 全部记录","#16877B")
        self.period_card = StatCard("观测时间范围","—","源时钟 · 时区未知")
        self.period_card.value_label.setStyleSheet("font-size:17px;")
        for card in (self.record_card,self.quality_card,self.period_card):
            cards.addWidget(card,1)
        self.body.addLayout(cards)
        self.operation = text_label("离线分析可用；连接 Broker 后可独立接收并持久化。","subtitle",True)
        self.body.addWidget(self.operation)
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs,1)
        self.build_history()
        self.build_correlation()
        self.build_forecast()
        self.initial_query = QTimer(self)
        self.initial_query.setSingleShot(True)
        self.initial_query.timeout.connect(self.query)
        self.initial_query.start(120)

    def persist(self, row):
        # Runs in the Paho thread. Never touches QWidget or its signals.
        with closing(sqlite3.connect(self.db,timeout=10)) as conn:
            return store(conn,row)

    def build_history(self):
        layout = page(self.tabs,"历史查询")
        row = QHBoxLayout()
        self.use_start = QCheckBox("开始")
        self.use_end = QCheckBox("结束（含）")
        self.start_date = date_input("2014-02-13")
        self.end_date = date_input("2014-06-08")
        self.start_date.setEnabled(False)
        self.end_date.setEnabled(False)
        self.use_start.toggled.connect(self.start_date.setEnabled)
        self.use_end.toggled.connect(self.end_date.setEnabled)
        # QPaintDevice.metric() is a virtual method: use a distinct name.
        self.metric_combo = QComboBox()
        self.metric_combo.addItem("全部参数","all")
        for m in METRICS:
            self.metric_combo.addItem(NAMES[m],m)
        self.query_button = button("查询 / 刷新")
        self.query_button.clicked.connect(self.query)
        self.history_export = button("导出","secondary")
        self.history_export.clicked.connect(self.export_history_data)
        for widget in (self.use_start,self.start_date,self.use_end,self.end_date,
                       self.metric_combo,self.query_button,self.history_export):
            row.addWidget(widget)
        layout.addLayout(row)
        self.history_note = text_label("未勾选日期表示不限。","subtitle",True)
        layout.addWidget(self.history_note)
        tabs = QTabWidget()
        self.history_tabs = tabs
        layout.addWidget(tabs,1)
        tables = page(tabs,"统计与观测")
        tables.addWidget(text_label("描述性统计","section"))
        self.stats = table_view()
        self.stats.setMinimumHeight(140)
        self.stats.setMaximumHeight(175)
        tables.addWidget(self.stats)
        tables.addWidget(text_label("最近 500 条 · 导出包含全部筛选记录","section"))
        self.records = table_view()
        tables.addWidget(self.records,1)
        trend = scrolling(page(tabs,"小时均值趋势"))
        self.history_plots = {}
        for m in METRICS:
            plot = PlotPanel(f"{m.title()} ({UNITS[m]})",True)
            plot.canvas.setMinimumHeight(165)
            self.history_plots[m] = plot
            trend.addWidget(plot,1)

    def build_correlation(self):
        layout = page(self.tabs,"参数相关性")
        self.corr_note = text_label("使用历史查询的日期范围，固定分析全部三个参数。","subtitle",True)
        layout.addWidget(self.corr_note)
        self.corr_table = table_view()
        self.corr_table.setMinimumHeight(135)
        self.corr_table.setMaximumHeight(155)
        layout.addWidget(self.corr_table)
        row = QHBoxLayout()
        self.x_metric = QComboBox()
        self.y_metric = QComboBox()
        for combo in (self.x_metric,self.y_metric):
            for m in METRICS:
                combo.addItem(NAMES[m],m)
        self.y_metric.setCurrentIndex(1)
        self.x_metric.currentIndexChanged.connect(self.draw_scatter)
        self.y_metric.currentIndexChanged.connect(self.draw_scatter)
        for w in (text_label("横轴"),self.x_metric,text_label("纵轴"),self.y_metric):
            row.addWidget(w)
        row.addStretch()
        layout.addLayout(row)
        self.scatter_plot = PlotPanel("Complete-case Pearson scatter")
        layout.addWidget(self.scatter_plot,1)
        layout.addWidget(text_label("Pearson 系数衡量同时间戳完整案例的线性关联；未控制日周期和季节性，不代表因果关系。","subtitle",True))

    def build_forecast(self):
        layout = page(self.tabs,"温度预测")
        grid = QGridLayout()
        self.splits = []
        for i,(name,date) in enumerate(zip(("验证起点","校准起点","测试起点","测试结束（不含）"),DEFAULT_SPLITS)):
            edit = date_input(date)
            self.splits.append(edit)
            grid.addWidget(text_label(name,"cardDetail"),0,i)
            grid.addWidget(edit,1,i)
        self.run_button = button("运行预测实验")
        self.run_button.clicked.connect(self.run_forecast)
        self.forecast_export = button("导出报告","secondary")
        self.forecast_export.clicked.connect(self.export_forecast_data)
        grid.addWidget(self.run_button,1,4)
        grid.addWidget(self.forecast_export,1,5)
        layout.addLayout(grid)
        self.forecast_note = text_label("预测使用数据库完整快照，独立于历史筛选。滚动单步与每日固定起点 24 小时分别评价。","subtitle",True)
        layout.addWidget(self.forecast_note)
        tabs = QTabWidget()
        self.forecast_tabs = tabs
        layout.addWidget(tabs,1)
        comparison = page(tabs,"模型评价")
        row = QHBoxLayout()
        self.model_card = StatCard("验证期选定模型","—","候选模型按 MAE 选择")
        self.mae_card = StatCard("24 小时测试 MAE","—","单位 °C")
        self.coverage_card = StatCard("经验区间覆盖率","—","名义覆盖率 90%")
        for card in (self.model_card,self.mae_card,self.coverage_card):
            row.addWidget(card,1)
        comparison.addLayout(row)
        comparison.addWidget(text_label("验证期模型比较","section"))
        self.val_table = table_view()
        comparison.addWidget(self.val_table,2)
        comparison.addWidget(text_label("测试期固定模型与基准","section"))
        self.test_table = table_view()
        comparison.addWidget(self.test_table,1)
        self.interval_note = text_label("预测区间尚未计算。","subtitle",True)
        comparison.addWidget(self.interval_note)
        single = page(tabs,"滚动单步")
        self.single_table = table_view()
        self.single_table.setMaximumHeight(150)
        single.addWidget(self.single_table)
        self.single_plot = PlotPanel("Rolling one-hour forecasts (°C)",True)
        single.addWidget(self.single_plot,1)
        single.addWidget(text_label("单步预测可以使用此前已取得的真实观测，不与固定起点24小时指标直接比较。","subtitle",True))
        multi = scrolling(page(tabs,"24 小时测试"))
        self.multi_plot = PlotPanel("Fixed-origin 24-hour forecasts (°C)",True)
        self.multi_plot.canvas.setMinimumHeight(215)
        multi.addWidget(self.multi_plot,2)
        self.horizon_plot = PlotPanel("MAE by forecast horizon (°C)",False,"Forecast horizon (hours)")
        self.horizon_plot.canvas.setMinimumHeight(175)
        multi.addWidget(self.horizon_plot,1)
        future = page(tabs,"下一时段")
        self.future_note = text_label("历史数据结束后的24小时推演，不代表当前日期天气预报。","subtitle",True)
        future.addWidget(self.future_note)
        self.future_plot = PlotPanel("Next 24 hours (°C)",True)
        future.addWidget(self.future_plot,2)
        self.future_table = table_view()
        future.addWidget(self.future_table,1)

    def refresh_view(self):
        busy = self.pending_job is not None
        for widget in (self.query_button,self.run_button,self.use_start,self.use_end,self.metric_combo,*self.splits):
            widget.setEnabled(not busy)
        self.start_date.setEnabled(not busy and self.use_start.isChecked())
        self.end_date.setEnabled(not busy and self.use_end.isChecked())
        self.history_export.setEnabled(not busy and self.history_data is not None)
        self.forecast_export.setEnabled(not busy and self.forecast_data is not None)

    def query(self):
        if self.pending_job is not None:
            return
        start = date_text(self.start_date) if self.use_start.isChecked() else ""
        end = date_text(self.end_date) if self.use_end.isChecked() else ""
        selected = self.metric_combo.currentData()
        db = self.db
        def task():
            data = snapshot(db)
            bounds = None if data.empty else (data.observed_at.min(),data.observed_at.max())
            return history_bundle(data,start,end,selected),correlation_bundle(data,start,end),(start,end,selected),bounds
        if self.start_task("history",task):
            self.operation.setText("正在读取数据库快照…")
            self.refresh_view()

    def run_forecast(self):
        if self.pending_job is not None:
            return
        splits = tuple(date_text(x) for x in self.splits)
        db = self.db
        def task():
            data = snapshot(db)
            if data.empty:
                raise ValueError("数据库为空，请先完成数据回放")
            series = hourly(data)["temperature"]
            return experiment(series,splits),one_step_experiment(series,splits)
        if self.start_task("forecast",task):
            self.operation.setText("后台正在进行模型验证、校准及测试…")
            self.refresh_view()

    def export_history_data(self):
        if self.history_data is None:
            return
        hist,corr,_,_ = self.history_data
        def task():
            from analysis.v07_export import export_history,export_correlation
            out = Path("results/analysis_v08")
            export_history(hist,out/"history")
            export_correlation(corr,out/"correlation")
            return str(out.resolve())
        if self.start_task("export",task):
            self.operation.setText("后台正在导出历史与相关性结果…")
            self.refresh_view()

    def export_forecast_data(self):
        if self.forecast_data is None:
            return
        result,single = self.forecast_data
        def task():
            from analysis.v07_export import export_forecast
            return str(export_forecast(result,single,"results/analysis_v08/forecast").resolve())
        if self.start_task("export",task):
            self.operation.setText("后台正在导出预测报告…")
            self.refresh_view()

    def task_result(self,kind,result):
        if kind == "history":
            self.show_history(*result)
            self.history_data = result
            self.operation.setText("历史查询完成 · 结果基于本次数据库快照")
        elif kind == "forecast":
            self.show_forecast(*result)
            self.forecast_data = result
            self.operation.setText("预测完成 · 测试期为回顾性评价")
        elif kind == "export":
            self.operation.setText("本地导出完成：" + result + "（请勿公开课程数据明细）")
        self.refresh_view()

    def task_error(self,kind,error):
        self.operation.setText("操作失败：" + error)
        self.refresh_view()

    def show_history(self,hist,corr,scope,bounds):
        rows = hist["rows"]
        valid = int(rows.value.notna().sum())
        self.record_card.update_value(f"{hist['total']:,}","全库记录 · 点击查询刷新")
        self.quality_card.update_value(f"{valid/len(rows):.2%}" if len(rows) else "—",
                                       f"筛选 {len(rows):,} 条 · 缺失 {len(rows)-valid:,} 条")
        if bounds is not None:
            a,b = bounds
            self.period_card.update_value(f"{a:%Y-%m-%d} — {b:%m-%d}",f"截至 {b:%H:%M:%S} · 源时钟")
            if not self.initial_dates_set:
                self.start_date.setDate(QDate(a.year,a.month,a.day))
                self.end_date.setDate(QDate(b.year,b.month,b.day))
                self.initial_dates_set = True
        else:
            self.period_card.update_value("—","数据库为空")
        start,end,selected = scope
        self.history_note.setText(f"实际查询：{start or '不限'} 至 {end or '不限'} · {NAMES.get(selected,'全部参数')} · {len(rows):,} 条")
        stats = hist["stats"].copy()
        stats["metric"] = stats["metric"].map(lambda m:f"{NAMES[m]} ({UNITS[m]})")
        frame_table(self.stats,stats,["参数","记录数","缺失数","有效数","均值","标准差","最小值","最大值","中位数"],{0:165})
        recent = rows.sort_values("observed_at",ascending=False).head(500).copy()
        recent["metric"] = recent["metric"].map(lambda m:f"{NAMES[m]} ({UNITS[m]})")
        recent["quality_flag"] = recent["quality_flag"].map({"valid":"有效","missing":"缺失"})
        frame_table(self.records,recent[["observed_at","metric","value","quality_flag"]],
                    ["观测时间","参数","数值","质量"],{0:205,1:170})
        h = hist["hourly"]
        x = dates_to_x(h.index)
        for m,plot in self.history_plots.items():
            plot.set_traces([trace(m.title(),x,h[m].to_numpy(dtype=float),COLORS[m])],True)
        self.corr_note.setText(f"同日期范围完整案例 N={corr['n']:,} · 蓝为负相关，红为正相关")
        matrix = corr["corr"]
        fill_table(self.corr_table,["参数"]+[NAMES[m] for m in METRICS],
                   [[NAMES[m]]+[value_text(matrix.iloc[i,j]) for j in range(3)] for i,m in enumerate(METRICS)])
        for i in range(3):
            for j in range(3):
                v = matrix.iloc[i,j]
                if np.isfinite(v):
                    target = (190,65,58) if v>=0 else (50,105,180)
                    strength = min(abs(float(v)),1.)
                    color = QColor(*[int(255+strength*(k-255)) for k in target])
                    cell = self.corr_table.model().item(i,j+1)
                    cell.setBackground(QBrush(color))
                    cell.setForeground(QBrush(QColor("white" if strength>.66 else "#17344A")))
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.draw_scatter(corr=corr)

    def draw_scatter(self,_index=None,corr=None):
        if corr is None:
            if self.history_data is None:
                return
            corr = self.history_data[1]
        x,y = self.x_metric.currentData(),self.y_metric.currentData()
        r = corr["corr"].loc[x,y]
        canvas = self.scatter_plot.canvas
        canvas.plot_title = f"{y.title()} ({UNITS[y]}) vs {x.title()}  |  r={value_text(r)}"
        canvas.x_title = f"{x.title()} ({UNITS[x]})"
        a = corr["aligned"]
        self.scatter_plot.set_traces([trace(y.title(),a[x],a[y],COLORS[y],"scatter")],True)

    def show_forecast(self,result,single):
        meta,interval = result["meta"],result["interval"]
        selected = meta["selected"]
        chosen = result["test_metrics"].loc[result["test_metrics"].Model==selected].iloc[0]
        self.model_card.update_value(selected,f"拟合 N={meta['fit_n']:,}")
        self.mae_card.update_value(f"{chosen.MAE:.4f} °C",f"RMSE {chosen.RMSE:.4f} °C")
        self.coverage_card.update_value(f"{interval['coverage']:.1%}",f"宽度 {interval['width']:.3f} °C")
        self.forecast_note.setText(f"选型仅使用验证期 · 可用/计划起点：验证 {meta['validation_origins']}，校准 {meta['calibration_origins']}，测试 {meta['test_origins']}。")
        headers = ["Model","N","Days","MAE (°C)","RMSE (°C)","Bias (°C)"]
        frame_table(self.val_table,result["validation"],headers,{0:185})
        frame_table(self.test_table,result["test_metrics"],headers,{0:185})
        frame_table(self.single_table,single["metrics"],headers,{0:185})
        self.interval_note.setText(f"经验区间名义覆盖 {interval['nominal']:.0%}；校准 {interval['calibration_n']} 小时 / {interval['calibration_days']} 天；测试 N={interval['evaluation_n']}。时间相关误差下不保证长期覆盖率。")
        names = BASELINES+(selected,)
        self.single_plot.set_traces(forecast_traces(single["predictions"],BASELINES+("LinearAR",)),True)
        self.multi_plot.set_traces(forecast_traces(result["test"],names,True),True)
        h = result["horizon_metrics"]
        self.horizon_plot.set_traces([trace(name,h.loc[h.Model==name,"Horizon"],h.loc[h.Model==name,"MAE"],MODEL_COLORS[name]) for name in names],True)
        self.future_plot.set_traces(forecast_traces(result["future"],names,True),True)
        self.future_note.setText(f"预测起点 {meta['future_origin']} · " +
            ("使用冻结模型和最近连续48小时观测。" if meta["future_available"] else "最近48小时不完整，未生成预测。") +
            " 非当前天气预报。")
        frame_table(self.future_table,result["future"],widths={0:180})

    def request_task_stop(self):
        self.initial_query.stop()
        # A running NumPy/Pandas or export job finishes normally before close.
        # Window.closeEvent defers shutdown rather than terminating a worker.


if __name__ == "__main__":
    raise SystemExit(run(Analysis))
