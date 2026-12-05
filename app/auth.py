"""Benutzerrollen: Benutzer (nur bedienen) und Admin (alles umstellen, mit Passwort).

Gespeichert wird nie das Passwort selbst, sondern nur Salt + PBKDF2-Hash in der config.json.
"""
import hashlib
import hmac
import secrets

from PySide6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout)

from .config import AppConfig

ITERATIONS = 200_000
MIN_LENGTH = 4


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)


def has_password(cfg: AppConfig) -> bool:
    return bool(cfg.admin_salt and cfg.admin_hash)


def set_password(cfg: AppConfig, password: str) -> None:
    salt = secrets.token_bytes(16)
    cfg.admin_salt = salt.hex()
    cfg.admin_hash = _hash(password, salt).hex()


def check_password(cfg: AppConfig, password: str) -> bool:
    try:
        salt = bytes.fromhex(cfg.admin_salt)
        expected = bytes.fromhex(cfg.admin_hash)
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(_hash(password, salt), expected)


class _PasswordDialog(QDialog):
    def __init__(self, title: str, info: str, ok_text: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(min(420, self.screen().availableGeometry().width() - 12))

        head = QLabel(title)
        head.setObjectName("DialogTitle")
        text = QLabel(info)
        text.setObjectName("Muted")
        text.setWordWrap(True)

        self.form = QFormLayout()
        self.form.setHorizontalSpacing(14)
        self.form.setVerticalSpacing(10)

        self.error = QLabel()
        self.error.setObjectName("Error")
        self.error.setWordWrap(True)
        self.error.hide()

        cancel = QPushButton("Abbrechen")
        cancel.clicked.connect(self.reject)
        ok = QPushButton(ok_text)
        ok.setObjectName("Primary")
        ok.setDefault(True)
        ok.clicked.connect(self._submit)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)

        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(14)
        v.addWidget(head)
        v.addWidget(text)
        v.addLayout(self.form)
        v.addWidget(self.error)
        v.addLayout(buttons)

    def add_field(self, label: str) -> QLineEdit:
        e = QLineEdit()
        e.setEchoMode(QLineEdit.EchoMode.Password)
        self.form.addRow(label, e)
        return e

    def fail(self, message: str, field: QLineEdit):
        self.error.setText(message)
        self.error.show()
        field.selectAll()
        field.setFocus()
        self.adjustSize()

    def _submit(self):
        raise NotImplementedError


class LoginDialog(_PasswordDialog):
    def __init__(self, cfg: AppConfig, parent=None):
        super().__init__("Admin-Anmeldung", "Zum Umstellen brauchst du das Admin-Passwort.", "Anmelden", parent)
        self.cfg = cfg
        self.password = self.add_field("Passwort")
        self.password.setFocus()

    def _submit(self):
        if check_password(self.cfg, self.password.text()):
            self.accept()
        else:
            self.fail("Falsches Passwort.", self.password)


class NewPasswordDialog(_PasswordDialog):
    """Erstes Passwort festlegen oder vorhandenes ändern (dann mit Abfrage des alten)."""

    def __init__(self, cfg: AppConfig, parent=None):
        change = has_password(cfg)
        super().__init__(
            "Passwort ändern" if change else "Admin-Passwort festlegen",
            "Gib das alte und zweimal das neue Passwort ein." if change else
            "Es ist noch kein Admin-Passwort gesetzt. Lege jetzt eines fest und merke es dir.",
            "Speichern", parent)
        self.cfg = cfg
        self.old = self.add_field("Altes Passwort") if change else None
        self.new = self.add_field("Neues Passwort")
        self.repeat = self.add_field("Wiederholen")
        (self.old or self.new).setFocus()

    def _submit(self):
        if self.old is not None and not check_password(self.cfg, self.old.text()):
            self.fail("Das alte Passwort ist falsch.", self.old)
        elif len(self.new.text()) < MIN_LENGTH:
            self.fail(f"Das Passwort braucht mindestens {MIN_LENGTH} Zeichen.", self.new)
        elif self.new.text() != self.repeat.text():
            self.fail("Die beiden neuen Passwörter sind nicht gleich.", self.repeat)
        else:
            set_password(self.cfg, self.new.text())
            self.accept()
