"""Turn fetched bytes into clean text. HTML via trafilatura, PDF via pypdf."""
import hashlib
import io
import re

import trafilatura
from pypdf import PdfReader

from .dates import find_date, parse_date

MAX_CHARS = 400_000


def from_bytes(data: bytes, content_type: str, url: str = ""):
    ct = (content_type or "").lower()
    is_pdf = "pdf" in ct or url.lower().endswith(".pdf") or data[:5] == b"%PDF-"
    title = published = None
    if is_pdf:
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((p.extract_text() or "") for p in reader.pages[:200])
        meta = reader.metadata or {}
        title = (meta.get("/Title") or None) if hasattr(meta, "get") else None
        published = find_date(text[:3000])
        kind = "pdf"
    else:
        html = data.decode("utf-8", errors="replace")
        text = trafilatura.extract(html, include_comments=False, include_tables=True, favor_recall=True) or ""
        md = trafilatura.extract_metadata(html)
        if md:
            title = md.title
            published = parse_date(md.date)
        kind = "html"
    text = re.sub(r"[ \t\u00a0]+", " ", text).strip()[:MAX_CHARS]
    return {
        "text": text,
        "title": title,
        "published": published,
        "kind": kind,
        "hash": hashlib.sha256(text.encode()).hexdigest() if text else None,
    }
