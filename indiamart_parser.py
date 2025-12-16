# indiamart_parser.py
from __future__ import annotations
import re
from bs4 import BeautifulSoup

RE_PHONE = re.compile(r"\+?\d[\d\-\s]{7,}\d")
RE_EMAIL = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)

def parse_indiamart_html(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")

    # ---- 1) Buyer contact block (name, address, phone, email) ----
    buyer_name = ""
    buyer_address = ""
    buyer_phone = ""
    buyer_email = ""

    # phone: prefer "Click to call" links, else regex
    call_link = soup.find("a", string=re.compile(r"^\+?91", re.I)) \
                or soup.find("a", href=re.compile(r"call\+?91|\btel:", re.I))
    if call_link:
        buyer_phone = call_link.get_text(strip=True)

    # email: prefer mailto excluding buyleads@indiamart.com
    for a in soup.find_all("a", href=re.compile(r"^mailto:", re.I)):
        mail = a.get_text(strip=True)
        if mail and mail.lower() != "buyleads@indiamart.com":
            buyer_email = mail
            break
#
    # name + address often appear just before "Click to call"
    click_to_call = soup.find(string=re.compile(r"Click to call", re.I))
    if click_to_call:
        container = click_to_call.find_parent()
        # Grab text lines near it
        text_lines = [x.strip() for x in container.get_text("\n").splitlines() if x.strip()]
        # Usually: [Name, Address line, "Click to call: ...", "E-mail: ..."]
        if len(text_lines) >= 2:
            buyer_name = text_lines[0]
            buyer_address = text_lines[1]

    # fallback: regex scan full text if missing
    full_text = " ".join(soup.get_text("\n").split())
    if not buyer_phone:
        m = RE_PHONE.search(full_text)
        buyer_phone = m.group(0) if m else ""
    if not buyer_email:
        m = RE_EMAIL.search(full_text)
        buyer_email = (m.group(0) if m else "")

    # ---- 2) Item + message + variable details table ----
    item_inquired = ""
    buyer_message = ""
    details = {}

    buylead_hdr = soup.find(string=re.compile(r"Buylead Details", re.I))
    if buylead_hdr:
        # title is typically next <strong> in the buylead section
        sec = buylead_hdr.find_parent()
        strong = sec.find_next("strong")
        if strong:
            item_inquired = strong.get_text(" ", strip=True)

        # message is often plain text after the title and before the table
        # (safe heuristic: collect stripped strings between title and first table)
        title_div = strong.find_parent() if strong else sec
        # Walk forward until a <table> starts
        texts = []
        node = title_div
        for _ in range(60):
            if not node:
                break
            node = node.find_next()
            if not node:
                break
            if getattr(node, "name", "") == "table":
                break
            if getattr(node, "name", "") in ("script", "style"):
                continue
            t = node.get_text(" ", strip=True) if hasattr(node, "get_text") else ""
            if t and t != item_inquired and "Buylead Details" not in t:
                texts.append(t)
        buyer_message = " ".join(texts[:2]).strip()  # usually short

        # variable key/value rows inside the table
        table = sec.find_next("table")
        if table:
            for tr in table.find_all("tr"):
                tds = tr.find_all("td")
                if len(tds) >= 3:
                    key = tds[0].get_text(" ", strip=True).strip(":")
                    val = tds[2].get_text(" ", strip=True)
                    if key:
                        details[key] = val

    return {
        "buyer_name": buyer_name,
        "buyer_address": buyer_address,
        "buyer_phone": buyer_phone,
        "buyer_email": buyer_email,
        "item_inquired": item_inquired,
        "buyer_message": buyer_message,
        "extras": details,   # store as JSON in CSV
    }
