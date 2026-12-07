"""Build a portable Windows x64 onedir release without copying private data."""
import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
RELEASE_NAME="IoT-Environmental-Monitoring-v1.0"
APP_NAMES=("Launcher.exe","Publisher.exe","Subscriber.exe","Analysis.exe")
REQUIRED_ASSETS=(
    "assets/iot_monitor_v10.ico",
    "config/app_v10.example.json",
    "docs/release_v10.md",
    "release_v10/Readme.template.txt",
    "data/sample/release_v10/temperature.txt",
    "data/sample/release_v10/humidity.txt",
    "data/sample/release_v10/pressure.txt",
)
OPTIONAL_DOCS=(
    "docs/requirements.md","docs/architecture.md","docs/interface_v02.md",
    "docs/mqtt_deployment.md","docs/analysis_v07.md","docs/gui_v08.md",
    "docs/lan_deployment_v09.md",
    "docs/environment_v102.md","docs/maintenance_v102.md",
    "docs/mqtt-protocol.md","docs/forecast_v06.md","config/README.md",
)
MODULES=("PyInstaller","PySide6","numpy","pandas","matplotlib","paho")
DISTRIBUTIONS=("pyinstaller","PySide6","shiboken6","numpy","pandas","matplotlib","paho-mqtt","scipy")


def pyinstaller_command(root,stage,python=None):
    return [
        str(python or sys.executable),"-m","PyInstaller",
        "--onedir","--windowed","--noconfirm","--name","IoTMonitor",
        "--contents-directory","_internal",
        "--paths",str(root),
        "--distpath",str(stage/"dist"),"--workpath",str(stage/"work"),
        "--specpath",str(stage),
        "--icon",str(root/"assets"/"iot_monitor_v10.ico"),
        "--hidden-import","matplotlib.backends.backend_agg",
        "--exclude-module","PyQt5","--exclude-module","PyQt6","--exclude-module","PySide2",
        str(root/"scripts"/"release_entry_v10.py"),
    ]


def check_sources(root):
    required=REQUIRED_ASSETS+(
        "scripts/release_entry_v10.py","release_v10/entry.py","release_v10/launcher.py",
        "publisher/gui.py","subscriber/gui.py","analysis/gui.py",
        "common/gui_v08.py","common/runtime_v08.py","common/plot_v08.py",
        "common/plot_math_v08.py","common/data_reader.py","common/protocol_v02.py",
        "common/storage.py","analysis/v07_data.py","analysis/v07_export.py",
        "models/forecast_v07.py",
    )
    missing=[name for name in required if not (root/name).is_file()]
    if missing:
        raise FileNotFoundError("缺少前置版本或 v1.0 文件：\n"+"\n".join(missing))


def sha256(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def metadata(root):
    versions={}
    for dist in DISTRIBUTIONS:
        try:
            versions[dist]=importlib.metadata.version(dist)
        except importlib.metadata.PackageNotFoundError:
            pass
    info={"version":"1.0.2-candidate","python":platform.python_version(),
          "platform":platform.system(),"machine":platform.machine(),
          "dependencies":versions,"git_commit":None,"working_tree_dirty":None}
    try:
        head=subprocess.run(["git","rev-parse","HEAD"],cwd=root,capture_output=True,
                            text=True,check=True,timeout=10)
        state=subprocess.run(["git","status","--porcelain"],cwd=root,capture_output=True,
                             text=True,check=True,timeout=10)
        info["git_commit"]=head.stdout.strip()
        info["working_tree_dirty"]=bool(state.stdout.strip())
    except (OSError,subprocess.SubprocessError):
        pass
    return info


def prepare_distribution(bundle,root,info):
    """Only explicit public files are copied into an already built fresh bundle."""
    executable=bundle/"IoTMonitor.exe"
    if not executable.is_file() or not (bundle/"_internal").is_dir():
        raise ValueError("PyInstaller onedir 输出不完整")
    for name in APP_NAMES:
        target=bundle/name
        if target.exists():
            raise FileExistsError(target)
        shutil.copy2(executable,target)
    executable.unlink()
    for name in REQUIRED_ASSETS+OPTIONAL_DOCS:
        source=root/name
        if not source.is_file():
            if name in REQUIRED_ASSETS:
                raise FileNotFoundError(source)
            continue
        dest=bundle/name
        if name=="release_v10/Readme.template.txt":
            dest=bundle/"Readme.txt"
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(source,dest)
    for part in ("runtime","results","data/raw","broker"):
        (bundle/part).mkdir(parents=True,exist_ok=True)
    (bundle/"data/raw/README.txt").write_text(
        "Place the three authorized course TXT files here. No original observations are bundled.\n",
        encoding="utf-8")
    (bundle/"broker/README.txt").write_text(
        "Install Eclipse Mosquitto separately on the Broker host. The launcher finds the installed executable "
        "or accepts its explicit path. It only starts a loopback demo listener. "
        "Use the v0.9 deployment guide for authenticated LAN operation.\n",encoding="utf-8")
    info=dict(info)
    info["executables_sha256"]={name:sha256(bundle/name) for name in APP_NAMES}
    (bundle/"BUILD_INFO.json").write_text(json.dumps(info,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")



def public_paths():
    """Explicitly permitted files in the prepared bundle (not runtime data)."""
    return tuple("Readme.txt" if n=="release_v10/Readme.template.txt" else n
                 for n in REQUIRED_ASSETS) + OPTIONAL_DOCS + (
        "BUILD_INFO.json","data/raw/README.txt","broker/README.txt",
    )


def validate_prepared_bundle(bundle):
    """Reject incomplete staging output before creating a destination."""
    if not (bundle/"_internal").is_dir():
        raise ValueError("暂存构建缺少 _internal")
    if not any(p.is_file() for p in (bundle/"_internal").rglob("*")):
        raise ValueError("暂存构建的 _internal 为空")
    info=json.loads((bundle/"BUILD_INFO.json").read_text(encoding="utf-8"))
    hashes=info["executables_sha256"]
    if set(hashes)!=set(APP_NAMES):
        raise ValueError("BUILD_INFO.json 中的入口清单不完整")
    for name in APP_NAMES:
        p=bundle/name
        if not p.is_file() or sha256(p)!=hashes[name]:
            raise ValueError("可执行文件缺失或校验失败："+name)
    mandatory=set(public_paths())-set(OPTIONAL_DOCS)
    for name in mandatory:
        if not (bundle/name).is_file():
            raise FileNotFoundError(bundle/name)


def check_destination(target):
    """Detect an unavailable destination before starting the long compilation."""
    if target.exists():
        raise FileExistsError(f"{target} 已存在；请先将旧版本或未完成目录移走，不会自动覆盖")
    target.parent.mkdir(parents=True,exist_ok=True)
    # Verify actual ability to create a child directory and write files,
    # rather than inferring it from os.access on Windows.
    with tempfile.TemporaryDirectory(prefix=".iot_publish_check_",dir=target.parent) as folder:
        (Path(folder)/"write_check.txt").write_text("ok",encoding="ascii")


def staged_bundle(stage,root=ROOT):
    """Allow explicit recovery only from this repository's build staging area."""
    stage=Path(stage).expanduser().resolve()
    if stage.parent!=(root/"build").resolve() or not stage.name.startswith("release_v10_"):
        raise ValueError("暂存目录必须位于本仓库 build/release_v10_* 下")
    bundle=stage/"dist"/"IoTMonitor"
    if not bundle.is_dir():
        raise FileNotFoundError(bundle)
    validate_prepared_bundle(bundle)
    return bundle


def tree_sizes(folder):
    return {p.relative_to(folder).as_posix():p.stat().st_size
            for p in folder.rglob("*") if p.is_file()}


def publish_bundle(bundle,target):
    """Copy into a new destination; never rename a populated directory.

    Preserve the source on success and failure. An incomplete output is
    marked and must be moved aside by the user before retrying.
    """
    validate_prepared_bundle(bundle)
    target.parent.mkdir(parents=True,exist_ok=True)
    # Atomic exclusive creation: never copy into an existing release.
    target.mkdir(exist_ok=False)
    marker=target/"BUILD_INCOMPLETE.txt"
    marker.write_text("Incomplete release. Do not run or distribute.\n",encoding="ascii")
    try:
        print("Publishing shared dependencies (copy, no directory rename)...",flush=True)
        shutil.copytree(bundle/"_internal",target/"_internal")
        for name in APP_NAMES+public_paths():
            src=bundle/name
            if not src.is_file():
                continue  # optional documents only; mandatory assets validated above
            dst=target/name
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(src,dst)
        # Deliberately create clean directories, never copy existing DB, logs,
        # credentials, raw observations or results from a recovered build.
        for part in ("runtime","results","data/raw","broker"):
            (target/part).mkdir(parents=True,exist_ok=True)
        validate_prepared_bundle(target)
        if tree_sizes(bundle/"_internal")!=tree_sizes(target/"_internal"):
            raise IOError("共享运行依赖文件清单或大小不一致")
        marker.unlink()
    except BaseException:
        print("PUBLISH_INCOMPLETE:",target,flush=True)
        print("暂存构建保留在：",bundle,flush=True)
        raise


def run_pyinstaller(command,stage):
    """Keep the full build output in the persistent staging directory."""
    env=os.environ.copy()
    env["PYTHONIOENCODING"]="utf-8"
    with (stage/"build.log").open("w",encoding="utf-8") as log:
        with subprocess.Popen(command,cwd=ROOT,env=env,stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,encoding="utf-8",
                              errors="replace",bufsize=1) as proc:
            for line in proc.stdout:
                log.write(line)
                log.flush()
                print(line,end="",flush=True)
            code=proc.wait()
            if code:
                raise subprocess.CalledProcessError(code,command)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group()
    group.add_argument("--check",action="store_true",help="Check source and dependencies without building")
    group.add_argument("--publish-staged",type=Path,help="Publish a previously prepared staging directory without recompiling")
    args=p.parse_args(argv)
    stage=None
    target=ROOT/"dist"/RELEASE_NAME
    try:
        if os.name!="nt" or sys.maxsize<=2**32:
            raise RuntimeError("请在目标 Windows 64 位 Python 环境构建 EXE")
        print("Output:",target,flush=True)
        if args.publish_staged:
            stage=args.publish_staged.resolve()
            bundle=staged_bundle(stage)
            check_destination(target)
            print("Using prepared build:",bundle,flush=True)
        else:
            check_sources(ROOT)
            missing=[name for name in MODULES if importlib.util.find_spec(name) is None]
            if missing:
                raise RuntimeError("缺少依赖："+", ".join(missing)+"；请检查 requirements.txt")
            subprocess.run([sys.executable,"-m","pip","check"],cwd=ROOT,check=True)
            print("Source files and Python dependency check: OK",flush=True)
            if args.check:
                if not target.exists():
                    check_destination(target)
                    print("Destination write check: OK",flush=True)
                else:
                    print("Existing release preserved; move it aside before a new build.",flush=True)
                print("BUILD_CHECK_OK",flush=True)
                return 0
            check_destination(target)
            build=ROOT/"build"
            build.mkdir(exist_ok=True)
            # mkdtemp deliberately does NOT clean on exit. A successful build
            # can be published again without repeating PyInstaller analysis.
            stage=Path(tempfile.mkdtemp(prefix="release_v10_",dir=build))
            print("Persistent build staging:",stage,flush=True)
            command=pyinstaller_command(ROOT,stage)
            print("Building shared runtime...",flush=True)
            run_pyinstaller(command,stage)
            bundle=stage/"dist"/"IoTMonitor"
            prepare_distribution(bundle,ROOT,metadata(ROOT))
            validate_prepared_bundle(bundle)
            print("STAGED_BUILD_OK",bundle,flush=True)
        publish_bundle(bundle,target)
        print("BUILD_OK",target,flush=True)
        print("Staging retained:",stage,flush=True)
        print("Run scripts.smoke_release_v10 next; BUILD_OK alone is not acceptance.",flush=True)
        return 0
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError) as exc:
        print("BUILD_FAILED:",exc,flush=True)
        if stage is not None:
            print("Staging directory retained (if created):",stage,flush=True)
            print("If BUILD_INFO.json and all staged files exist, retry publishing with:",flush=True)
            print(f'python -m scripts.build_release_v10 --publish-staged "{stage}"',flush=True)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
