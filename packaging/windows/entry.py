"""Isolated entry point copied into app/ alongside main.py by the release builder."""
import os
from pathlib import Path
import subprocess
import sys

APP = Path(__file__).resolve().parent
PLUGINS = APP.parent / "runtime" / "Lib" / "site-packages" / "PySide6" / "plugins"


def self_test():
    """Exercise the actual desktop without opening the user's profile or running a command."""
    from PySide6.QtWidgets import QApplication
    from PySide6.QtNetwork import QNetworkAccessManager
    import psutil
    from jarvis import VERSION
    from jarvis.commands import Planner
    from jarvis.language import select
    from jarvis.memory import Memory
    from jarvis.runtime import bundled
    from jarvis.ui import Window, configure

    if not bundled() or not VERSION or not psutil.cpu_count():
        return 2
    app = QApplication([])
    configure(app)
    net = QNetworkAccessManager(app)
    mem = Memory(":memory:")
    try:
        mem.save(language="fa")
        select("fa")
        Planner(mem).plan("open youtube")
        window = Window(mem, scan=False, demo=True)
        window.show()
        app.processEvents()
        ok = not window.grab().isNull() and net.parent() is app
        window.close()
        app.processEvents()
        return 0 if ok else 3
    finally:
        mem.close()


def setup(kind):
    from jarvis.runtime import worker_env

    args = []
    if kind == "vision":
        print("1  OCR (Persian and English)\n2  Camera\n3  Public pages\n4  All three")
        choice = input("Choose 1-4 or Q to cancel: ").strip()
        if choice not in ("1", "2", "3", "4"):
            return 1
        args = [choice]
    folder = worker_env(kind)
    python = folder / "Scripts" / "python.exe"
    if not python.is_file() or subprocess.call([str(python), "-I", "-m", "pip", "--version"]):
        print("Preparing the optional environment. This can take a minute.", flush=True)
        subprocess.run([sys.executable, "-I", "-m", "venv", str(folder)], check=True)
    return subprocess.call([str(python), "-X", "utf8", "-m", "tools.setup_" + kind, *args], cwd=APP)


def start(args):
    os.chdir(APP)
    sys.path.insert(0, str(APP))
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSAFEPATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
        os.environ.pop(key, None)
    os.environ.update(PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
                      PYTHONUTF8="1", QT_PLUGIN_PATH=str(PLUGINS))
    if args in (["--setup-voice"], ["--setup-vision"]):
        return setup(args[0][8:])
    if args == ["--check-ollama"]:
        from tools.check_ollama import main
        return main()
    if args and args[0] == "--download-ollama" and args[1:] in ([], ["--resume"], ["--fresh"]):
        from tools.download_ollama import main
        sys.argv[1:] = args[1:]
        return main()
    if args == ["--self-test"]:
        return self_test()
    if args not in ([], ["--demo"]):
        return 64
    from main import main
    return main()


if __name__ == "__main__":
    try:
        result = start(sys.argv[1:])
    except KeyboardInterrupt:
        raise SystemExit("Cancelled. You can run setup again to resume.") from None
    except Exception:
        if sys.stderr is None:
            raise SystemExit(70) from None
        raise
    raise SystemExit(result)
