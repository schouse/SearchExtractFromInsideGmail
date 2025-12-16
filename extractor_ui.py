from __future__ import annotations
import os
import datetime

from PySide6.QtCore import Qt, QThread, QDate
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFormLayout, QHBoxLayout, QVBoxLayout,
    QLineEdit, QPushButton, QFileDialog, QMessageBox, QSpinBox, QLabel,
    QTableWidget, QTableWidgetItem, QDateEdit
)

from settings_store import SettingsStore
from worker import FetchWorker
from csv_store import init_index, already_seen, mark_seen, append_leads_to_csv
from lead_models import Lead

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("IndiaMART Leads → Master CSV (IMAP)")
        self.store = SettingsStore()

        # UI
        c = QWidget()
        self.setCentralWidget(c)

        self.edit_host = QLineEdit(self.store.get_imap_host())
        self.spin_port = QSpinBox()
        self.spin_port.setRange(1, 65535)
        self.spin_port.setValue(self.store.get_imap_port())

        self.edit_login = QLineEdit(self.store.get_login())
        self.edit_pass = QLineEdit()
        self.edit_pass.setEchoMode(QLineEdit.Password)
        # load password from keyring if possible
        pw = self.store.get_password(self.edit_login.text().strip())
        if pw:
            self.edit_pass.setText(pw)

        self.edit_csv = QLineEdit(self.store.get_csv_path())
        self.btn_browse = QPushButton("Browse…")
        self.btn_browse.clicked.connect(self.pick_csv)

        # New: user-adjustable "Date after" field
        self.date_after = QDateEdit()
        self.date_after.setCalendarPopup(True)
        self.date_after.setDisplayFormat("yyyy-MM-dd")
        # default to 3 days ago to mirror the current behavior
        self.date_after.setDate(QDate.currentDate().addDays(-3))
        self.date_after.setToolTip("Only consider emails received on or after this date.")

        self.lbl_lastuid = QLabel(f"Last UID: {self.store.get_last_uid()}")

        self.btn_test = QPushButton("Test Login")
        self.btn_fetch = QPushButton("Fetch New IndiaMART Leads")
        self.btn_open_csv = QPushButton("Open CSV Folder")
        self.btn_reset_uid = QPushButton("Reset Last UID")

        self.btn_test.clicked.connect(self.test_login)
        self.btn_fetch.clicked.connect(self.fetch_new)
        self.btn_open_csv.clicked.connect(self.open_csv_folder)
        self.btn_reset_uid.clicked.connect(self.reset_last_uid)

        self.status_label = QLabel("Ready.")

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            "UID", "Name", "Phone", "Email", "Item", "Message"
        ])
        self.table.horizontalHeader().setStretchLastSection(True)

        form = QFormLayout()
        form.addRow("IMAP Host", self.edit_host)
        form.addRow("IMAP Port", self.spin_port)
        form.addRow("Login", self.edit_login)
        form.addRow("Password", self.edit_pass)

        row_csv = QHBoxLayout()
        row_csv.addWidget(self.edit_csv, 1)
        row_csv.addWidget(self.btn_browse)
        form.addRow("Master CSV", row_csv)

        # Insert the new control into the form
        form.addRow("Date after", self.date_after)

        form.addRow("Progress", self.lbl_lastuid)

        btns = QHBoxLayout()
        btns.addWidget(self.btn_test)
        btns.addWidget(self.btn_fetch)
        btns.addWidget(self.btn_open_csv)
        btns.addWidget(self.btn_reset_uid)

        root = QVBoxLayout(c)
        root.addLayout(form)
        root.addLayout(btns)
        root.addWidget(self.status_label)
        root.addWidget(self.table, 1)

        self._thread: QThread | None = None
        self._worker: FetchWorker | None = None
        self._last_fetched: list[Lead] = []

        self.edit_login.editingFinished.connect(self._reload_password_from_keyring)

    def _reload_password_from_keyring(self):
        login = self.edit_login.text().strip()
        if login:
            pw = self.store.get_password(login)
            if pw and not self.edit_pass.text():
                self.edit_pass.setText(pw)

    def pick_csv(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Select master CSV file",
            self.edit_csv.text().strip() or os.getcwd(),
            "CSV files (*.csv)"
        )
        if path:
            if not path.lower().endswith(".csv"):
                path += ".csv"
            self.edit_csv.setText(path)

    def open_csv_folder(self):
        p = self.edit_csv.text().strip()
        if not p:
            QMessageBox.information(self, "CSV", "Set the CSV path first.")
            return
        folder = os.path.dirname(os.path.abspath(p))
        os.startfile(folder)  # Windows

    def reset_last_uid(self):
        resp = QMessageBox.question(
            self,
            "Reset Last UID",
            "Are you sure you want to reset the UID? All previously downloaded messages will once again be downloaded.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if resp == QMessageBox.Yes:
            self.store.set_last_uid(0)
            self.lbl_lastuid.setText(f"Last UID: {self.store.get_last_uid()}")
            self.status_label.setText("Last UID has been reset.")

    def _save_settings(self):
        self.store.set_imap_host(self.edit_host.text().strip())
        self.store.set_imap_port(self.spin_port.value())
        self.store.set_login(self.edit_login.text().strip())
        self.store.set_csv_path(self.edit_csv.text().strip())
        # Optional: persist the chosen date if your SettingsStore supports it
        # Example:
        # self.store.set_date_after(self.date_after.date().toString("yyyy-MM-dd"))

        # secure password store
        login = self.edit_login.text().strip()
        pw = self.edit_pass.text()
        if login and pw:
            self.store.set_password(login, pw)

    def closeEvent(self, event):
        self._save_settings()
        super().closeEvent(event)

    def test_login(self):
        try:
            from imap_client import ImapClient
            host = self.edit_host.text().strip()
            port = self.spin_port.value()
            login = self.edit_login.text().strip()
            pw = self.edit_pass.text()

            if not (host and login and pw):
                QMessageBox.warning(self, "Missing", "Host/Login/Password required.")
                return

            c = ImapClient(host, port)
            c.login(login, pw)
            c.logout()
            self._save_settings()
            QMessageBox.information(self, "OK", "IMAP login successful.")
        except Exception as e:
            QMessageBox.critical(self, "Login failed", str(e))

    def fetch_new(self):
        self._save_settings()

        host = self.edit_host.text().strip()
        port = self.spin_port.value()
        login = self.edit_login.text().strip()
        pw = self.edit_pass.text()
        csv_path = self.edit_csv.text().strip()
        last_uid = self.store.get_last_uid()

        if not (host and login and pw and csv_path):
            QMessageBox.warning(self, "Missing", "Host/Login/Password/CSV path required.")
            return

        # Convert the QDate to a Python date
        qd = self.date_after.date()
        date_after = datetime.date(qd.year(), qd.month(), qd.day())

        self.btn_fetch.setEnabled(False)
        self.status_label.setText("Starting…")

        self._thread = QThread()
        self._worker = FetchWorker(host, port, login, pw, last_uid, date_after)
        self._worker.moveToThread(self._thread)

        self._thread.started.connect(self._worker.run)
        self._worker.status.connect(self.status_label.setText)
        self._worker.error.connect(self._on_worker_error)
        self._worker.finished.connect(self._on_worker_finished)

        self._worker.finished.connect(self._thread.quit)
        self._worker.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)

        self._thread.start()

    def _on_worker_error(self, msg: str):
        self.btn_fetch.setEnabled(True)
        self.status_label.setText("Error.")
        QMessageBox.critical(self, "Fetch failed", msg)

    def _on_worker_finished(self, leads: list, new_last_uid: int):
        self.btn_fetch.setEnabled(True)
        self._last_fetched = list(leads)

        self._populate_table(self._last_fetched)

        # append to CSV with dedupe index
        csv_path = self.edit_csv.text().strip()
        con = init_index(csv_path)
        try:
            to_write = []
            for lead in self._last_fetched:
                if already_seen(con, lead.message_id, lead.imap_uid):
                    continue
                to_write.append(lead)

            try:
                written = append_leads_to_csv(csv_path, to_write)
            except PermissionError:
                QMessageBox.critical(
                    self,
                    "Cannot write CSV",
                    "The CSV file appears to be open in another program (e.g., Excel).\n"
                    "Please close the file and try again.\n\n"
                    f"Path:\n{csv_path}"
                )
                self.status_label.setText("Write failed: CSV file is in use.")
                return
            except OSError as e:
                QMessageBox.critical(
                    self,
                    "Cannot write CSV",
                    f"Failed to write to the CSV file.\n\n{e}\n\nPath:\n{csv_path}"
                )
                self.status_label.setText("Write failed.")
                return

            # Only mark seen after a successful write
            for lead in to_write:
                mark_seen(con, lead.message_id, lead.imap_uid)

            # update last UID
            if new_last_uid > self.store.get_last_uid():
                self.store.set_last_uid(new_last_uid)
            self.lbl_lastuid.setText(f"Last UID: {self.store.get_last_uid()}")

            self.status_label.setText(f"Fetched {len(leads)} email(s), wrote {written} new row(s).")
        finally:
            con.close()

    def _populate_table(self, leads: list[Lead]):
        self.table.setRowCount(0)
        for lead in leads:
            r = self.table.rowCount()
            self.table.insertRow(r)
            vals = [
                str(lead.imap_uid),
                lead.buyer_name,
                lead.buyer_phone,
                lead.buyer_email,
                lead.item_inquired,
                lead.buyer_message,
            ]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v or "")
                it.setFlags(it.flags() ^ Qt.ItemIsEditable)
                self.table.setItem(r, c, it)

if __name__ == "__main__":
    app = QApplication([])
    w = MainWindow()
    w.resize(1200, 800)
    w.show()
    app.exec()