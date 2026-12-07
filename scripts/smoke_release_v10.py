"""Launch four isolated source/frozen GUI checks and collect exit codes."""
import argparse
from pathlib import Path
import os
import subprocess
import sys
import uuid

from scripts.build_release_v10 import ROOT,RELEASE_NAME,APP_NAMES

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",action="store_true",help="Test the source application before building")
    p.add_argument("--dist",type=Path,default=ROOT/"dist"/RELEASE_NAME)
    a=p.parse_args(argv)
    dist=a.dist.resolve()
    if not a.source:
        if (dist/"BUILD_INCOMPLETE.txt").exists():
            print("Incomplete release: publish must finish before smoke testing")
            return 1
        missing=[name for name in APP_NAMES if not (dist/name).is_file()]
        if missing or not (dist/"_internal").is_dir():
            print("Missing built release files:",missing)
            return 1
    folder=ROOT/"runtime"
    folder.mkdir(exist_ok=True)
    lines=[]
    def log(text):
        text=str(text)
        lines.append(text)
        print(text,flush=True)
        (folder/"release_smoke_v10.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
    passed=[]
    for name in APP_NAMES:
        role=Path(name).stem.lower()
        if a.source:
            command=[sys.executable,"-m","release_v10.entry","--role",role,"--smoke"]
            cwd=ROOT
        else:
            command=[str(dist/name),"--smoke"]
            cwd=dist
        try:
            token=uuid.uuid4().hex
            result=subprocess.run(command+["--smoke-id",token],cwd=cwd,timeout=90)
            report=cwd/"runtime"/"logs"/f"{role}_smoke_{token}.log"
            marker=f"RELEASE_SMOKE_OK {role}"
            ok=(result.returncode==0 and report.is_file() and
                marker in report.read_text(encoding="utf-8",errors="replace").splitlines())
            log(f"{role}: {'PASS' if ok else 'FAIL'} | exit={result.returncode} (0x{result.returncode & 0xffffffff:08X})")
        except (OSError,subprocess.TimeoutExpired) as exc:
            ok=False
            log(f"{role}: FAIL | {exc}")
        passed.append(ok)
    log("RELEASE_SMOKE_ALL_OK" if all(passed) else "RELEASE_SMOKE_FAILED")
    log("Logs: "+str((ROOT if a.source else dist)/"runtime"/"logs"))
    return 0 if all(passed) else 1

if __name__=="__main__":
    raise SystemExit(main())
