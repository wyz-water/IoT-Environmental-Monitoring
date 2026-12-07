"""Course-project desktop launcher; no Qt calls from network workers."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLineEdit,QSpinBox,
    QCheckBox,QFileDialog,QMessageBox,QPlainTextEdit,QLabel
)
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from common.gui_v08 import button,panel,text_label,StatCard
from release_v10.settings import Settings,load,save,ROLES
from release_v10.processes import OwnedProcesses,find_mosquitto,tcp_probe

LABELS={"publisher":"数据发布中心","subscriber":"实时监测中心","analysis":"历史分析中心"}

class Launcher(QMainWindow):
    def __init__(self,root):
        super().__init__()
        self.app_folder=root
        self.proc=OwnedProcesses(root)
        self.probe_pool=ThreadPoolExecutor(max_workers=1)
        self.probe_future=None
        self.setWindowTitle("环境监测系统 · 统一启动器")
        self.resize(1050,760)
        self.setMinimumSize(850,650)
        central=QWidget()
        central.setObjectName("surface")
        self.setCentralWidget(central)
        body=QVBoxLayout(central)
        body.setContentsMargins(20,15,20,15)
        body.setSpacing(9)
        body.addWidget(text_label("ENVIRONMENTAL MONITORING / CONTROL CENTRE","eyebrow"))
        body.addWidget(text_label("环境监测系统 · 统一启动器","heading"))
        body.addWidget(text_label("v1.0.2 交付候选版 · 本机演示 / 已配置的局域网 Broker","subtitle"))
        try:
            cfg=load(root)
            startup_note=""
        except Exception as exc:
            cfg=Settings()
            startup_note="配置读取失败，未自动覆盖："+str(exc)
        self.config_error=bool(startup_note)
        self.saved_config=cfg
        box,layout=panel()
        layout.addWidget(text_label("连接与工作目录","section"))
        grid=QGridLayout()
        self.host_edit=QLineEdit(cfg.host)
        self.port_edit=QSpinBox()
        self.port_edit.setRange(1,65535)
        self.port_edit.setValue(cfg.port)
        self.auth_check=QCheckBox("局域网角色认证（密码在客户端手动输入）")
        self.auth_check.setChecked(cfg.role_auth)
        self.workspace_edit=QLineEdit(cfg.workspace)
        self.data_edit=QLineEdit(cfg.data_dir)
        self.broker_edit=QLineEdit(cfg.mosquitto_exe)
        self.broker_edit.setPlaceholderText("自动寻找已安装的 Mosquitto")
        grid.addWidget(QLabel("Broker"),0,0)
        grid.addWidget(self.host_edit,0,1)
        grid.addWidget(self.port_edit,0,2)
        grid.addWidget(self.auth_check,1,1,1,2)
        self.path_buttons=[]
        for i,(caption,edit,is_file) in enumerate((
            ("工作目录",self.workspace_edit,False),
            ("原始数据目录",self.data_edit,False),
            ("Mosquitto 程序",self.broker_edit,True)),2):
            grid.addWidget(QLabel(caption),i,0)
            grid.addWidget(edit,i,1)
            choose=button("浏览","secondary")
            choose.clicked.connect(lambda _checked=False,e=edit,f=is_file:self.choose_path(e,f))
            grid.addWidget(choose,i,2)
            self.path_buttons.append(choose)
        layout.addLayout(grid)
        actions=QHBoxLayout()
        self.save_button=button("保存配置","secondary")
        self.save_button.clicked.connect(self.save_settings)
        self.check_button=button("环境 / TCP 检查","secondary")
        self.check_button.clicked.connect(self.check_environment)
        actions.addWidget(self.save_button)
        actions.addWidget(self.check_button)
        actions.addStretch()
        layout.addLayout(actions)
        body.addWidget(box)

        box,layout=panel()
        layout.addWidget(text_label("四个逻辑终端","section"))
        row=QHBoxLayout()
        self.broker_card=StatCard("MQTT Broker","未启动","仅管理本启动器创建的进程")
        self.client_card=StatCard("本启动器客户端","0 / 3","独立窗口，手动连接")
        row.addWidget(self.broker_card,1)
        row.addWidget(self.client_card,1)
        layout.addLayout(row)
        row=QHBoxLayout()
        self.start_broker_button=button("启动本机 Broker")
        self.start_broker_button.clicked.connect(self.start_broker)
        self.stop_broker_button=button("停止本机 Broker","danger")
        self.stop_broker_button.clicked.connect(self.stop_broker)
        row.addWidget(self.start_broker_button)
        row.addWidget(self.stop_broker_button)
        row.addStretch()
        self.open_all_button=button("打开三个客户端")
        self.open_all_button.clicked.connect(self.open_all)
        row.addWidget(self.open_all_button)
        layout.addLayout(row)
        row=QHBoxLayout()
        self.role_buttons={}
        for role in ("subscriber","analysis","publisher"):
            b=button(LABELS[role],"secondary")
            b.clicked.connect(lambda _checked=False,r=role:self.open_role(r))
            self.role_buttons[role]=b
            row.addWidget(b,1)
        layout.addLayout(row)
        layout.addWidget(text_label("演示顺序：启动或确认 Broker → 打开客户端 → 连接两读者 → 连接发布端并回放。","subtitle",True))
        body.addWidget(box)

        box,layout=panel()
        row=QHBoxLayout()
        row.addWidget(text_label("运行记录与检查","section"),1)
        for caption,part in (("启动器日志","@launcher"),("客户端日志","runtime/logs"),("数据库目录","runtime"),("导出目录","results")):
            b=button(caption,"secondary")
            b.clicked.connect(lambda _checked=False,p=part:self.open_folder(p))
            row.addWidget(b)
        layout.addLayout(row)
        self.log_box=QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.document().setMaximumBlockCount(200)
        layout.addWidget(self.log_box,1)
        body.addWidget(box,1)
        self.note(startup_note or "就绪。配置不保存密码；关闭客户端后才能停止由本启动器创建的 Broker。")
        self.refresh_timer=QTimer(self)
        self.refresh_timer.setInterval(250)
        self.refresh_timer.timeout.connect(self.refresh_status)
        self.refresh_timer.start()
        self.refresh_status()

    def note(self,msg):
        self.log_box.appendPlainText(str(msg))

    def current_settings(self):
        return Settings(self.host_edit.text().strip(),self.port_edit.value(),
                        self.auth_check.isChecked(),self.workspace_edit.text().strip(),
                        self.data_edit.text().strip(),self.broker_edit.text().strip()).validate()

    def choose_path(self,edit,is_file):
        if is_file:
            value,_=QFileDialog.getOpenFileName(self,"选择 Mosquitto",edit.text(),"Executable (*.exe);;All files (*)")
        else:
            value=QFileDialog.getExistingDirectory(self,"选择目录",edit.text())
        if value:
            edit.setText(value)

    def save_settings(self,_checked=False,explicit=True):
        try:
            cfg=self.current_settings()
            if self.config_error and not explicit:
                raise ValueError("原配置有误，请检查后手动点击保存配置")
            if (self.proc.active_clients() or self.proc.broker_running()) and cfg!=self.saved_config:
                raise RuntimeError("请先关闭本启动器的客户端和 Broker，再更改配置")
            cfg.work_path(self.app_folder).mkdir(parents=True,exist_ok=True)
            save(self.app_folder,cfg)
            self.saved_config=cfg
            self.config_error=False
            if explicit:
                self.note("已保存配置（无密码）")
            return cfg
        except Exception as exc:
            self.note("配置未保存："+str(exc))
            return None

    def check_environment(self):
        if self.probe_future is not None:
            return
        try:
            cfg=self.current_settings()
            self.note("工作目录："+str(cfg.work_path(self.app_folder)))
            data=cfg.data_path(self.app_folder)
            missing=[m+".txt" for m in ("temperature","humidity","pressure") if not (data/(m+".txt")).is_file()]
            self.note("课程数据："+("缺少 "+", ".join(missing) if missing else "三个文件均存在"))
            try:
                self.note("Mosquitto："+str(find_mosquitto(self.app_folder,cfg)))
            except Exception as exc:
                self.note(str(exc))
            self.note("正在检测 TCP（不发送用户名或密码）…")
            self.probe_future=self.probe_pool.submit(tcp_probe,cfg.host,cfg.port)
        except Exception as exc:
            self.note("检查失败："+str(exc))

    def open_role(self,role):
        if self.save_settings(explicit=False) is None:
            return
        try:
            self.proc.launch(role)
            self.note("已启动："+LABELS[role]+"；请在窗口中连接 Broker")
        except Exception as exc:
            self.note("启动失败："+str(exc))
        self.refresh_status()

    def open_all(self):
        for role in ("subscriber","analysis","publisher"):
            if role not in self.proc.active_clients():
                self.open_role(role)

    def start_broker(self):
        cfg=self.save_settings(explicit=False)
        if cfg is None:
            return
        try:
            pid=self.proc.start_broker(cfg)
            self.note(f"已创建本机 Broker 进程 PID {pid}；请检查日志和 TCP 状态")
        except Exception as exc:
            self.note("Broker 未启动："+str(exc))
        self.refresh_status()

    def stop_broker(self):
        try:
            self.proc.stop_broker()
            self.note("本启动器的 Broker 已停止")
        except Exception as exc:
            self.note("无法停止："+str(exc))
        self.refresh_status()

    def open_folder(self,part):
        try:
            p=(self.app_folder/"runtime"/"logs" if part=="@launcher" else self.saved_config.work_path(self.app_folder)/part)
            p.mkdir(parents=True,exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
        except Exception as exc:
            self.note(str(exc))

    def refresh_status(self):
        if self.probe_future is not None and self.probe_future.done():
            f,self.probe_future=self.probe_future,None
            try:
                self.note(f.result()[1])
            except Exception as exc:
                self.note("检测异常："+str(exc))
        for role,p in list(self.proc.children.items()):
            code=p.poll()
            if code is not None:
                self.note(f"{LABELS[role]} 已退出，退出码 {code}")
                del self.proc.children[role]
        p=self.proc.broker
        if p is not None and p.poll() is not None:
            self.note(f"Broker 进程已退出，退出码 {p.returncode}；日志：{self.proc.broker_log}")
            self.proc.broker=None
        active=self.proc.active_clients()
        broker=self.proc.broker_running()
        self.broker_card.update_value("运行中" if broker else "未托管","进程状态，不等同于 MQTT 就绪")
        self.client_card.update_value(f"{len(active)} / 3")
        for role,b in self.role_buttons.items():
            b.setEnabled(role not in active)
        self.open_all_button.setEnabled(len(active)<3)
        self.start_broker_button.setEnabled(not broker)
        self.stop_broker_button.setEnabled(broker and not active)
        self.check_button.setEnabled(self.probe_future is None)
        for widget in (self.host_edit,self.port_edit,self.auth_check,self.workspace_edit,
                       self.data_edit,self.broker_edit,*self.path_buttons,self.save_button):
            widget.setEnabled(not broker and not active)

    def closeEvent(self,event):
        if self.proc.active_clients():
            QMessageBox.information(self,"请先关闭客户端","为保护数据与后台任务，请先正常关闭三个客户端窗口。")
            event.ignore()
            return
        if self.proc.broker_running():
            answer=QMessageBox.question(self,"停止本机 Broker","关闭启动器将停止它创建的本机 Broker，是否继续？")
            if answer!=QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            try:
                self.proc.stop_broker()
            except Exception as exc:
                self.note(str(exc))
                event.ignore()
                return
        self.refresh_timer.stop()
        self.probe_pool.shutdown(wait=False,cancel_futures=True)
        event.accept()
