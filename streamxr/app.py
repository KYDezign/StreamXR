import sys
import traceback
from datetime import datetime

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from . import paths
from .backend import Backend


def _install_excepthook():
    def hook(exc_type, exc, tb):
        try:
            f = paths.log_dir() / "crash.log"
            with open(f, "a", encoding="utf-8") as fh:
                fh.write("[%s]\n%s\n" % (datetime.now().isoformat(timespec="seconds"),
                                        "".join(traceback.format_exception(exc_type, exc, tb))))
        finally:
            sys.__excepthook__(exc_type, exc, tb)
    sys.excepthook = hook


def main():
    _install_excepthook()
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("StreamXR")
    app.setOrganizationName("StreamXR")

    engine = QQmlApplicationEngine()
    backend = Backend()
    engine.rootContext().setContextProperty("backend", backend)
    engine.load(QUrl.fromLocalFile(str(paths.qml_dir() / "Main.qml")))
    if not engine.rootObjects():
        sys.exit(1)
    sys.exit(app.exec())
