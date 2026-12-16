"""Deterministic forensic engine with bounded text and classic-PCAP adapters.

Disk images, memory dumps, PCAPNG, and specialist mobile artefacts remain identification-only.
"""
import codecs
import re
import ipaddress
import struct
import zipfile
import sqlite3
from datetime import datetime, timedelta, timezone

TOOL_VERSION = "tracedf-engine/0.3.0"
MAX_PCAP_PACKETS = 100_000
MAX_PCAP_PACKET_BYTES = 4 * 1024 * 1024
MAX_LOG_EVENTS = 100_000
MAX_ARCHIVE_ENTRIES = 2_000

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
    "ipv6_candidate": re.compile(r"(?<![A-Fa-f0-9:])(?:[A-Fa-f0-9]{0,4}:){2,7}[A-Fa-f0-9]{0,4}(?![A-Fa-f0-9:])"),
    "url": re.compile(r"https?://[^\s\"'<>]+"),
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "md5": re.compile(r"\b[a-fA-F0-9]{32}\b"),
    "sha1": re.compile(r"\b[a-fA-F0-9]{40}\b"),
    "sha256": re.compile(r"\b[a-fA-F0-9]{64}\b"),
}

PROFILES = {
    "identify": ["identify"],
    "indicators": ["identify", "indicators"],
    "full": ["identify", "indicators", "log_events"],
    "network": ["identify", "indicators", "network"],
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


def _dns_name(message, offset):
    """Decode one bounded DNS wire-format name; return (name, next_offset)."""
    labels, cursor, next_offset, jumped, visited = [], offset, None, False, set()
    for _ in range(128):
        if cursor >= len(message):
            raise ValueError("truncated DNS name")
        length = message[cursor]
        if length & 0xC0 == 0xC0:
            if cursor + 1 >= len(message):
                raise ValueError("truncated DNS compression pointer")
            pointer = ((length & 0x3F) << 8) | message[cursor + 1]
            if pointer >= len(message) or pointer in visited:
                raise ValueError("invalid DNS compression pointer")
            visited.add(pointer)
            if not jumped:
                next_offset = cursor + 2
            cursor, jumped = pointer, True
            continue
        if length & 0xC0:
            raise ValueError("unsupported DNS label encoding")
        cursor += 1
        if length == 0:
            return ".".join(labels), (next_offset if jumped else cursor)
        if length > 63 or cursor + length > len(message):
            raise ValueError("invalid DNS label length")
        label = message[cursor:cursor + length]
        try:
            labels.append(label.decode("ascii").lower())
        except UnicodeDecodeError:
            labels.append(label.decode("ascii", "replace").lower())
        cursor += length
        if not jumped:
            next_offset = cursor
    raise ValueError("DNS name exceeds decoding limit")


def parse_dns_questions(payload):
    """Extract bounded DNS question names; never decode answer payloads as evidence."""
    if len(payload) < 12:
        return []
    _ident, flags, qdcount, _ancount, _nscount, _arcount = struct.unpack("!HHHHHH", payload[:12])
    if flags & 0x8000 or qdcount == 0:
        return []
    if qdcount > 64:
        raise ValueError("DNS question count exceeds 64")
    offset, questions = 12, []
    for _ in range(qdcount):
        name, offset = _dns_name(payload, offset)
        if offset + 4 > len(payload):
            raise ValueError("truncated DNS question")
        qtype, qclass = struct.unpack("!HH", payload[offset:offset + 4])
        offset += 4
        if name and len(name) <= 253:
            questions.append({"name": name, "query_type": qtype, "query_class": qclass})
    return questions


def parse_classic_pcap(path, max_bytes):
    """Parse bounded classic-PCAP Ethernet/IPv4 headers into source-offset artefacts."""
    arts, limits, total_bytes, packet_no = [], [], 0, 0
    with open(path, "rb") as fh:
        header = fh.read(24)
        if len(header) != 24:
            return {"artifacts": [], "limitations": ["Truncated PCAP global header."], "supported": False}
        formats = {
            b"\xd4\xc3\xb2\xa1": ("<", 1_000_000),
            b"\xa1\xb2\xc3\xd4": (">", 1_000_000),
            b"\x4d\x3c\xb2\xa1": ("<", 1_000_000_000),
            b"\xa1\xb2\x3c\x4d": (">", 1_000_000_000),
        }
        if header[:4] not in formats:
            return {"artifacts": [], "limitations": ["Unsupported classic-PCAP byte order or magic."], "supported": False}
        endian, fractional_scale = formats[header[:4]]
        major, minor, _zone, _sigfigs, snaplen, linktype = struct.unpack(endian + "HHIIII", header[4:24])
        if major != 2 or minor not in (2, 3, 4):
            return {"artifacts": [], "limitations": [f"Unsupported PCAP version {major}.{minor}."], "supported": False}
        if linktype != 1:
            return {"artifacts": [], "limitations": [f"Unsupported PCAP link type {linktype}; Ethernet (1) is required."], "supported": False}
        while packet_no < MAX_PCAP_PACKETS:
            record = fh.read(16)
            if not record: break
            if len(record) != 16:
                limits.append("Truncated PCAP packet record header."); break
            sec, fraction, captured, original = struct.unpack(endian + "IIII", record)
            total_bytes += 16 + captured
            if captured > min(snaplen or MAX_PCAP_PACKET_BYTES, MAX_PCAP_PACKET_BYTES) or total_bytes > max_bytes:
                limits.append("PCAP byte or packet-size processing limit reached."); break
            packet = fh.read(captured)
            if len(packet) != captured:
                limits.append("Truncated PCAP packet payload."); break
            packet_no += 1
            if len(packet) < 14: continue
            ethertype = struct.unpack("!H", packet[12:14])[0]
            network_offset, vlan_tags = 14, []
            while ethertype in (0x8100, 0x88A8, 0x9100):
                if len(packet) < network_offset + 4:
                    limits.append("Truncated Ethernet VLAN tag.")
                    ethertype = 0
                    break
                tci, ethertype = struct.unpack("!HH", packet[network_offset:network_offset + 4])
                vlan_tags.append({"vlan_id": tci & 0x0FFF, "priority": (tci >> 13) & 0x7,
                                  "drop_eligible": bool(tci & 0x1000)})
                network_offset += 4
            ip = packet[network_offset:]
            if ethertype == 0x0800:
                if len(ip) < 20 or ip[0] >> 4 != 4: continue
                header_len = (ip[0] & 15) * 4
                if header_len < 20 or len(ip) < header_len: continue
                total_len = struct.unpack("!H", ip[2:4])[0]
                if total_len < header_len or len(ip) < total_len: continue
                fragment = struct.unpack("!H", ip[6:8])[0]
                if fragment & 0x3FFF:
                    limits.append("IPv4 fragments are identified by header presence but not reassembled or decoded.")
                    continue
                ip = ip[:total_len]
                src = str(ipaddress.IPv4Address(ip[12:16]))
                dst = str(ipaddress.IPv4Address(ip[16:20]))
                proto, transport_offset, network_protocol, indicator_type = ip[9], header_len, "IPv4", "ipv4"
            elif ethertype == 0x86DD:
                if len(ip) < 40 or ip[0] >> 4 != 6: continue
                payload_len = struct.unpack("!H", ip[4:6])[0]
                if payload_len == 0:
                    limits.append("IPv6 jumbograms are not supported.")
                    continue
                if len(ip) < 40 + payload_len: continue
                ip = ip[:40 + payload_len]
                src = str(ipaddress.IPv6Address(ip[8:24]))
                dst = str(ipaddress.IPv6Address(ip[24:40]))
                proto, transport_offset, network_protocol, indicator_type = ip[6], 40, "IPv6", "ipv6"
                if proto in (0, 43, 44, 50, 51, 60):
                    limits.append("IPv6 extension headers and fragmented/encrypted IPv6 packets are not decoded.")
                    continue
            else:
                continue
            ts = datetime.fromtimestamp(sec + fraction / fractional_scale, timezone.utc)
            base = {"packet_number": packet_no, "captured_length": captured, "original_length": original,
                    "link_type": "ethernet", "network_protocol": network_protocol,
                    "vlan_tags": vlan_tags,
                    "transport_protocol": {6: "TCP", 17: "UDP"}.get(proto, str(proto))}
            arts.append(("network_packet", f"{src} -> {dst}", packet_no, fmt_ts(ts), base))
            arts.append(("indicator", src, packet_no, fmt_ts(ts), {"indicator_type": indicator_type, "packet_number": packet_no, "direction": "source"}))
            arts.append(("indicator", dst, packet_no, fmt_ts(ts), {"indicator_type": indicator_type, "packet_number": packet_no, "direction": "destination"}))
            transport = ip[transport_offset:]
            if proto == 17 and len(transport) >= 8:
                sport, dport, udp_length, _checksum = struct.unpack("!HHHH", transport[:8])
                if udp_length < 8 or udp_length > len(transport):
                    limits.append("Malformed or truncated UDP datagram was not decoded.")
                    continue
                arts.append(("network_endpoint", f"{src}:{sport} -> {dst}:{dport}", packet_no, fmt_ts(ts),
                             {**base, "source_port": sport, "destination_port": dport}))
                if sport == 53 or dport == 53:
                    try:
                        for question in parse_dns_questions(transport[8:udp_length]):
                            arts.append(("dns_query", question["name"], packet_no, fmt_ts(ts),
                                         {**base, **question, "source_port": sport,
                                          "destination_port": dport, "dns_transaction_id":
                                          struct.unpack("!H", transport[8:10])[0]}))
                            arts.append(("indicator", question["name"], packet_no, fmt_ts(ts),
                                         {"indicator_type": "domain", "packet_number": packet_no,
                                          "source_port": sport, "destination_port": dport}))
                    except (ValueError, struct.error):
                        limits.append("A malformed or unsupported DNS question was skipped.")
            elif proto == 6 and len(transport) >= 20:
                sport, dport = struct.unpack("!HH", transport[:4])
                tcp_header_len = (transport[12] >> 4) * 4
                if tcp_header_len < 20 or tcp_header_len > len(transport):
                    limits.append("Malformed or truncated TCP header was not decoded.")
                    continue
                arts.append(("network_endpoint", f"{src}:{sport} -> {dst}:{dport}", packet_no, fmt_ts(ts),
                             {**base, "source_port": sport, "destination_port": dport,
                              "tcp_flags": transport[13], "sequence": struct.unpack("!I", transport[4:8])[0],
                              "acknowledgement": struct.unpack("!I", transport[8:12])[0]}))
        if packet_no >= MAX_PCAP_PACKETS: limits.append(f"PCAP packet count capped at {MAX_PCAP_PACKETS}.")
    limits.append("Classic PCAP Ethernet (including VLAN-tagged) IPv4/IPv6 base headers, TCP/UDP metadata and bounded DNS questions are extracted. IPv4/IPv6 fragments, IPv6 extension headers, TCP stream reassembly, payload decoding and PCAPNG are not parsed.")
    return {"artifacts": arts, "limitations": limits, "supported": True}


def parse_sqlite_metadata(path):
    """Read bounded SQLite schema metadata only using an immutable read-only connection."""
    artifacts, limitations = [], []
    uri = "file:" + path.replace("?", "%3f").replace("#", "%23") + "?mode=ro&immutable=1"
    connection = None
    try:
        connection = sqlite3.connect(uri, uri=True, timeout=1.0)
        connection.execute("PRAGMA query_only=ON")
        rows = connection.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name LIMIT 500"
        ).fetchall()
        for name, sql in rows:
            artifacts.append(("sqlite_table", name[:500], None, None,
                              {"schema": (sql or "")[:4000]}))
        indexes = connection.execute(
            "SELECT name, tbl_name FROM sqlite_master WHERE type='index' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name LIMIT 500"
        ).fetchall()
        for name, table in indexes:
            artifacts.append(("sqlite_index", name[:500], None, None, {"table": table[:500]}))
        artifacts.insert(0, ("sqlite_summary", f"{len(rows)} user table(s)", None, None,
                             {"table_count": len(rows), "index_count": len(indexes),
                              "metadata_only": True}))
    except sqlite3.Error as exc:
        return {"artifacts": [], "limitations": [
            f"SQLite metadata inspection failed safely: {type(exc).__name__}."
        ], "supported": False}
    finally:
        if connection is not None:
            connection.close()
    limitations.append("SQLite processing inspects schema metadata only; table rows, virtual tables and extensions are not queried or executed.")
    return {"artifacts": artifacts, "limitations": limitations, "supported": True}


def parse_zip_metadata(path, max_bytes):
    """Read bounded ZIP central-directory metadata only; never extract archive members."""
    artifacts, limitations = [], []
    try:
        with zipfile.ZipFile(path, "r") as archive:
            infos = archive.infolist()
            if len(infos) > MAX_ARCHIVE_ENTRIES:
                limitations.append(f"Archive entry count capped at {MAX_ARCHIVE_ENTRIES}.")
            total_uncompressed = 0
            for info in infos[:MAX_ARCHIVE_ENTRIES]:
                total_uncompressed += info.file_size
                if info.file_size > max_bytes or total_uncompressed > max_bytes * 10:
                    limitations.append("Archive declared uncompressed-size limit reached; remaining entries skipped.")
                    break
                if info.flag_bits & 0x1:
                    limitations.append("Encrypted archive entries are listed but not inspected.")
                metadata = {
                    "compressed_size": info.compress_size,
                    "uncompressed_size": info.file_size,
                    "compression_method": info.compress_type,
                    "crc32": f"{info.CRC:08x}",
                    "is_directory": info.is_dir(),
                    "encrypted": bool(info.flag_bits & 0x1),
                    "modified_time": list(info.date_time),
                }
                artifacts.append(("archive_entry", info.filename[:1000], None, None, metadata))
            artifacts.insert(0, ("archive_summary", f"{len(infos)} archive entr(y/ies)", None, None,
                                 {"entry_count": len(infos), "listed_count": min(len(infos), MAX_ARCHIVE_ENTRIES),
                                  "total_declared_uncompressed_bytes": total_uncompressed}))
    except (zipfile.BadZipFile, OSError, RuntimeError, ValueError) as exc:
        return {"artifacts": [], "limitations": [f"ZIP central-directory parsing failed safely: {type(exc).__name__}."],
                "supported": False}
    limitations.append("ZIP processing reads central-directory metadata only; members are never extracted or executed.")
    return {"artifacts": artifacts, "limitations": limitations, "supported": True}


def process_file(path, ident, modules, tz, year, max_bytes):
    """Returns {"artifacts": [(type, value, line_no, ts, data)], "limitations": [...], "supported": bool}."""
    arts, limits = [], []
    if ident.get("mime") == "application/x-sqlite3" and "identify" in modules:
        result = parse_sqlite_metadata(path)
        result["artifacts"].insert(0, ("file_identification", ident["label"], None, None,
                                      {"mime": ident["mime"], "basis": ident["basis"]}))
        return result
    if ident.get("mime") == "application/zip" and "identify" in modules:
        result = parse_zip_metadata(path, max_bytes)
        result["artifacts"].insert(0, ("file_identification", ident["label"], None, None,
                                      {"mime": ident["mime"], "basis": ident["basis"]}))
        return result
    if ident.get("mime") == "application/vnd.tcpdump.pcap" and ("indicators" in modules or "network" in modules):
        result = parse_classic_pcap(path, max_bytes)
        if "identify" in modules:
            result["artifacts"].insert(0, ("file_identification", ident["label"], None, None, {"mime": ident["mime"], "basis": ident["basis"]}))
        return result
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
                            if kind == "ipv6_candidate":
                                try:
                                    val = str(ipaddress.IPv6Address(val))
                                except ValueError:
                                    continue
                                kind = "ipv6"
                            if kind in ("email", "md5", "sha1", "sha256"):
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
