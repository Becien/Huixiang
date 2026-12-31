"""Windowless double-click launcher; start.py remains the CLI entry."""
from pathlib import Path
import contextlib
import ctypes
import hashlib
import os
import runpy
import sys
import traceback

ROOT = Path(__file__).resolve().parent

def message(text, flags=0x10):
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, str(text), "绘相", flags)
    else:
        print(text, file=sys.stderr)

@contextlib.contextmanager
def instance():
    # Local mutex is scoped to this installation, released automatically at exit.
    # It does not lock ordinary CLI or MCP sessions.
    if sys.platform != "win32":
        yield True
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    name = "Local\\HuixiangManual-" + hashlib.sha256(os.path.normcase(str(ROOT)).encode("utf-8")).hexdigest()
    handle = kernel.CreateMutexW(None, False, name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    already_running = ctypes.get_last_error() == 183
    try:
        yield not already_running
    finally:
        kernel.CloseHandle(handle)

def launch():
    os.chdir(ROOT)
    sys.argv = [str(ROOT / "start.py"), "ui"]
    with instance() as acquired:
        if not acquired:
            message("绘相已经启动，请使用现有浏览器标签页。", 0x40)
            return
        # The normal program prints its token-bearing localhost URL. Do not
        # persist that output to a file. Provide actual streams for pythonw too.
        with open(os.devnull, "w", encoding="utf-8") as sink:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                runpy.run_path(str(ROOT / "start.py"), run_name="__main__")

def main():
    try:
        launch()
    except SystemExit as exc:
        if exc.code not in (None, 0):
            message(exc.code)
    except Exception:
        # Unexpected startup failure: retain traceback locally for diagnosis.
        trace = traceback.format_exc()
        try:
            folder = Path(os.getenv("WHOLE53_WORK", str(ROOT / "workspace")))
            folder.mkdir(parents=True, exist_ok=True)
            log = folder / "launcher-error.log"
            log.write_text(trace, encoding="utf-8")
            message("绘相启动失败。详情见：\n" + str(log))
        except OSError:
            message("绘相启动失败。\n" + trace[-1500:])

if __name__ == "__main__":
    main()
