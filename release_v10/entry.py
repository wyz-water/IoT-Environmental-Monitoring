"""Source and PyInstaller entry point for all four desktop applications."""
import argparse
from contextlib import redirect_stdout,redirect_stderr
import faulthandler
import os
import re
from pathlib import Path
import sys
import tempfile
import time
import traceback

from release_v10.settings import Settings,app_root,load,role_from_args,ROLES,EXES

def create_window(role,root,cfg):
    if role=="launcher":
        from release_v10.launcher import Launcher
        return Launcher(root)
    if role=="publisher":
        from publisher.gui import Publisher
        w=Publisher()
        # Supply the initial folder for the existing directory picker,
        # but do not read or publish anything automatically.
        w.data_folder=cfg.data_path(root)
    elif role=="subscriber":
        from subscriber.gui import Subscriber
        w=Subscriber()
    elif role=="analysis":
        from analysis.gui import Analysis
        w=Analysis()
    else:
        raise ValueError("未知应用角色")
    w.host.setText(cfg.host)
    w.port.setValue(cfg.port)
    w.user.setText(cfg.username(role))
    return w

def run_window(role,root,cfg,smoke=False):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon,QFont
    from common.gui_v08 import STYLE
    app=QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI",10))
    app.setStyleSheet(STYLE)
    icon=root/"assets"/"iot_monitor_v10.ico"
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    app.setQuitOnLastWindowClosed(True)
    w=create_window(role,root,cfg)
    assert "metric" not in vars(w)
    w.show()
    print("WINDOW_SHOWN",role,flush=True)
    outcome={"ok":False,"callback_error":False}
    previous_hook=sys.excepthook
    def report_callback_error(kind,value,tb):
        outcome["callback_error"]=True
        traceback.print_exception(kind,value,tb)
    sys.excepthook=report_callback_error
    timer=None
    if smoke:
        start=time.monotonic()
        timer=QTimer(app)
        timer.setInterval(250)
        def step():
            try:
                if time.monotonic()-start>25:
                    raise TimeoutError("Smoke test did not become ready")
                if role=="analysis":
                    if w.pending_job is not None:
                        return
                    if w.history_data is None:
                        if "失败" in w.operation.text():
                            raise RuntimeError(w.operation.text())
                        return
                if time.monotonic()-start<.8:
                    return
                if w.logicalDpiX()<=0 or w.grab().isNull():
                    raise RuntimeError("Window render check failed")
                if role=="analysis":
                    assert w.stats.model().rowCount()==0
                if role!="launcher":
                    assert w.host.text()==cfg.host and w.port.value()==cfg.port
                outcome["ok"]=True
                timer.stop()
                w.close()
            except Exception:
                traceback.print_exc()
                timer.stop()
                w.close()
                app.quit()
        timer.timeout.connect(step)
        timer.start()
    try:
        code=app.exec()
    finally:
        sys.excepthook=previous_hook
    if timer is not None:
        timer.stop()
        if role!="launcher":
            outcome["ok"]=outcome["ok"] and w.shutdown_done
        if code==0 and outcome["ok"] and not outcome["callback_error"]:
            print("RELEASE_SMOKE_OK",role,flush=True)
        else:
            code=1
    del w
    return code

def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument("--role",choices=tuple(EXES))
    parser.add_argument("--smoke",action="store_true",help="Use a disposable workspace and close automatically")
    parser.add_argument("--smoke-id",default="")
    a=parser.parse_args(argv)
    if a.smoke_id and (not a.smoke or not re.fullmatch(r"[a-f0-9]{32}",a.smoke_id)):
        parser.error("--smoke-id is valid only for a smoke test")
    root=app_root()
    role=role_from_args(a.role,sys.executable)
    old=Path.cwd()
    # Startup logs stay outside _internal, even for --windowed applications.
    try:
        cfg=Settings() if a.smoke else load(root)
    except Exception as exc:
        if role=="launcher":
            cfg=Settings()  # Launcher presents the actual invalid-config error.
        else:
            return startup_error(str(exc),a.smoke)
    try:
        log_root=root if a.smoke or role=="launcher" else cfg.work_path(root)
        folder=log_root/"runtime"/"logs"
        folder.mkdir(parents=True,exist_ok=True)
        suffix=a.smoke_id or str(os.getpid())
        log=folder/f"{role}_{'smoke_' if a.smoke else ''}{suffix}.log"
        with log.open("w",encoding="utf-8",buffering=1) as f, redirect_stdout(f),redirect_stderr(f):
            faulthandler.enable(file=f,all_threads=True)
            try:
                print(f"v1.0.2 role={role} frozen={bool(getattr(sys,'frozen',False))}",flush=True)
                if a.smoke:
                    with tempfile.TemporaryDirectory(prefix="iot_release_smoke_") as temp:
                        try:
                            test_root=Path(temp)
                            os.chdir(test_root)
                            return run_window(role,test_root,Settings(),True)
                        finally:
                            os.chdir(old)
                work=cfg.work_path(root)
                work.mkdir(parents=True,exist_ok=True)
                os.chdir(root if role=="launcher" else work)
                return run_window(role,root,cfg)
            except Exception:
                traceback.print_exc()
                return startup_error("启动失败，详细信息见："+str(log),a.smoke)
            finally:
                os.chdir(old)
                faulthandler.disable()
    except Exception as exc:
        return startup_error(str(exc),a.smoke)

def startup_error(message,smoke=False):
    if sys.stderr is not None:
        print(message,file=sys.stderr,flush=True)
    if not smoke:
        try:
            from PySide6.QtWidgets import QApplication,QMessageBox
            app=QApplication.instance() or QApplication([])
            QMessageBox.critical(None,"环境监测系统启动失败",message)
        except Exception:
            pass
    return 1

if __name__=="__main__":
    raise SystemExit(main())
