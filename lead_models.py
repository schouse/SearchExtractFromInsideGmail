from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Dict, Any
import json

CSV_COLUMNS = [
    "received_dt",
    "from_email",
    "subject",
    "message_id",
    "imap_uid",
    "buyer_name",
    "buyer_email",
    "buyer_phone",
    "buyer_address",
    "item_inquired",
    "buyer_message",
    "extras_json",
]

@dataclass
class Lead:
    received_dt: str = ""
    from_email: str = ""
    subject: str = ""
    message_id: str = ""
    imap_uid: int = 0

    buyer_name: str = ""
    buyer_email: str = ""
    buyer_phone: str = ""
    buyer_address: str = ""
    item_inquired: str = ""
    buyer_message: str = ""
    extras: Dict[str, Any] | None = None

    def to_csv_row(self) -> dict:
        d = asdict(self)
        extras = d.pop("extras") or {}
        d["extras_json"] = json.dumps(extras, ensure_ascii=False)
        return d
