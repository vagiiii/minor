"""Deterministic forensic engine: file identification, indicator extraction, log timestamps.

Pure functions, no Flask or DB access, so results are reproducible and unit-testable.
Disk images, memory dumps and PCAPs are only IDENTIFIED; real parsing needs Sleuth Kit /
Volatility 3 adapters, which are NOT implemented here.
"""
import codecs
import re
from datetime import datetime, timedelta, timezone

TOOL_VERSION = "tracedf-engine/0.1.0"
MAX_LOG_EVENTS = 100_000

MAGIC = [
    (b"\x89PNG\r\n\x1a\n", "image/png", "PNG image"),
    (b"\xff\xd8\xff", "image/jpeg", "JPEG image"),
    (b"%PDF-", "application/pdf", "PDF document"),
    (b"PK\x03\x04", "application/zip", "ZIP container (ZIP/DOCX/XLSX/APK)"),
    (b"MZ", "application/x-dosexec", "Windows executable (PE)"),
    (b"\x7fELF", "application/x-elf", "ELF executable"),
    (b"\xd4\xc3\xb2\xa1", "application/vnd.tcpdump.pcap", "PCAP capture"),
    (b"\xa1\xb2\xc3\xd4", "application/vnd.tcpdump.pcap", "PCAP capture"),
    (b"\x0a\x0d\x0d\x0a", "application/x-pcapng", "PCAPNG capture"),
    (b"EVF\x09\r\n\xff\x00", "application/x-ewf", "EnCase EWF disk image (.E01)"),
    (b"SQLite format 3\x00", "application/x-sqlite3", "SQLite database"),
    (b"\x1f\x8b", "application/gzip", "gzip archive"),
]
ADAPTER_REQUIRED = {"application/x-ewf", "application/vnd.tcpdump.pcap", "application/x-pcapng"}

INDICATOR_PATTERNS = {
    "ipv4": re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"),
    "url": re.compile(r"https?://[^\s\"'<>]+"),
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "sha256": re.compile(r"\b[a-fA-F0-9]{64}\b"),
}

PROFILES = {
    "identify": ["identify"],
    "indicators": ["identify", "indicators"],
    "full": ["identify", "indicators", "log_events"],
}

ISO_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?\s*(Z|[+-]\d{2}:?\d{2})?")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
SYSLOG_RE = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})\s+(\d{2}):(\d{2}):(\d{2})\b")


def looks_text(head):
    if not head or b"\x00" in head:
        return False
    try:
        codecs.getincrementaldecoder("utf-8")().decode(head, final=False)
    except UnicodeDecodeError:
        return False
    return True


def identify(head):
    text = looks_text(head)
    for sig, mime, label in MAGIC:
        if len(sig) < 4 and text:  # short signatures (e.g. "MZ") collide with plain text
            continue
        if head.startswith(sig):
            return {"mime": mime, "label": label, "is_text": False, "basis": "magic"}
    if text:
        return {"mime": "text/plain", "label": "UTF-8 text", "is_text": True, "basis": "content"}
    return {"mime": "application/octet-stream", "label": "Unknown binary", "is_text": False, "basis": "content"}


def parse_tz(spec):
    spec = (spec or "UTC").strip()
    if spec.upper() in ("UTC", "Z"):
        return timezone.utc
    m = re.fullmatch(r"([+-])(\d{2}):?(\d{2})", spec)
    if not m or int(m[2]) > 23 or int(m[3]) > 59:
        raise ValueError(f"unsupported timezone '{spec}' (use UTC or +HH:MM)")
    delta = timedelta(hours=int(m[2]), minutes=int(m[3]))
    return timezone(delta if m[1] == "+" else -delta)


def parse_timestamp(line, assumed_tz, assumed_year):
    """Return (utc_datetime, info) or None. Assumptions are reported, never hidden."""
    m = ISO_RE.search(line)
    if m:
        y, mo, d, h, mi, s = (int(x) for x in m.groups()[:6])
        micro = int((m[7] or "").ljust(6, "0"))
        try:
            dt = datetime(y, mo, d, h, mi, s, micro)
            zone = m[8]
            tz = assumed_tz if zone is None else parse_tz("UTC" if zone == "Z" else zone)
            return dt.replace(tzinfo=tz).astimezone(timezone.utc), \
                {"format": "iso8601", "timezone_assumed": zone is None}
        except ValueError:
            return None
    m = SYSLOG_RE.search(line)
    if m:
        try:
            dt = datetime(assumed_year, MONTHS.index(m[1]) + 1, int(m[2]), int(m[3]), int(m[4]), int(m[5]),
                          tzinfo=assumed_tz)
            return dt.astimezone(timezone.utc), \
                {"format": "syslog", "timezone_assumed": True, "year_assumed": True}
        except ValueError:
            return None
    return None


def fmt_ts(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def process_file(path, ident, modules, tz, year, max_bytes):
    """Returns {"artifacts": [(type, value, line_no, ts, data)], "limitations": [...], "supported": bool}."""
    arts, limits = [], []
    if "identify" in modules:
        arts.append(("file_identification", ident["label"], None, None,
                     {"mime": ident["mime"], "basis": ident["basis"]}))
    wants_text = {"indicators", "log_events"} & set(modules)
    if wants_text and not ident["is_text"]:
        limits.append(f"Content is not UTF-8 text ({ident['label']}); text modules were skipped. "
                      "UTF-16 logs are not supported yet.")
        if ident["mime"] in ADAPTER_REQUIRED:
            limits.append("Parsing this format needs a Sleuth Kit / Volatility 3 / PCAP adapter, "
                          "which is not implemented.")
        return {"artifacts": arts, "limitations": limits, "supported": False}

    if wants_text:
        found, unparsed, events, read, truncated = {}, 0, 0, 0, False
        with open(path, "rb") as fh:
            for line_no, raw in enumerate(fh, start=1):
                read += len(raw)
                if read > max_bytes:
                    truncated = True
                    break
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if "indicators" in modules:
                    for kind, rx in INDICATOR_PATTERNS.items():
                        for hit in rx.findall(line):
                            val = hit.rstrip(".,;)") if kind == "url" else hit
                            if kind in ("email", "sha256"):
                                val = val.lower()
                            rec = found.setdefault((kind, val), [0, line_no])
                            rec[0] += 1
                if "log_events" in modules and line.strip():
                    parsed = parse_timestamp(line, tz, year)
                    if parsed is None:
                        unparsed += 1
                    elif events < MAX_LOG_EVENTS:
                        arts.append(("log_event", line[:500], line_no, fmt_ts(parsed[0]), parsed[1]))
                        events += 1
        for (kind, val), (count, first) in sorted(found.items()):
            arts.append(("indicator", val, first, None, {"indicator_type": kind, "count": count}))
        if unparsed:
            limits.append(f"{unparsed} non-empty lines had no parseable timestamp.")
        if events >= MAX_LOG_EVENTS:
            limits.append(f"Log events capped at {MAX_LOG_EVENTS}.")
        if truncated:
            limits.append(f"Only the first {max_bytes} bytes were read.")
        limits.append("IPv4 matches are pattern matches only (version strings can look like IPs).")
    return {"artifacts": arts, "limitations": limits, "supported": True}
