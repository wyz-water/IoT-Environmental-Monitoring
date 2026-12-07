"""Exercise construction, native painting, refresh, prediction and normal shutdown.

Default: native Qt window.  --offscreen is optional for headless CI.
All data are synthetic, in an isolated temporary working directory.
"""
import argparse
import os
import sys
import tempfile
import traceback
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offscreen", action="store_true")
    args = parser.parse_args()
    if args.offscreen:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from common.gui_v04 import STYLE
    from analysis.gui_v073 import Analysis
    from tests.test_analysis_v07 import make_db

    previous = Path.cwd()
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setQuitOnLastWindowClosed(True)
    result = {"passed": False, "phase": 0}
    with tempfile.TemporaryDirectory() as folder:
        os.chdir(folder)
        try:
            Path("runtime").mkdir()
            make_db(Path("runtime/observations.db"))
            window = Analysis()
            assert "metric" not in vars(window), "Qt metric virtual method is shadowed"
            assert window.logicalDpiX() > 0, "Invalid paint-device DPI"
            assert window.devicePixelRatioF() > 0, "Invalid device pixel ratio"
            print("GUI_PHASE: constructed; paint-device metrics OK", flush=True)
            timer = QTimer(app)
            timer.setInterval(200)

            def check_chart(area):
                pixmap = area.chart_label.pixmap()
                assert pixmap is not None and not pixmap.isNull()

            def step():
                try:
                    phase = result["phase"]
                    if phase == 0:
                        assert window.history_data is not None, window.operation.text()
                        assert window.stats.model().rowCount() == 3
                        assert window.corr_table.model().rowCount() == 3
                        check_chart(window.history_chart)
                        window.history_tabs.setCurrentIndex(1)
                    elif phase == 1:
                        window.tabs.setCurrentIndex(1)
                        window.x_metric.setCurrentIndex(2)
                        check_chart(window.scatter)
                    elif phase == 2:
                        window.tabs.setCurrentIndex(2)
                        window.run_forecast()
                        assert window.forecast_data is not None, window.operation.text()
                        assert window.test_table.model().rowCount() == 3
                        assert window.future_table.model().rowCount() == 24
                        assert window.single_table.model().rowCount() == 3
                        for chart in (window.single_plot, window.multi_plot,
                                      window.horizon_plot, window.future_plot):
                            check_chart(chart)
                        window.forecast_tabs.setCurrentIndex(1)
                    elif phase == 3:
                        window.forecast_tabs.setCurrentIndex(2)
                    elif phase == 4:
                        window.forecast_tabs.setCurrentIndex(3)
                    elif phase == 5:
                        window.tabs.setCurrentIndex(0)
                        window.history_tabs.setCurrentIndex(0)
                        window.metric_combo.setCurrentIndex(1)
                        window.query()
                        assert "失败" not in window.operation.text(), window.operation.text()
                        assert window.stats.model().rowCount() == 1
                        window.metric_combo.setCurrentIndex(0)
                        window.query()
                        assert "失败" not in window.operation.text(), window.operation.text()
                        assert window.stats.model().rowCount() == 3
                    else:
                        result["passed"] = True
                        timer.stop()
                        print("GUI_PHASE: closing window", flush=True)
                        window.close()
                        print("GUI_PHASE: close returned", flush=True)
                        return
                    result["phase"] += 1
                except Exception:
                    traceback.print_exc()
                    timer.stop()
                    window.close()
                    app.quit()

            timer.timeout.connect(step)
            print("GUI_PHASE: before show", flush=True)
            window.show()
            print("GUI_PHASE: show returned", flush=True)
            timer.start()
            event_exit = app.exec()
            print(f"GUI_PHASE: event loop exited ({event_exit})", flush=True)
            timer.stop()
            timer.timeout.disconnect(step)
            # No manual event-loop pumping after close; release the window
            # with QApplication still alive, as in normal application shutdown.
            del window
            if not result["passed"] or event_exit != 0:
                return 1
        finally:
            os.chdir(previous)
    print("GUI_SMOKE_OK: native/offscreen event loop, charts, refresh, prediction and window close", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
