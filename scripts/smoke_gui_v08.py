"""Real-window regression checks, each client in an isolated subprocess.

python -X faulthandler -u -m scripts.smoke_gui_v08
No real broker, database or course data are used.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
import time

ROOT=Path(__file__).resolve().parents[1]
CASES=("publisher","subscriber","analysis")


def fixture_files(folder):
    import json
    from common.runtime_v08 import METRICS
    folder.mkdir()
    for j,m in enumerate(METRICS):
        (folder/f"{m}.txt").write_text(
            "\n".join(json.dumps({f"2014-02-13T00:{i:02d}:00":str(12+j+i)}) for i in (0,10,20)),
            encoding="utf-8")


def child(case):
    sys.path.insert(0,str(ROOT))
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QFont
    from common.gui_v08 import STYLE
    from common.runtime_v08 import METRICS
    app=QApplication([])
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI",10))
    app.setStyleSheet(STYLE)
    app.setQuitOnLastWindowClosed(True)
    previous=Path.cwd()
    with tempfile.TemporaryDirectory(prefix="iot_v08_smoke_") as folder:
        os.chdir(folder)
        try:
            if case=="publisher":
                from publisher.gui import Publisher
                fixture_files(Path("fixture"))
                w=Publisher()
            elif case=="subscriber":
                from subscriber.gui import Subscriber
                w=Subscriber()
            else:
                from analysis.gui import Analysis
                from tests.test_analysis_v07 import make_db
                Path("runtime").mkdir()
                make_db(Path("runtime/observations.db"))
                w=Analysis()
            assert "metric" not in vars(w)
            print("constructed",case,"dpi",w.logicalDpiX(),flush=True)
            phase=0
            ok=False
            deadline=time.monotonic()+70
            timer=QTimer(app)
            timer.setInterval(180)

            def check_chart(panel):
                assert panel.canvas.traces
                assert not panel.canvas.grab().isNull()
                panel.canvas.zoom_by(.5)
                assert panel.canvas.view_x[1]-panel.canvas.view_x[0] <= panel.canvas.domain[1]-panel.canvas.domain[0]
                panel.canvas.reset_view()

            def step():
                nonlocal phase,ok
                try:
                    if time.monotonic()>deadline:
                        raise TimeoutError("test timed out")
                    if w.pending_job is not None:
                        return
                    if case=="publisher":
                        if phase==0:
                            w.load_folder(Path("fixture"))
                        elif phase==1:
                            assert len(w.records)==9,w.log_box.toPlainText()
                            assert w.preview_table.model().rowCount()==9
                            assert not w.start_button.isEnabled()
                        else:
                            ok=True
                            timer.stop()
                            w.close()
                            return
                    elif case=="subscriber":
                        if phase==0:
                            for i in range(12):
                                for j,m in enumerate(METRICS):
                                    w.buffer.receive({"metric":m,"observed_at":f"2014-02-13T00:{i:02d}:00",
                                                      "value":None if i==4 else 10.+j+i,
                                                      "quality_flag":"missing" if i==4 else "valid"})
                            w.refresh_view()
                        elif phase==1:
                            for m in METRICS:
                                check_chart(w.plot_panels[m])
                            assert w.buffer.snapshot()["total"]==36
                        elif phase==2:
                            w.clear_view()
                            assert w.buffer.snapshot()["total"]==0
                        else:
                            ok=True
                            timer.stop()
                            w.close()
                            return
                    else:
                        if phase==0:
                            if w.history_data is None:
                                if "失败" in w.operation.text():
                                    raise RuntimeError(w.operation.text())
                                return
                            assert w.stats.model().rowCount()==3
                            w.history_tabs.setCurrentIndex(1)
                        elif phase==1:
                            for m in METRICS:
                                check_chart(w.history_plots[m])
                            w.tabs.setCurrentIndex(1)
                        elif phase==2:
                            check_chart(w.scatter_plot)
                            w.x_metric.setCurrentIndex(2)
                            w.tabs.setCurrentIndex(2)
                            w.run_forecast()
                        elif phase==3:
                            assert w.forecast_data is not None,w.operation.text()
                            assert w.test_table.model().rowCount()==3
                            assert w.future_table.model().rowCount()==24
                            w.forecast_tabs.setCurrentIndex(1)
                        elif phase==4:
                            check_chart(w.single_plot)
                            w.forecast_tabs.setCurrentIndex(2)
                        elif phase==5:
                            check_chart(w.multi_plot)
                            check_chart(w.horizon_plot)
                            w.forecast_tabs.setCurrentIndex(3)
                        elif phase==6:
                            check_chart(w.future_plot)
                            w.tabs.setCurrentIndex(0)
                            w.history_tabs.setCurrentIndex(0)
                            w.metric_combo.setCurrentIndex(1)
                            w.use_start.setChecked(True)
                            w.use_end.setChecked(True)
                            w.end_date.setDate(w.start_date.date())
                            w.query()
                        elif phase==7:
                            assert w.stats.model().rowCount()==1,w.operation.text()
                            assert "失败" not in w.operation.text()
                            w.export_history_data()
                        elif phase==8:
                            assert Path("results/analysis_v08/history/history_rows.csv").is_file()
                        else:
                            ok=True
                            timer.stop()
                            w.close()
                            return
                    print(case,"phase",phase,"OK",flush=True)
                    phase+=1
                except Exception:
                    traceback.print_exc()
                    timer.stop()
                    w.close()
                    app.quit()

            timer.timeout.connect(step)
            print("before show",flush=True)
            w.show()
            print("after show",flush=True)
            timer.start()
            result=app.exec()
            timer.stop()
            timer.timeout.disconnect(step)
            assert w.shutdown_done,"window did not complete shutdown"
            del w
            print("GUI_CASE_OK" if ok and result==0 else "GUI_CASE_FAILED",flush=True)
            return 0 if ok and result==0 else 1
        finally:
            os.chdir(previous)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--case",choices=CASES)
    parser.add_argument("--offscreen",action="store_true")
    a=parser.parse_args()
    if a.case:
        if a.offscreen:
            os.environ["QT_QPA_PLATFORM"]="offscreen"
        return child(a.case)
    report=ROOT/"runtime/gui_smoke_v08.txt"
    report.parent.mkdir(exist_ok=True)
    lines=[]
    def record(s):
        print(s,flush=True)
        lines.append(str(s))
        report.write_text("\n".join(lines)+"\n",encoding="utf-8")
    outcomes=[]
    for case in CASES:
        record("\n===== "+case+" =====")
        args=[sys.executable,"-X","faulthandler","-u",str(Path(__file__).resolve()),"--case",case]
        if a.offscreen:
            args.append("--offscreen")
        env=os.environ.copy()
        env["PYTHONIOENCODING"]="utf-8"
        try:
            p=subprocess.run(args,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                             encoding="utf-8",errors="replace",timeout=90)
            record(p.stdout.rstrip())
            passed=p.returncode==0 and "GUI_CASE_OK" in p.stdout.splitlines()
            record(f"EXIT {p.returncode} (0x{p.returncode & 0xffffffff:08X})")
        except subprocess.TimeoutExpired as exc:
            out=exc.stdout or ""
            if isinstance(out,bytes):
                out=out.decode("utf-8",errors="replace")
            record(out)
            record("TIMEOUT")
            passed=False
        outcomes.append((case,passed))
    record("\n===== SUMMARY =====")
    for case,passed in outcomes:
        record(case+": "+("PASS" if passed else "FAIL"))
    record("Report: "+str(report))
    return 0 if all(ok for _,ok in outcomes) else 1


if __name__=="__main__":
    raise SystemExit(main())
