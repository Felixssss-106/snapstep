"""冒烟测试：启动打包好的 SnapStep.exe，确认进程存活后退出。

只验证「exe 能启动并常驻」，不触发录制、不改用户配置。
用法：python scripts/smoke_exe.py
"""

import subprocess
import sys
import time
from pathlib import Path

EXE = Path(__file__).resolve().parents[1] / "dist" / "SnapStep.exe"


def snapstep_running() -> bool:
    try:
        import psutil
    except ImportError:
        # 没有 psutil 时退化为只检查 Popen 句柄
        return True
    for proc in psutil.process_iter(["name"]):
        if (proc.info["name"] or "").lower() == "snapstep.exe":
            return True
    return False


def main() -> int:
    if not EXE.is_file():
        print("exe 不存在：先运行 pyinstaller snapstep.spec")
        return 2
    proc = subprocess.Popen([str(EXE)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ok = False
    try:
        for _ in range(30):
            time.sleep(1)
            if proc.poll() is not None:
                print(f"exe 提前退出，返回码 {proc.returncode}")
                return 1
            if snapstep_running():
                ok = True
                break
        print("进程存活：", ok)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
