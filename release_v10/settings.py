"""Non-secret configuration. All runtime paths are external to the frozen bundle."""
from dataclasses import dataclass, asdict
from pathlib import Path
import json
import os
import re
import sys
import tempfile

ROLES=("publisher","subscriber","analysis")
EXES={"launcher":"Launcher.exe","publisher":"Publisher.exe",
      "subscriber":"Subscriber.exe","analysis":"Analysis.exe"}

def app_root():
    if getattr(sys,"frozen",False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]

@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 1883
    role_auth: bool = False
    workspace: str = "."
    data_dir: str = "data/raw"
    mosquitto_exe: str = ""

    def validate(self):
        if not isinstance(self.host,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,252}",self.host):
            raise ValueError("Broker 地址应为主机名或 IP，不含协议、空格、路径")
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("端口必须在 1–65535 范围内")
        if type(self.role_auth) is not bool:
            raise ValueError("role_auth 必须为布尔值")
        for name in ("workspace","data_dir","mosquitto_exe"):
            value=getattr(self,name)
            if not isinstance(value,str) or "\x00" in value or "\n" in value or "\r" in value:
                raise ValueError("无效路径：" + name)
            if name!="mosquitto_exe" and not value.strip():
                raise ValueError("路径不能为空：" + name)
        return self

    def resolve(self,root,value):
        p=Path(value).expanduser()
        return (p if p.is_absolute() else root/p).resolve()

    def work_path(self,root):
        return self.resolve(root,self.workspace)

    def data_path(self,root):
        return self.resolve(root,self.data_dir)

    def username(self,role):
        if role not in ROLES:
            raise ValueError("未知角色")
        return role if self.role_auth else ""

def settings_path(root):
    return root/"runtime"/"app_v10.json"

def load(root):
    p=settings_path(root)
    if not p.exists():
        return Settings()
    obj=json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(obj,dict):
        raise ValueError("配置必须为 JSON 对象")
    # Unknown keys (including accidental credentials) are rejected.
    return Settings(**obj).validate()

def save(root,settings):
    settings.validate()
    path=settings_path(root)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,
                                         prefix=".app_v10_",delete=False) as f:
            temp=Path(f.name)
            json.dump(asdict(settings),f,ensure_ascii=False,indent=2)
            f.write("\n")
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():
            temp.unlink()
    return path

def role_from_args(role, executable):
    if role:
        if role not in EXES:
            raise ValueError("未知角色：" + role)
        return role
    return {Path(name).stem.lower():r for r,name in EXES.items()}.get(
        Path(executable).stem.lower(),"launcher")

def launch_command(root, role, frozen=None, executable=None):
    if role not in ROLES:
        raise ValueError("未知客户端")
    frozen=getattr(sys,"frozen",False) if frozen is None else frozen
    if frozen:
        return [str(root/EXES[role])]
    return [str(executable or sys.executable),"-m","release_v10.entry","--role",role]
