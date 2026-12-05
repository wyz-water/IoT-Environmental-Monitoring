import sqlite3
from pathlib import Path
import threading
from PySide6.QtWidgets import QLabel, QPushButton, QTableWidget, QTableWidgetItem
from common.gui_v04 import Window, run
from common.storage import initialize, store

class Analysis(Window):
    def __init__(self):
        super().__init__("环境监测 · 历史分析中心")
        self.db = Path("runtime/observations.db")
        self.db.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db)
        try:
            initialize(connection)
        finally:
            connection.close()

        self.connect_button.clicked.connect(
            lambda: self.connect_mqtt(True, self.persist)
        )
        self.events.loaded.connect(self.display)
        self.events.finished.connect(self.query_done)

        self.count = QLabel("数据库：" + str(self.db))
        self.body.addWidget(self.count)
        self.refresh = QPushButton("刷新历史统计")
        self.refresh.clicked.connect(self.query)
        self.body.addWidget(self.refresh)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["参数", "记录数", "缺失数", "均值", "最小值", "最大值", "有效数"]
        )
        self.body.addWidget(self.table)
        self.recent = QTableWidget(0, 4)
        self.recent.setHorizontalHeaderLabels(["观测时间", "参数", "数值", "质量"])
        self.body.addWidget(self.recent)
        self.query()

    def persist(self, record):
        connection = sqlite3.connect(self.db, timeout=10)
        try:
            store(connection, record)
        finally:
            connection.close()

    def query(self):
        self.refresh.setEnabled(False)

        def task():
            try:
                connection = sqlite3.connect(self.db, timeout=10)
                try:
                    stats = connection.execute(
                        "SELECT metric,count(*),count(*)-count(value),avg(value),"
                        "min(value),max(value),count(value) "
                        "FROM observations GROUP BY metric"
                    ).fetchall()
                    rows = connection.execute(
                        "SELECT observed_at,metric,value,quality_flag "
                        "FROM observations ORDER BY observed_at DESC LIMIT 100"
                    ).fetchall()
                finally:
                    connection.close()
                self.events.loaded.emit((stats, rows))
            except Exception as exc:
                self.events.finished.emit("查询失败：" + str(exc))

        threading.Thread(target=task, daemon=True).start()

    def query_done(self, message):
        self.refresh.setEnabled(True)
        self.status.setText(message)

    def display(self, data):
        stats, rows = data
        total = sum(row[1] for row in stats)
        self.count.setText(f"数据库：{self.db}  |  共 {total} 条")
        for table, records in [(self.table, stats), (self.recent, rows)]:
            table.setRowCount(len(records))
            for row_index, record in enumerate(records):
                for column, value in enumerate(record):
                    text = "—" if value is None else (
                        f"{value:.3f}" if isinstance(value, float) else str(value)
                    )
                    table.setItem(row_index, column, QTableWidgetItem(text))
        self.refresh.setEnabled(True)

if __name__ == "__main__":
    run(Analysis)
