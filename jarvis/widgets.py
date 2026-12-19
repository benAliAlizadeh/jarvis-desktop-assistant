"""Shared Qt widgets."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QLineEdit, QHBoxLayout, QComboBox, QMessageBox
from .language import tr


def label(text, style=""):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(style)
    return w


def button(text, slot, style=""):
    w = QPushButton(text)
    w.setObjectName(style)
    w.setCursor(Qt.PointingHandCursor)
    w.clicked.connect(lambda checked=False: slot())
    return w


def line(hint):
    w = QLineEdit()
    w.setPlaceholderText(hint)
    w.setClearButtonEnabled(True)
    w.setMaxLength(2048)
    return w


def row(*widgets):
    box = QHBoxLayout()
    box.setSpacing(9)
    for item in widgets:
        if item is None:
            box.addStretch()
        else:
            box.addWidget(item)
    return box


def combo(items):
    w = QComboBox()
    for code, name in items:
        w.addItem(name, code)
    return w


def ask(parent, title, message):
    box = QMessageBox(parent)
    box.setTextFormat(Qt.PlainText)
    box.setWindowTitle(title)
    if len(message) > 460 or message.count("\n") > 8:
        box.setText(tr("Review all details before confirming.", "جزئیات کامل را پیش از تأیید بررسی کن."))
        box.setDetailedText(message)
        for b in box.buttons():
            if box.buttonRole(b) == QMessageBox.ActionRole:
                b.click()
    else:
        box.setText(message)
    yes = box.addButton(tr("Confirm", "تأیید"), QMessageBox.AcceptRole)
    no = box.addButton(tr("Cancel", "لغو"), QMessageBox.RejectRole)
    box.setDefaultButton(no)
    box.exec()
    return box.clickedButton() is yes
