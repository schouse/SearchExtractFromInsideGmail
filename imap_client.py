from __future__ import annotations
import imaplib
import email
import datetime
from email.message import Message
from typing import List, Tuple, Optional

def _get_header(msg: Message, name: str) -> str:
    v = msg.get(name, "")
    return v.strip() if isinstance(v, str) else str(v)

def _extract_html(msg: Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if ctype == "text/html" and "attachment" not in disp.lower():
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset() or "utf-8"
                return payload.decode(charset, errors="ignore")
        # fallback to text/plain
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset() or "utf-8"
                return "<pre>" + payload.decode(charset, errors="ignore") + "</pre>"
        return ""
    else:
        payload = msg.get_payload(decode=True) or b""
        charset = msg.get_content_charset() or "utf-8"
        if msg.get_content_type() == "text/html":
            return payload.decode(charset, errors="ignore")
        return "<pre>" + payload.decode(charset, errors="ignore") + "</pre>"

def _imap_since_date(days: int) -> str:
    # IMAP requires English month abbreviations
    months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    d = datetime.datetime.utcnow() - datetime.timedelta(days=days)
    return f"{d.day:02d}-{months[d.month-1]}-{d.year}"

def _imap_date_from_date(d: datetime.date) -> str:
    months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    return f"{d.day:02d}-{months[d.month-1]}-{d.year}"

class ImapClient:
    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self.conn: Optional[imaplib.IMAP4_SSL] = None

    def login(self, username: str, password: str) -> None:
        self.conn = imaplib.IMAP4_SSL(self.host, self.port)
        self.conn.login(username, password)

    def logout(self) -> None:
        try:
            if self.conn:
                self.conn.logout()
        finally:
            self.conn = None

    def _select_gmail_best_mailbox(self):
        # Try common Gmail folder names
        candidates = [
            "INBOX",
            '"[Gmail]/All Mail"',
            "[Gmail]/All Mail",
            '"[Google Mail]/All Mail"',
            "[Google Mail]/All Mail",
        ]
        last_err = None
        for box in candidates:
            try:
                typ, _ = self.conn.select(box)
                if typ == "OK":
                    return box
            except Exception as e:
                last_err = e

        # If none worked, list for debugging
        typ, boxes = self.conn.list()
        sample = "\n".join((b.decode(errors="ignore") for b in (boxes or [])[:60]))
        raise RuntimeError(
            "Could not SELECT any Gmail mailbox.\n"
            f"Last error: {last_err}\n\n"
            "IMAP LIST sample:\n" + sample
        )

    def fetch_new_indiamart(self, last_uid: int, date_after: Optional[datetime.date] = None) -> List[Tuple[int, bytes]]:
        """
        Returns list of (uid_int, raw_rfc822_bytes) for emails newer than last_uid,
        restricted to messages on or after `date_after` (defaults to 3 days ago).
        """
        assert self.conn is not None

        # Select a real Gmail mailbox (All Mail preferred)
        typ, _ = self.conn.select('"[Gmail]/All Mail"')
        if typ != "OK":
            typ, _ = self.conn.select("INBOX")
            if typ != "OK":
                raise RuntimeError("Could not SELECT [Gmail]/All Mail or INBOX")

        # Compute date constraints based on provided date_after
        if date_after is None:
            date_after = (datetime.datetime.utcnow() - datetime.timedelta(days=3)).date()

        today = datetime.datetime.utcnow().date()
        days = max(1, (today - date_after).days)
        since_date = _imap_date_from_date(date_after)

        # Prefer Gmail extended search to filter Promotions and recency
        gm_query = f'category:promotions from:buyleads@indiamart.com subject:"Buyer Details" newer_than:{days}d'

        use_gmail_ext = False
        try:
            caps = getattr(self.conn, "capabilities", set())
            use_gmail_ext = any(c.upper() == b"X-GM-EXT-1" for c in caps)
        except Exception:
            use_gmail_ext = False

        if use_gmail_ext:
            typ, data = self.conn.uid("SEARCH", None, "X-GM-RAW", gm_query)
            if typ != "OK":
                # Fall back to normal SEARCH (no category filter, but keep date)
                criteria = f'(FROM "buyleads@indiamart.com" SUBJECT "Buyer Details" SINCE {since_date})'
                typ, data = self.conn.uid("SEARCH", None, criteria)
        else:
            # Server doesn't support Gmail extensions; search with date filter
            criteria = f'(FROM "buyleads@indiamart.com" SUBJECT "Buyer Details" SINCE {since_date})'
            typ, data = self.conn.uid("SEARCH", None, criteria)

        if typ != "OK":
            return []

        uids = []
        for x in (data[0] or b"").split():
            try:
                u = int(x)
                if u > last_uid:
                    uids.append(u)
            except Exception:
                continue

        uids.sort()
        results: List[Tuple[int, bytes]] = []
        for uid in uids:
            typ, msgdata = self.conn.uid("FETCH", str(uid), "(RFC822)")
            if typ != "OK" or not msgdata or not msgdata[0]:
                continue
            raw = msgdata[0][1]
            if isinstance(raw, (bytes, bytearray)):
                results.append((uid, bytes(raw)))
        return results

    @staticmethod
    def parse_envelope(raw_rfc822: bytes) -> tuple[str, str, str, str]:
        msg = email.message_from_bytes(raw_rfc822)
        from_ = _get_header(msg, "From")
        subject = _get_header(msg, "Subject")
        date = _get_header(msg, "Date")
        message_id = _get_header(msg, "Message-ID")
        return from_, subject, date, message_id

    @staticmethod
    def extract_html(raw_rfc822: bytes) -> str:
        msg = email.message_from_bytes(raw_rfc822)
        return _extract_html(msg)