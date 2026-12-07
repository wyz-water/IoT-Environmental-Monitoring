"""Legacy v0.7 diagnostic runner: combines the old shared Window with current GUI imports.

No real DB access. Use smoke_gui_v08 for current three-client acceptance.

From repository root: python -m scripts.diagnose_gui_v07
Results: runtime/gui_diagnostics_v07.txt (local only).
"""
import argparse
import importlib.metadata as metadata
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import traceback

ROOT = Path(__file__).resolve().parents[1]
CASES = (
    "qt-basic",
    "shared-no-style",
    "shared-styled",
    "subscriber-styled",
    "analysis-no-style",
    "analysis-fusion",
    "analysis-styled",
    "analysis-offscreen",
)


def mark(message):
    print("PHASE:", message, flush=True)


def child(case):
    # Use a temporary directory for every child, so the real database and
    # local configuration cannot be changed by the test.
    sys.path.insert(0, str(ROOT))
    previous = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="iot_gui_diag_") as folder:
        os.chdir(folder)
        try:
            mark("import Qt")
            from PySide6.QtCore import QLibraryInfo, QTimer, qVersion
            from PySide6.QtWidgets import (
                QApplication, QWidget, QVBoxLayout, QLabel, QLineEdit,
                QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
            )
            mark("construct QApplication")
            app = QApplication([])
            app.setQuitOnLastWindowClosed(True)
            print("Qt version:", qVersion(), flush=True)
            print("QPA platform:", app.platformName(), flush=True)
            print("Qt plugins:", QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath), flush=True)

            if case == "qt-basic":
                mark("construct plain Qt window")
                window = QWidget()
                window.setWindowTitle("IoT GUI diagnostic / Qt basic")
                layout = QVBoxLayout(window)
                layout.addWidget(QLabel("Qt basic / 环境监测"))
                layout.addWidget(QLineEdit("127.0.0.1"))
                layout.addWidget(QSpinBox())
                layout.addWidget(QPushButton("Test"))
                table = QTableWidget(2, 2)
                table.setItem(0, 0, QTableWidgetItem("temperature"))
                table.setItem(0, 1, QTableWidgetItem("20"))
                layout.addWidget(table)
                window.resize(480, 280)
            else:
                mark("import shared Window")
                from common.gui_v04 import Window, STYLE
                if case not in ("shared-no-style", "analysis-no-style"):
                    mark("apply Fusion style")
                    app.setStyle("Fusion")
                if case in ("shared-styled", "subscriber-styled", "analysis-styled", "analysis-offscreen"):
                    mark("apply shared stylesheet")
                    app.setStyleSheet(STYLE)
                if case.startswith("shared-"):
                    mark("construct shared Window")
                    window = Window("IoT GUI diagnostic / " + case)
                elif case == "subscriber-styled":
                    mark("import current subscriber")
                    from subscriber.gui import Subscriber
                    mark("construct current subscriber")
                    window = Subscriber()
                else:
                    mark("import analysis and synthetic fixture")
                    from analysis.gui import Analysis
                    from tests.test_analysis_v07 import make_db
                    mark("create isolated synthetic database")
                    Path("runtime").mkdir()
                    make_db(Path("runtime/observations.db"))
                    mark("construct Analysis")
                    window = Analysis()

            mark("before window.show")
            window.show()
            mark("after window.show")
            state = {"ok": False}

            def close_normally():
                try:
                    mark("timer callback entered")
                    if case.startswith("analysis-"):
                        assert window.history_data is not None, window.operation.text()
                        assert "失败" not in window.operation.text(), window.operation.text()
                        print("Initial history refresh: OK", flush=True)
                    state["ok"] = True
                except Exception:
                    traceback.print_exc()
                finally:
                    mark("before window.close")
                    window.close()
                    mark("after window.close")

            # A bounded diagnostic observation window, not a guarantee that
            # the current asynchronous history job has completed. Uses a synthetic DB.
            QTimer.singleShot(1800, close_normally)
            QTimer.singleShot(5000, app.quit)
            mark("before app.exec")
            code = app.exec()
            mark(f"after app.exec, Qt exit={code}")
            del window
            mark("window reference released")
            if state["ok"] and code == 0:
                print("CASE_OK", flush=True)
                return 0
            return 1
        finally:
            os.chdir(previous)


def windows_hex(code):
    if code is None:
        return "TIMEOUT"
    return f"{code} (0x{code & 0xffffffff:08X})"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=CASES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.case:
        return child(args.case)

    report_path = ROOT / "runtime" / "gui_diagnostics_v07.txt"
    report_path.parent.mkdir(exist_ok=True)
    lines = []

    def record(value=""):
        value = str(value)
        print(value, flush=True)
        lines.append(value)
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    record("===== IoT GUI native-crash diagnostics =====")
    record(f"OS: {platform.system()} {platform.release()} | {platform.machine()}")
    record(f"Python: {sys.version.split()[0]}")
    for name in ("PySide6", "PySide6-Essentials", "PySide6-Addons", "shiboken6",
                 "pyqtgraph", "numpy", "pandas", "matplotlib", "paho-mqtt"):
        try:
            record(f"{name}: {metadata.version(name)}")
        except metadata.PackageNotFoundError:
            record(f"{name}: NOT INSTALLED")
    for name in ("QT_QPA_PLATFORM", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QT_OPENGL", "QT_STYLE_OVERRIDE"):
        record(f"{name}: {os.environ.get(name, '(unset)')}")
    results = []
    for case in CASES:
        record(f"\n===== {case} =====")
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        # Explicit platform selection for the diagnostic child only.
        # All other Qt environment variables are kept for reproducibility.
        if case == "analysis-offscreen":
            env["QT_QPA_PLATFORM"] = "offscreen"
        elif os.name == "nt":
            env["QT_QPA_PLATFORM"] = "windows"
        try:
            p = subprocess.run(
                [sys.executable, "-X", "faulthandler", "-u", str(Path(__file__).resolve()),
                 "--case", case],
                cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                encoding="utf-8", errors="replace", timeout=25,
            )
            record(p.stdout.rstrip())
            code = p.returncode
            passed = code == 0 and "CASE_OK" in p.stdout.splitlines()
        except subprocess.TimeoutExpired as exc:
            output = exc.stdout or ""
            if isinstance(output, bytes):
                output = output.decode("utf-8", errors="replace")
            record(output.rstrip())
            code, passed = None, False
        record("EXIT: " + windows_hex(code))
        results.append((case, passed, code))
    record("\n===== SUMMARY =====")
    for case, passed, code in results:
        record(f"{case:22s} {'PASS' if passed else 'FAIL'}  {windows_hex(code)}")
    record(f"\nReport saved: {report_path}")
    return 0 if all(passed for _, passed, _ in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
