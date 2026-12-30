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
    parser.add_argument("--open", action="store_true", help="Open the assistant window, including an existing session")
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
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from hashlib import sha256
    import psutil
    app = QApplication(sys.argv[:1])
    configure(app)
    psutil.cpu_percent()
    if not args.demo:
        data_dir().mkdir(exist_ok=True, parents=True)
        lock = QLockFile(str(data_dir() / "session.lock"))
        lock.setStaleLockTime(0)
        channel = "JarvisDesktop-" + sha256(str(data_dir().resolve()).encode()).hexdigest()[:24]
        if not lock.tryLock(0):
            caller = QLocalSocket()
            caller.connectToServer(channel)
            if caller.waitForConnected(1200):
                caller.disconnectFromServer()
                return 0
            QMessageBox.information(None, "Jarvis", "Jarvis is already running. Check the system tray.\nجارویس در حال اجراست. کنار ساعت را بررسی کن.")
            return 1
        listener = QLocalServer(app)
        listener.setSocketOptions(QLocalServer.UserAccessOption)
        QLocalServer.removeServer(channel)
        listener.listen(channel)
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
        if not args.demo:
            def open_existing():
                while listener.hasPendingConnections():
                    listener.nextPendingConnection().deleteLater()
                if window.isVisible() and not window.isMinimized():
                    window.raise_()
                    window.activateWindow()
                else:
                    window.show_main()
            listener.newConnection.connect(open_existing)
        if args.demo:
            window.status.setText(tr("Demo • simulated", "حالت نمایشی • بدون اجرا"))
        window.present(open_window=args.open)
        if not args.demo and listener.hasPendingConnections():
            open_existing()
        return app.exec()
    finally:
        mem.close()


if __name__ == "__main__":
    raise SystemExit(main())
