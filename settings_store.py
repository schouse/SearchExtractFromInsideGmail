from __future__ import annotations
from PySide6.QtCore import QSettings
import keyring

SERVICE_NAME = "Biozen_IndiaMART_IMAP"

class SettingsStore:
    def __init__(self):
        self.qs = QSettings("Biozen", "IndiaMARTLeadSaver")

    def get_provider(self) -> str:
        return self.qs.value("provider", "GoDaddy Professional Email", type=str)

    def set_provider(self, v: str) -> None:
        self.qs.setValue("provider", v)

    def get_imap_host(self) -> str:
        return self.qs.value("imap_host", "imap.gmail.com", type=str)

    def set_imap_host(self, v: str) -> None:
        self.qs.setValue("imap_host", v)

    def get_imap_port(self) -> int:
        return int(self.qs.value("imap_port", 993))

    def set_imap_port(self, v: int) -> None:
        self.qs.setValue("imap_port", int(v))

    def get_login(self) -> str:
        return self.qs.value("login", "", type=str)

    def set_login(self, v: str) -> None:
        self.qs.setValue("login", v)

    def get_csv_path(self) -> str:
        return self.qs.value("csv_path", "", type=str)

    def set_csv_path(self, v: str) -> None:
        self.qs.setValue("csv_path", v)

    def get_last_uid(self) -> int:
        return int(self.qs.value("last_uid", 0))

    def set_last_uid(self, v: int) -> None:
        self.qs.setValue("last_uid", int(v))

    # Secure password store (Windows Credential Manager via keyring)
    def get_password(self, login: str) -> str:
        if not login:
            return ""
        return keyring.get_password(SERVICE_NAME, login) or ""

    def set_password(self, login: str, password: str) -> None:
        if not login:
            return
        keyring.set_password(SERVICE_NAME, login, password)

    def clear_password(self, login: str) -> None:
        if not login:
            return
        try:
            keyring.delete_password(SERVICE_NAME, login)
        except Exception:
            pass
