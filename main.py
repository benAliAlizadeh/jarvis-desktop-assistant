"""GUI entry point. --version and --plan do not require Qt or Windows."""
import argparse
import sys
from dataclasses import asdict
import json
from jarvis import VERSION
from jarvis.language import select, tr
from jarvis.commands import Planner
from jarvis.memory import Memory, data_dir


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--plan", help="Preview a command without launching it")
    parser.add_argument("--demo", action="store_true", help="Use temporary settings and simulate launches")
    args = parser.parse_args()
    if args.plan is not None:
        mem = Memory(":memory:")
        try:
            print(json.dumps(asdict(Planner(mem).plan(args.plan)), ensure_ascii=False))
        finally:
            mem.close()
        return 0
    from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog
    from jarvis.ui import Window, configure
    from PySide6.QtCore import QLockFile
    import psutil
    app = QApplication(sys.argv[:1])
    configure(app)
    psutil.cpu_percent()
    if not args.demo:
        data_dir().mkdir(exist_ok=True, parents=True)
        lock = QLockFile(str(data_dir() / "session.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            QMessageBox.information(None, "Jarvis", "Jarvis is already running. Check the system tray.\nجارویس در حال اجراست. کنار ساعت را بررسی کن.")
            return 1
    try:
        mem = Memory(":memory:" if args.demo else None)
    except Exception as exc:
        QMessageBox.critical(None, "Jarvis", str(exc))
        return 1
    try:
        if mem.needs_language() and not args.demo:
            language, ok = QInputDialog.getItem(app.activeWindow(), "JARVIS",
                                               "Choose your language   /   انتخاب زبان",
                                               ["English", "فارسی"], 0, False)
            if not ok:
                return 0
            mem.save(language="fa" if language == "فارسی" else "en")
        if args.demo:
            mem.save(language="en")
        select(mem.settings()["language"])
        window = Window(mem, scan=not args.demo, demo=args.demo)
        if args.demo:
            window.status.setText(tr("Demo • simulated", "حالت نمایشی • بدون اجرا"))
        window.present()
        return app.exec()
    finally:
        mem.close()


if __name__ == "__main__":
    raise SystemExit(main())
