from __future__ import annotations
from PySide6.QtCore import QObject, Signal, Slot
from lead_models import Lead
from imap_client import ImapClient
from indiamart_parser import parse_indiamart_html
import datetime

class FetchWorker(QObject):
    finished = Signal(list, int)        # leads, new_last_uid
    error = Signal(str)
    status = Signal(str)

    def __init__(self, host: str, port: int, login: str, password: str, last_uid: int, date_after: datetime.date):
        super().__init__()
        self.host = host
        self.port = port
        self.login = login
        self.password = password
        self.last_uid = last_uid
        self.date_after = date_after

    @Slot()
    def run(self):
        try:
            self.status.emit(f"Connecting to {self.host}:{self.port} …")
            imap = ImapClient(self.host, self.port)
            imap.login(self.login, self.password)
            try:
                self.status.emit("Searching IndiaMART leads …")
                items = imap.fetch_new_indiamart(self.last_uid, self.date_after)

                leads = []
                new_last = self.last_uid
                for uid, raw in items:
                    from_, subject, date, message_id = imap.parse_envelope(raw)
                    html = imap.extract_html(raw)
                    if not html:
                        continue

                    parsed = parse_indiamart_html(html)
                    lead = Lead(
                        received_dt=date,
                        from_email=from_,
                        subject=subject,
                        message_id=message_id,
                        imap_uid=uid,
                        buyer_name=parsed.get("buyer_name", ""),
                        buyer_email=parsed.get("buyer_email", ""),
                        buyer_phone=parsed.get("buyer_phone", ""),
                        buyer_address=parsed.get("buyer_address", ""),
                        item_inquired=parsed.get("item_inquired", ""),
                        buyer_message=parsed.get("buyer_message", ""),
                        extras=parsed.get("extras", {}) or {},
                    )
                    leads.append(lead)
                    new_last = max(new_last, uid)

                self.finished.emit(leads, new_last)
            finally:
                imap.logout()
        except Exception as e:
            self.error.emit(str(e))