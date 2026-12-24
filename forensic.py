"""Deterministic forensic engine with bounded structured, disk-metadata and network adapters.

Filesystem traversal/recovery, memory analysis, EWF, packet reassembly and payload decoding
remain unsupported and are reported as limitations.
"""
import codecs
import os
import shutil
import subprocess
import csv
import io
import json
import xml.etree.ElementTree as ET
import re
import ipaddress
import struct
import zipfile
import sqlite3
import zlib
import uuid
import tempfile
from pathlib import Path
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
    "memory": ["identify", "memory"],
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


def identify(head, filename=None):
    text = looks_text(head)
    extension = Path(filename or "").suffix.lower()
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        mime = "video/quicktime" if brand == b"qt  " or extension == ".mov" else "video/mp4"
        return {"mime": mime, "label": "QuickTime/MP4 video", "is_text": False, "basis": "ISO-BMFF ftyp box"}
    if head.startswith(b"fLaC"):
        return {"mime": "audio/flac", "label": "FLAC audio", "is_text": False, "basis": "magic"}
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return {"mime": "audio/wav", "label": "WAVE audio", "is_text": False, "basis": "RIFF/WAVE signature"}
    if head.startswith(b"ID3") or (len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return {"mime": "audio/mpeg", "label": "MPEG audio", "is_text": False, "basis": "ID3/MPEG frame sync"}
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return {"mime": "image/tiff", "label": "TIFF image", "is_text": False, "basis": "TIFF byte-order signature"}
    if len(head) >= 512 and head[510:512] == b"\x55\xaa":
        return {"mime": "application/x-disk-image", "label": "MBR/GPT disk image candidate",
                "is_text": False, "basis": "MBR signature at offset 510; partition layout requires validation"}
    for sig, mime, label in MAGIC:
        if len(sig) < 4 and text:  # short signatures (e.g. "MZ") collide with plain text
            continue
        if head.startswith(sig):
            return {"mime": mime, "label": label, "is_text": False, "basis": "magic"}
    if text:
        sample = head.decode("utf-8", "replace").lstrip("\ufeff\r\n\t ")
        if sample.startswith(("{", "[")):
            return {"mime": "application/json", "label": "JSON document", "is_text": True, "basis": "content"}
        if sample.startswith("<?xml") or (sample.startswith("<") and re.match(r"<[A-Za-z_][^>]*>", sample)):
            return {"mime": "application/xml", "label": "XML document", "is_text": True, "basis": "content"}
        first_lines = [line for line in sample.splitlines()[:5] if line.strip()]
        if len(first_lines) >= 2:
            try:
                dialect = csv.Sniffer().sniff("\n".join(first_lines), delimiters=",;\t|")
                if len(next(csv.reader([first_lines[0]], dialect))) > 1:
                    return {"mime": "text/csv", "label": "CSV document", "is_text": True, "basis": "content"}
            except csv.Error:
                pass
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
            if captured > original:
                limits.append("Malformed PCAP record has captured length greater than original length; parsing stopped.")
                break
            if fraction >= fractional_scale:
                limits.append("Malformed PCAP record has an invalid timestamp fraction; parsing stopped.")
                break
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
            try:
                ts = datetime.fromtimestamp(sec + fraction / fractional_scale, timezone.utc)
            except (OverflowError, OSError, ValueError):
                limits.append("PCAP timestamp is outside the supported datetime range; packet skipped.")
                continue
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
    limits.append("Classic PCAP Ethernet (including VLAN-tagged) IPv4/IPv6 base headers, TCP/UDP metadata and bounded DNS questions are extracted. IPv4/IPv6 fragments, IPv6 extension headers, TCP stream reassembly and payload decoding are not parsed.")
    return {"artifacts": arts, "limitations": limits, "supported": True}


def _pcapng_options(raw, endian):
    """Decode bounded PCAPNG option tuples; stop at end-of-options."""
    options, offset = {}, 0
    while offset + 4 <= len(raw):
        code, length = struct.unpack(endian + "HH", raw[offset:offset + 4])
        offset += 4
        if code == 0:
            break
        padded = (length + 3) & ~3
        if offset + padded > len(raw):
            raise ValueError("truncated PCAPNG option")
        options.setdefault(code, []).append(raw[offset:offset + length])
        offset += padded
    return options


def parse_pcapng(path, max_bytes):
    """Convert bounded PCAPNG Enhanced Packet Blocks to classic-PCAP records for shared decoding."""
    limitations, interfaces = [], []
    total_read = packet_count = 0
    untimed_packet_numbers = set()
    fd, converted_path = tempfile.mkstemp(prefix="tracedf-pcapng-", suffix=".pcap")
    os.close(fd)
    try:
        with open(converted_path, "wb") as converted:
            with open(path, "rb") as source:
                first = source.read(12)
                total_read += len(first)
                if len(first) != 12 or first[:4] != b"\x0a\x0d\x0d\x0a":
                    return {"artifacts": [], "limitations": ["Invalid PCAPNG section header."], "supported": False}
                bom = first[8:12]
                endian = "<" if bom == b"\x4d\x3c\x2b\x1a" else ">" if bom == b"\x1a\x2b\x3c\x4d" else None
                if endian is None:
                    return {"artifacts": [], "limitations": ["Invalid PCAPNG byte-order magic."], "supported": False}
                converted.write(struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, MAX_PCAP_PACKET_BYTES, 1))
                block_type = struct.unpack(endian + "I", first[:4])[0]
                block_length = struct.unpack(endian + "I", first[4:8])[0]
                if block_type != 0x0A0D0D0A or block_length < 28 or block_length > max_bytes - 12:
                    return {"artifacts": [], "limitations": ["Invalid or oversized PCAPNG section header block."], "supported": False}
                remainder = source.read(block_length - 12)
                total_read += len(remainder)
                if len(remainder) != block_length - 12 or struct.unpack(endian + "I", remainder[-4:])[0] != block_length:
                    return {"artifacts": [], "limitations": ["Truncated or inconsistent PCAPNG section header block."], "supported": False}
                major, minor = struct.unpack(endian + "HH", remainder[:4])
                if major != 1:
                    return {"artifacts": [], "limitations": [f"Unsupported PCAPNG major version {major}."], "supported": False}
                pending = b""
                while total_read < max_bytes and packet_count < MAX_PCAP_PACKETS:
                    prefix = source.read(8)
                    if not prefix:
                        break
                    total_read += len(prefix)
                    if len(prefix) != 8:
                        limitations.append("Truncated PCAPNG block header.")
                        break
                    raw_type, raw_length = struct.unpack(endian + "II", prefix)
                    if raw_type == 0x0A0D0D0A:
                        bom = source.read(4)
                        total_read += len(bom)
                        section_endian = "<" if bom == b"\x4d\x3c\x2b\x1a" else ">" if bom == b"\x1a\x2b\x3c\x4d" else None
                        if section_endian is None:
                            limitations.append("Invalid PCAPNG section byte-order magic.")
                            break
                        raw_length = struct.unpack(section_endian + "I", prefix[4:8])[0]
                        if raw_length < 28 or raw_length > min(max_bytes - total_read + 8, 16 * 1024 * 1024):
                            limitations.append("Invalid or oversized PCAPNG section block.")
                            break
                        body = bom + source.read(raw_length - 12)
                        total_read += len(body) - 4
                        if len(body) != raw_length - 8 or struct.unpack(section_endian + "I", body[-4:])[0] != raw_length:
                            limitations.append("Truncated PCAPNG section block.")
                            break
                        endian = section_endian
                        major, minor = struct.unpack(endian + "HH", body[4:8])
                        if major != 1:
                            limitations.append(f"Unsupported PCAPNG major version {major}.")
                            break
                        interfaces = []
                        continue
                    if raw_length < 12 or raw_length > min(max_bytes - total_read + 8, 16 * 1024 * 1024) or raw_length % 4:
                        limitations.append("Invalid or oversized PCAPNG block length.")
                        break
                    body = source.read(raw_length - 8)
                    total_read += len(body)
                    if len(body) != raw_length - 8 or struct.unpack(endian + "I", body[-4:])[0] != raw_length:
                        limitations.append("Truncated or inconsistent PCAPNG block.")
                        break
                    payload = body[:-4]
                    if raw_type == 1:  # Interface Description Block
                        if len(payload) < 8:
                            limitations.append("Truncated PCAPNG interface description.")
                            continue
                        linktype, _reserved, snaplen = struct.unpack(endian + "HHI", payload[:8])
                        try:
                            options = _pcapng_options(payload[8:], endian)
                        except ValueError as exc:
                            limitations.append(f"Malformed PCAPNG interface options; interface skipped: {exc}.")
                            continue
                        resolution = options.get(9, [b"\x06"])[0]
                        if len(resolution) != 1:
                            limitations.append("Invalid PCAPNG timestamp resolution; defaulted to microseconds.")
                            resolution = b"\x06"
                        value = resolution[0]
                        base = 2 if value & 0x80 else 10
                        exponent = value & 0x7F
                        # PCAPNG stores a 7-bit exponent; Python integers keep the scale bounded.
                        offset_raw = options.get(14, [b"\x00" * 8])[0]
                        if len(offset_raw) != 8:
                            limitations.append("Invalid PCAPNG timestamp offset; interface skipped.")
                            continue
                        timestamp_offset = struct.unpack(endian + "q", offset_raw)[0]
                        interfaces.append({"linktype": linktype, "snaplen": snaplen,
                                           "ticks_per_second": base ** exponent,
                                           "timestamp_offset": timestamp_offset})
                    elif raw_type == 3:  # Simple Packet Block (interface 0; timestamp unavailable)
                        if not interfaces:
                            limitations.append("PCAPNG Simple Packet Block appears before an interface description; skipped.")
                            continue
                        interface = interfaces[0]
                        if interface["linktype"] != 1:
                            limitations.append(f"PCAPNG Simple Packet Block link type {interface['linktype']} skipped; Ethernet is required.")
                            continue
                        if len(payload) < 4:
                            limitations.append("Truncated PCAPNG Simple Packet Block.")
                            continue
                        original = struct.unpack(endian + "I", payload[:4])[0]
                        captured = min(original, interface["snaplen"]) if interface["snaplen"] else original
                        if interface["snaplen"] and original > interface["snaplen"]:
                            limitations.append("PCAPNG Simple Packet Block packet is truncated to the interface snap length.")
                        if captured > MAX_PCAP_PACKET_BYTES or len(payload) < 4 + ((captured + 3) & ~3):
                            limitations.append("Oversized or truncated PCAPNG Simple Packet Block skipped.")
                            continue
                        packet = payload[4:4 + captured]
                        # SPBs have no timestamp; zero is a conversion placeholder, not acquisition time.
                        limitations.append("PCAPNG Simple Packet Block has no timestamp; timestamp metadata is unavailable.")
                        untimed_packet_numbers.add(packet_count + 1)
                        converted.write(struct.pack("<IIII", 0, 0, captured, original))
                        converted.write(packet)
                        packet_count += 1
                    elif raw_type == 6:  # Enhanced Packet Block
                        if len(payload) < 20:
                            limitations.append("Truncated PCAPNG enhanced packet block.")
                            continue
                        interface_id, high, low, captured, original = struct.unpack(endian + "IIIII", payload[:20])
                        if interface_id >= len(interfaces):
                            limitations.append("PCAPNG packet references an unknown interface.")
                            continue
                        interface = interfaces[interface_id]
                        if interface["linktype"] != 1:
                            limitations.append(f"PCAPNG interface link type {interface['linktype']} skipped; Ethernet is required.")
                            continue
                        if (captured > original or captured > MAX_PCAP_PACKET_BYTES
                                or (interface["snaplen"] and captured > interface["snaplen"])
                                or len(payload) < 20 + ((captured + 3) & ~3)):
                            limitations.append("Oversized or truncated PCAPNG packet skipped.")
                            continue
                        ticks = (high << 32) | low
                        ticks_per_second = interface["ticks_per_second"]
                        # Integer arithmetic avoids float overflow/precision loss for legal high-resolution clocks.
                        seconds = ticks // ticks_per_second + interface["timestamp_offset"]
                        micros = ((ticks % ticks_per_second) * 1_000_000) // ticks_per_second
                        if seconds < 0 or seconds > 0xFFFFFFFF or micros < 0 or micros > 999999:
                            limitations.append("PCAPNG timestamp is outside classic-PCAP representable bounds; packet skipped.")
                            continue
                        packet = payload[20:20 + captured]
                        converted.write(struct.pack("<IIII", seconds, micros, captured, original))
                        converted.write(packet)
                        packet_count += 1
            if total_read >= max_bytes:
                limitations.append(f"PCAPNG input read budget reached ({max_bytes} bytes).")
            if packet_count >= MAX_PCAP_PACKETS:
                limitations.append(f"PCAPNG packet count capped at {MAX_PCAP_PACKETS}.")
            if not packet_count:
                return {"artifacts": [], "limitations": limitations + ["No supported Ethernet Simple or Enhanced Packet Blocks were found."], "supported": False}
            converted.flush()
            parsed = parse_classic_pcap(converted_path, max_bytes)
            if untimed_packet_numbers:
                parsed["artifacts"] = [
                    (*item[:3], None, *item[4:]) if len(item) >= 4 and item[2] in untimed_packet_numbers else item
                    for item in parsed["artifacts"]
                ]
            parsed["limitations"] = limitations + parsed["limitations"]
            parsed["limitations"].append("PCAPNG section/interface metadata and Ethernet Simple/Enhanced Packet Blocks are decoded through the bounded classic-PCAP adapter. Simple Packet Block timestamps are unavailable and never treated as Unix epoch; obsolete Packet Blocks, non-Ethernet links, reassembly and payload decoding are unsupported.")
            return parsed
    

    finally:
        try:
            os.unlink(converted_path)
        except FileNotFoundError:
            pass

def parse_disk_partition_metadata(path, max_bytes=4 * 1024 * 1024, max_entries=4096, max_table_bytes=4 * 1024 * 1024):
    """Inspect MBR/GPT partition metadata read-only; never mount or extract filesystem data."""
    artifacts, limitations = [], []
    try:
        size = Path(path).stat().st_size
        with open(path, "rb") as image:
            mbr = image.read(512)
            if len(mbr) < 512 or mbr[510:512] != b"\x55\xaa":
                return {"artifacts": [], "limitations": ["No valid MBR signature; disk layout not identified."],
                        "supported": False}
            entries = []
            for index in range(4):
                raw = mbr[446 + index * 16:462 + index * 16]
                boot, start_chs, part_type, end_chs, start_lba, sectors = struct.unpack("<B3sB3sII", raw)
                if part_type and sectors:
                    if start_lba * 512 + sectors * 512 > size:
                        limitations.append(f"MBR partition {index + 1} exceeds image bounds and was skipped.")
                        continue
                    entries.append({"index": index + 1, "type": part_type, "start_lba": start_lba,
                                    "sector_count": sectors, "byte_offset_512": start_lba * 512,
                                    "byte_length_512": sectors * 512,
                                    "bootable": boot == 0x80, "boot_flag_raw": boot})
            if any(item["boot_flag_raw"] not in (0, 0x80) for item in entries):
                limitations.append("One or more MBR boot indicators are non-standard.")
            if not entries:
                limitations.append("No valid in-bounds MBR partition entries were found.")
                return {"artifacts": [], "limitations": limitations, "supported": False}
            gpt = any(item["type"] == 0xEE for item in entries)
            if gpt:
                image.seek(512)
                header = image.read(512)
                if len(header) < 92 or header[:8] != b"EFI PART":
                    limitations.append("Protective MBR found, but GPT header is absent or truncated.")
                else:
                    revision, header_size, header_crc, _reserved = struct.unpack("<IIII", header[8:24])
                    if header_size < 92 or header_size > 512:
                        raise ValueError("invalid GPT header size")
                    checked = bytearray(header[:header_size])
                    checked[16:20] = b"\x00" * 4
                    crc_valid = (zlib.crc32(checked) & 0xFFFFFFFF) == header_crc
                    current_lba, backup_lba, first_usable, last_usable = struct.unpack("<QQQQ", header[24:56])
                    if current_lba != 1 or backup_lba >= size // 512 or first_usable > last_usable or last_usable >= size // 512:
                        raise ValueError("GPT header LBA bounds are inconsistent with image size")
                    disk_guid = str(uuid.UUID(bytes_le=header[56:72]))
                    entries_lba, entry_count, entry_size, entries_crc = struct.unpack("<QIII", header[72:92])
                    if not crc_valid:
                        limitations.append("GPT header CRC verification failed; partition entries were not trusted.")
                        return {"artifacts": [], "limitations": limitations, "supported": False}
                    if entry_count > max_entries or entry_size < 128 or entry_size > 1024 or entry_size % 8:
                        raise ValueError("GPT partition entry table exceeds supported bounds")
                    table_bytes = entry_count * entry_size
                    if table_bytes > min(max_table_bytes, max_bytes) or entries_lba * 512 + table_bytes > size:
                        raise ValueError("GPT partition entry table is outside image bounds")
                    image.seek(entries_lba * 512)
                    table = image.read(table_bytes)
                    actual_entries_crc = zlib.crc32(table) & 0xFFFFFFFF
                    if len(table) != table_bytes or actual_entries_crc != entries_crc:
                        limitations.append(
                            "GPT partition entry table CRC verification failed; entries were not trusted "
                            f"(expected {entries_crc:08x}, observed {actual_entries_crc:08x}, "
                            f"bytes read {len(table)} of {table_bytes})."
                        )
                        return {"artifacts": [], "limitations": limitations, "supported": False}
                    artifacts.append(("disk_summary", "GUID Partition Table", None, None,
                                      {"disk_guid": disk_guid, "revision": revision, "header_crc_valid": True,
                                       "entry_table_crc_valid": True, "entry_count": entry_count,
                                       "first_usable_lba": first_usable, "last_usable_lba": last_usable,
                                       "current_lba": current_lba, "backup_lba": backup_lba,
                                       "image_size_bytes": size}))
                    for index in range(entry_count):
                        raw = table[index * entry_size:(index + 1) * entry_size]
                        type_guid = uuid.UUID(bytes_le=raw[:16])
                        if type_guid.int == 0:
                            continue
                        unique_guid = str(uuid.UUID(bytes_le=raw[16:32]))
                        first_lba, last_lba, attributes = struct.unpack("<QQQ", raw[32:56])
                        if first_lba > last_lba or first_lba < first_usable or last_lba > last_usable:
                            limitations.append(f"GPT partition {index + 1} has invalid LBA bounds and was skipped.")
                            continue
                        name_raw = raw[56:min(entry_size, 128)]
                        name = name_raw.decode("utf-16le", "replace").split("\x00", 1)[0][:100]
                        artifacts.append(("disk_partition", name or f"Partition {index + 1}", None, None,
                                          {"partition_index": index + 1, "type_guid": str(type_guid),
                                           "partition_guid": unique_guid, "first_lba": first_lba,
                                           "last_lba": last_lba, "sector_count": last_lba - first_lba + 1,
                                           "byte_offset_512": first_lba * 512,
                                           "byte_length_512": (last_lba - first_lba + 1) * 512,
                                           "attributes": attributes, "filesystem_not_parsed": True}))
            else:
                # Traverse DOS extended partitions using a bounded, read-only EBR chain.
                # Logical partition starts are relative to their EBR; link starts are
                # relative to the original extended-partition base.
                logical_entries = []
                for container in [item for item in entries if item["type"] in (0x05, 0x0F, 0x85)]:
                    base_lba = container["start_lba"]
                    end_lba = base_lba + container["sector_count"]
                    current_lba = base_lba
                    visited = set()
                    for _ in range(min(max_entries, 4096)):
                        if current_lba in visited or current_lba < base_lba or current_lba >= end_lba:
                            limitations.append("MBR EBR chain contains a loop or out-of-bounds pointer; traversal stopped.")
                            break
                        visited.add(current_lba)
                        image.seek(current_lba * 512)
                        ebr = image.read(512)
                        if len(ebr) != 512 or ebr[510:512] != b"\x55\xaa":
                            limitations.append("MBR EBR is truncated or has an invalid signature; traversal stopped.")
                            break
                        first = struct.unpack("<B3sB3sII", ebr[446:462])
                        link = struct.unpack("<B3sB3sII", ebr[462:478])
                        boot, _start_chs, part_type, _end_chs, relative_start, sectors = first
                        if part_type and sectors:
                            logical_start = current_lba + relative_start
                            logical_end = logical_start + sectors
                            if (logical_start < base_lba or logical_end > end_lba
                                    or logical_end * 512 > size):
                                limitations.append("MBR logical partition exceeds its extended container or image bounds; skipped.")
                            else:
                                logical_entries.append({
                                    "index": len(logical_entries) + 1, "type": part_type,
                                    "start_lba": logical_start, "sector_count": sectors,
                                    "byte_offset_512": logical_start * 512,
                                    "byte_length_512": sectors * 512,
                                    "bootable": boot == 0x80, "logical_partition": True,
                                    "extended_container_index": container["index"],
                                })
                        _link_boot, _link_start_chs, link_type, _link_end_chs, link_start, link_sectors = link
                        if link_type not in (0x05, 0x0F, 0x85) or not link_sectors:
                            break
                        next_lba = base_lba + link_start
                        if next_lba < base_lba or next_lba >= end_lba:
                            limitations.append("MBR EBR link points outside its extended container; traversal stopped.")
                            break
                        current_lba = next_lba
                    else:
                        limitations.append("MBR EBR traversal reached its configured safety limit.")
                artifacts.append(("disk_summary", "Master Boot Record", None, None,
                                  {"image_size_bytes": size, "partition_scheme": "MBR",
                                   "partition_count": len(entries) + len(logical_entries),
                                   "primary_partition_count": len(entries),
                                   "logical_partition_count": len(logical_entries)}))
                for item in entries:
                    item.pop("boot_flag_raw", None)
                    artifacts.append(("disk_partition", f"MBR partition {item['index']}", None, None,
                                      {**item, "filesystem_not_parsed": True}))
                for item in logical_entries:
                    artifacts.append(("disk_partition", f"MBR logical partition {item['index']}", None, None,
                                      {**item, "filesystem_not_parsed": True}))
    except (OSError, ValueError, struct.error, OverflowError) as exc:
        return {"artifacts": [], "limitations": [
            f"Disk partition metadata parsing failed safely: {type(exc).__name__}."
        ], "supported": False}
    limitations.append("Disk adapter reads MBR/GPT partition metadata only. It does not mount filesystems, recover files, inspect slack/unallocated space or parse EWF containers.")
    return {"artifacts": artifacts, "limitations": limitations, "supported": bool(artifacts)}


def parse_filesystem_boot_metadata(path, partition_offset, partition_length):
    """Read filesystem superblock/boot-sector geometry only; never traverse files or recover data."""
    try:
        with open(path, "rb") as image:
            image.seek(partition_offset)
            boot = image.read(512)
            if len(boot) < 512:
                return None, "Partition boot sector is truncated."
            if boot[3:11] == b"EXFAT   ":
                sector_shift, cluster_shift = boot[108], boot[109]
                if sector_shift < 9 or sector_shift > 12 or cluster_shift > 25:
                    return None, "Invalid exFAT sector or cluster geometry."
                sector_size, cluster_size = 1 << sector_shift, 1 << (sector_shift + cluster_shift)
                volume_sectors = struct.unpack("<Q", boot[72:80])[0]
                if volume_sectors * sector_size > partition_length:
                    return None, "exFAT declared volume exceeds partition bounds."
                return {"filesystem": "exFAT", "bytes_per_sector": sector_size,
                        "sectors_per_cluster": 1 << cluster_shift, "cluster_size_bytes": cluster_size,
                        "volume_sectors": volume_sectors, "fat_offset_sectors": struct.unpack("<I", boot[80:84])[0],
                        "fat_length_sectors": struct.unpack("<I", boot[84:88])[0],
                        "cluster_heap_offset": struct.unpack("<I", boot[88:92])[0],
                        "cluster_count": struct.unpack("<I", boot[92:96])[0],
                        "root_cluster": struct.unpack("<I", boot[96:100])[0],
                        "metadata_only": True}, None
            if boot[510:512] == b"\x55\xaa":
                bytes_per_sector = struct.unpack("<H", boot[11:13])[0]
                sectors_per_cluster = boot[13]
                if bytes_per_sector in (512, 1024, 2048, 4096) and sectors_per_cluster and not (sectors_per_cluster & (sectors_per_cluster - 1)):
                    total_sectors = struct.unpack("<I", boot[32:36])[0] or struct.unpack("<H", boot[19:21])[0]
                    if total_sectors * bytes_per_sector > partition_length:
                        return None, "Filesystem declared volume exceeds partition bounds."
                    if total_sectors * bytes_per_sector <= partition_length:
                        if boot[3:11] == b"NTFS    ":
                            cluster_size = bytes_per_sector * sectors_per_cluster
                            mft_cluster = struct.unpack("<q", boot[48:56])[0]
                            return {"filesystem": "NTFS", "bytes_per_sector": bytes_per_sector,
                                    "sectors_per_cluster": sectors_per_cluster, "cluster_size_bytes": cluster_size,
                                    "total_sectors": total_sectors, "mft_cluster": mft_cluster,
                                    "volume_serial": boot[72:80].hex(), "metadata_only": True}, None
                        reserved = struct.unpack("<H", boot[14:16])[0]
                        fats = boot[16]
                        fat16_size = struct.unpack("<H", boot[22:24])[0]
                        fat32_size = struct.unpack("<I", boot[36:40])[0]
                        fat_type = "FAT32" if fat32_size else ("FAT16" if fat16_size else "FAT12")
                        return {"filesystem": fat_type, "bytes_per_sector": bytes_per_sector,
                                "sectors_per_cluster": sectors_per_cluster,
                                "cluster_size_bytes": bytes_per_sector * sectors_per_cluster,
                                "reserved_sectors": reserved, "fat_count": fats,
                                "total_sectors": total_sectors,
                                "fat_size_sectors": fat32_size or fat16_size,
                                "metadata_only": True}, None
            image.seek(partition_offset + 1024)
            superblock = image.read(1024)
            if len(superblock) == 1024 and superblock[56:58] == b"\x53\xef":
                inodes = struct.unpack("<I", superblock[0:4])[0]
                blocks = struct.unpack("<I", superblock[4:8])[0]
                log_block_size = struct.unpack("<I", superblock[24:28])[0]
                if log_block_size > 6:
                    return None, "Invalid ext filesystem block-size exponent."
                block_size = 1024 << log_block_size
                if blocks * block_size > partition_length:
                    return None, "ext filesystem declared size exceeds partition bounds."
                return {"filesystem": "ext2/ext3/ext4", "inodes_count": inodes,
                        "blocks_count_low": blocks, "block_size_bytes": block_size,
                        "blocks_per_group": struct.unpack("<I", superblock[32:36])[0],
                        "inode_size": struct.unpack("<H", superblock[88:90])[0],
                        "feature_compat": struct.unpack("<I", superblock[92:96])[0],
                        "feature_incompat": struct.unpack("<I", superblock[96:100])[0],
                        "feature_ro_compat": struct.unpack("<I", superblock[100:104])[0],
                        "metadata_only": True}, None
    except (OSError, ValueError, struct.error, OverflowError):
        return None, "Filesystem boot metadata could not be read safely."
    return None, None



def parse_fat32_root_directory(path, partition_offset, partition_length, info,
                               max_entries=10000, max_clusters=4096):
    """Enumerate bounded FAT32 root-directory records without modifying the image."""
    if info.get("filesystem") != "FAT32":
        return [], []
    bps = info["bytes_per_sector"]
    spc = info["sectors_per_cluster"]
    reserved = info["reserved_sectors"]
    fat_count = info["fat_count"]
    fat_sectors = info["fat_size_sectors"]
    root_cluster = info.get("root_cluster")
    total_sectors = info["total_sectors"]
    cluster_count = info.get("cluster_count") or (
        (total_sectors - reserved - fat_count * fat_sectors) // spc
    )
    if (bps not in (512, 1024, 2048, 4096) or not spc or
            spc > 128 or spc & (spc - 1) or not reserved or
            not fat_count or fat_count > 4 or not fat_sectors or
            not root_cluster or root_cluster < 2 or
            root_cluster >= cluster_count + 2):
        return [], ["FAT32 root-directory geometry is invalid; traversal skipped."]
    data_sector = reserved + fat_count * fat_sectors
    cluster_bytes = bps * spc
    fat_offset = partition_offset + reserved * bps
    fat_length = fat_sectors * bps
    data_length = total_sectors * bps
    if data_length > partition_length or fat_length > partition_length - reserved * bps:
        return [], ["FAT32 allocation metadata exceeds partition bounds; traversal skipped."]
    artifacts, limitations, visited = [], [], set()
    current = root_cluster
    try:
        with open(path, "rb") as image:
            for _ in range(min(max_clusters, cluster_count)):
                if current < 2 or current >= cluster_count + 2 or current in visited:
                    limitations.append("FAT32 root cluster chain contains an invalid pointer or loop; traversal stopped.")
                    break
                visited.add(current)
                relative = (data_sector + (current - 2) * spc) * bps
                if relative < 0 or relative + cluster_bytes > partition_length:
                    limitations.append("FAT32 root cluster exceeds partition bounds; traversal stopped.")
                    break
                image.seek(partition_offset + relative)
                cluster = image.read(cluster_bytes)
                if len(cluster) != cluster_bytes:
                    limitations.append("FAT32 root cluster is truncated; traversal stopped.")
                    break
                for offset in range(0, len(cluster), 32):
                    entry = cluster[offset:offset + 32]
                    if len(entry) < 32:
                        break
                    first = entry[0]
                    if first == 0x00:
                        return artifacts, limitations
                    if entry[11] == 0x0F:
                        continue
                    deleted = first == 0xE5
                    raw_name = entry[:11]
                    if deleted:
                        name = "[deleted FAT32 directory entry]"
                    else:
                        base = raw_name[:8].decode("ascii", "replace").rstrip()
                        ext = raw_name[8:11].decode("ascii", "replace").rstrip()
                        name = base + (("." + ext) if ext else "")
                    attributes = entry[11]
                    if attributes & 0x08:
                        continue
                    cluster_high = struct.unpack("<H", entry[20:22])[0]
                    cluster_low = struct.unpack("<H", entry[26:28])[0]
                    first_cluster = (cluster_high << 16) | cluster_low
                    file_size = struct.unpack("<I", entry[28:32])[0]
                    artifacts.append(("filesystem_directory_entry", name[:255], None, None, {
                        "filesystem": "FAT32", "deleted_entry": deleted,
                        "attributes": attributes, "directory": bool(attributes & 0x10),
                        "first_cluster": first_cluster, "size_bytes": file_size,
                        "short_name_raw_hex": raw_name.hex(),
                        "partition_offset_bytes": partition_offset,
                        "directory_cluster": current, "entry_offset_in_cluster": offset,
                        "metadata_only": True,
                    }))
                    if len(artifacts) >= max_entries:
                        limitations.append("FAT32 directory entry count reached its safety limit.")
                        return artifacts, limitations
                fat_entry_offset = current * 4
                if fat_entry_offset + 4 > fat_length:
                    limitations.append("FAT32 allocation-table entry exceeds FAT bounds; traversal stopped.")
                    break
                image.seek(fat_offset + fat_entry_offset)
                raw_next = image.read(4)
                if len(raw_next) != 4:
                    limitations.append("FAT32 allocation-table entry is truncated; traversal stopped.")
                    break
                next_cluster = struct.unpack("<I", raw_next)[0] & 0x0FFFFFFF
                if next_cluster >= 0x0FFFFFF8:
                    break
                if next_cluster == 0x0FFFFFF7 or next_cluster < 2:
                    limitations.append("FAT32 root cluster chain contains a free or bad-cluster marker; traversal stopped.")
                    break
                current = next_cluster
            else:
                limitations.append("FAT32 root-directory traversal reached its cluster safety limit.")
    except (OSError, ValueError, struct.error, OverflowError):
        return artifacts, limitations + ["FAT32 root-directory traversal failed safely."]
    return artifacts, limitations


def enrich_disk_filesystem_metadata(path, result):
    """Add bounded filesystem geometry for partition entries without reading file contents."""
    extra, limitations = [], []
    for kind, value, line_no, timestamp, metadata in result.get("artifacts", []):
        if kind != "disk_partition":
            continue
        info, warning = parse_filesystem_boot_metadata(
            path, metadata["byte_offset_512"], metadata["byte_length_512"])
        if info:
            extra.append(("filesystem_metadata", info["filesystem"], None, None,
                          {"partition": value, **info}))
            if info["filesystem"] == "FAT32":
                directory, directory_limits = parse_fat32_root_directory(
                    path, metadata["byte_offset_512"], metadata["byte_length_512"], info)
                extra.extend((kind, name, line_no, timestamp, {**data, "partition": value})
                             for kind, name, line_no, timestamp, data in directory)
                limitations.extend(f"{value}: {item}" for item in directory_limits)
        elif warning:
            limitations.append(f"{value}: {warning}")
    result["artifacts"].extend(extra)
    result["limitations"].extend(limitations)
    result["limitations"].append("Filesystem support is limited to bounded NTFS, FAT12/16/32, exFAT and ext2/3/4 boot/superblock geometry. Directory traversal, file extraction, deleted-file recovery, journals and unallocated-space analysis are not implemented.")
    return result


def parse_sqlite_metadata(path):
    """Read bounded SQLite schema metadata only using an immutable read-only connection."""
    artifacts, limitations = [], []
    uri = Path(path).resolve().as_uri() + "?mode=ro&immutable=1"
    connection = None
    try:
        connection = sqlite3.connect(uri, uri=True, timeout=1.0)
        connection.execute("PRAGMA query_only=ON")
        rows = connection.execute(
            "SELECT name, substr(sql, 1, 4000) AS sql FROM sqlite_master WHERE type='table' "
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


def _structured_strings(value, path="$", depth=0, budget=None):
    """Yield bounded (field path, scalar text) pairs from parsed JSON/XML values."""
    if budget is None:
        budget = [10_000]
    if budget[0] <= 0 or depth > 32:
        return
    budget[0] -= 1
    if isinstance(value, dict):
        for index, (key, child) in enumerate(value.items()):
            if index >= 2_000:
                break
            yield from _structured_strings(child, f"{path}.{str(key)[:200]}", depth + 1, budget)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            if index >= 2_000:
                break
            yield from _structured_strings(child, f"{path}[{index}]", depth + 1, budget)
    elif isinstance(value, (str, int, float, bool)) and value is not None:
        yield path[:1000], str(value)[:4000]


def parse_structured_document(path, mime, max_bytes, tz, year, modules):
    """Parse bounded JSON/XML/CSV records; no external resources or entity expansion."""
    artifacts, limitations, found = [], [], {}
    try:
        with open(path, "rb") as source:
            raw = source.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raw = raw[:max_bytes]
            limitations.append(f"Structured document truncated at {max_bytes} bytes.")
        text = raw.decode("utf-8-sig", "strict")
        if mime == "application/json":
            document = json.loads(text)
            strings = list(_structured_strings(document))
        elif mime == "application/xml":
            if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.IGNORECASE):
                raise ValueError("DTD and entity declarations are not supported")
            root = ET.fromstring(text)
            def xml_values(element, path_name="$", depth=0, budget=None):
                if budget is None:
                    budget = [10_000]
                if budget[0] <= 0 or depth > 32:
                    return
                budget[0] -= 1
                if element.text and element.text.strip():
                    yield path_name[:1000], element.text.strip()[:4000]
                for index, child in enumerate(element):
                    if index >= 2_000:
                        break
                    yield from xml_values(child, path_name + "/" + str(child.tag)[:200], depth + 1, budget)
            strings = list(xml_values(root, "$/" + str(root.tag)))
        elif mime == "text/csv":
            reader = csv.DictReader(io.StringIO(text, newline=""))
            if not reader.fieldnames:
                raise ValueError("CSV header row is missing")
            strings = []
            for row_number, row in enumerate(reader, start=2):
                if row_number > 10_001:
                    limitations.append("CSV row count capped at 10,000.")
                    break
                for column, (key, value) in enumerate(row.items()):
                    if column >= 500:
                        break
                    if value is not None:
                        strings.append((f"row[{row_number}].{str(key)[:200]}", value[:4000]))
                    if len(strings) >= 10_000:
                        limitations.append("CSV structured field count capped at 10,000.")
                        break
                if len(strings) >= 10_000:
                    break
        else:
            raise ValueError("unsupported structured document type")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ET.ParseError, csv.Error, ValueError, RecursionError) as exc:
        return {"artifacts": [], "limitations": [
            f"Structured document parsing failed safely: {type(exc).__name__}."
        ], "supported": False}

    if len(strings) >= 10_000:
        limitations.append("Structured field count capped at 10,000.")
    for field_path, value in strings[:10_000]:
        artifacts.append(("structured_field", value[:1000], None, None,
                          {"field_path": field_path, "source_format": mime}))
        if "log_events" in modules:
            parsed = parse_timestamp(value, tz, year)
            if parsed:
                artifacts.append(("log_event", value[:500], None, fmt_ts(parsed[0]),
                                  {**parsed[1], "field_path": field_path, "source_format": mime}))
        if "indicators" in modules:
            for kind, rx in INDICATOR_PATTERNS.items():
                for hit in rx.findall(value):
                    indicator = hit.rstrip(".,;)") if kind == "url" else hit
                    if kind == "ipv6_candidate":
                        try:
                            indicator = str(ipaddress.IPv6Address(indicator))
                        except ValueError:
                            continue
                        indicator_type = "ipv6"
                    else:
                        indicator_type = kind
                    if indicator_type in ("email", "md5", "sha1", "sha256"):
                        indicator = indicator.lower()
                    record = found.setdefault((indicator_type, indicator), {"count": 0, "fields": []})
                    record["count"] += 1
                    if len(record["fields"]) < 20 and field_path not in record["fields"]:
                        record["fields"].append(field_path)
    for (kind, value), metadata in sorted(found.items()):
        artifacts.append(("indicator", value, None, None,
                          {"indicator_type": kind, **metadata, "source_format": mime}))
    limitations.append("Structured extraction is bounded and schema-agnostic; field paths preserve source location. Validate every extracted value against the original evidence.")
    return {"artifacts": artifacts, "limitations": limitations, "supported": True}


MEMORY_PLUGINS = {
    "windows": ("windows.info", "windows.pslist", "windows.pstree", "windows.netscan"),
    "linux": ("linux.pslist", "linux.pstree", "linux.bash", "linux.sockstat"),
}


def parse_memory_dump(path, platform="windows", plugins=None, timeout_seconds=600,
                      max_output_bytes=5 * 1024 * 1024):
    """Run explicitly allowlisted Volatility 3 plugins without a shell.

    This adapter is optional: install requirements-memory.txt and the 'vol' CLI.
    Raw memory is never copied into the result; only bounded JSON plugin output is stored.
    """
    if platform not in MEMORY_PLUGINS:
        return {"artifacts": [], "limitations": ["Unsupported memory platform; choose windows or linux."],
                "supported": False}
    selected = list(plugins or [MEMORY_PLUGINS[platform][0]])
    if not selected or len(selected) > 4 or any(plugin not in MEMORY_PLUGINS[platform] for plugin in selected):
        return {"artifacts": [], "limitations": ["Memory plugin selection is empty, too large, or not allowlisted."],
                "supported": False}
    if not os.path.isfile(path):
        return {"artifacts": [], "limitations": ["Memory image is unavailable."], "supported": False}
    executable = shutil.which("vol")
    if not executable:
        return {"artifacts": [], "limitations": [
            "Volatility 3 is not installed. Install the optional requirements-memory.txt and ensure 'vol' is on PATH."
        ], "supported": False}
    artifacts, limitations = [], []
    for plugin in selected:
        with tempfile.TemporaryFile(mode="w+b") as output:
            command = [executable, "-f", os.path.abspath(path), "--offline", "--renderer=json", plugin]
            try:
                completed = subprocess.run(
                    command, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
                    timeout=timeout_seconds, check=False, shell=False,
                    env={"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""),
                         "PYTHONIOENCODING": "utf-8"},
                )
            except subprocess.TimeoutExpired:
                limitations.append(f"Volatility plugin {plugin} exceeded the {timeout_seconds}-second time limit.")
                continue
            output.seek(0, os.SEEK_END)
            output_size = output.tell()
            if output_size > max_output_bytes:
                limitations.append(f"Volatility plugin {plugin} output exceeded the configured output limit.")
                continue
            if completed.returncode != 0:
                limitations.append(f"Volatility plugin {plugin} failed (exit {completed.returncode}); inspect worker logs.")
                continue
            output.seek(0)
            try:
                rendered = json.loads(output.read().decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                limitations.append(f"Volatility plugin {plugin} did not return valid JSON; output discarded.")
                continue
            artifacts.append(("memory_plugin_result", plugin, None, None, {
                "platform": platform, "plugin": plugin, "renderer": "json", "result": rendered,
                "output_bytes": output_size, "requires_human_review": True,
            }))
    if not artifacts:
        limitations.append("No memory plugin produced a validated result.")
    limitations.append("Memory plugin output is a review aid; verify symbols, OS profile and source offsets independently.")
    return {"artifacts": artifacts, "limitations": limitations, "supported": bool(artifacts)}


def _process_file_core(path, ident, modules, tz, year, max_bytes):
    """Returns {"artifacts": [(type, value, line_no, ts, data)], "limitations": [...], "supported": bool}."""
    arts, limits = [], []
    if "memory" in modules:
        return parse_memory_dump(path, ident.get("memory_platform", "windows"),
                                 ident.get("memory_plugins"))
    if ident.get("mime") in ("application/json", "application/xml", "text/csv") and "identify" in modules:
        result = parse_structured_document(path, ident["mime"], max_bytes, tz, year, modules)
        result["artifacts"].insert(0, ("file_identification", ident["label"], None, None,
                                      {"mime": ident["mime"], "basis": ident["basis"]}))
        return result
    if ident.get("mime") == "application/x-disk-image" and "identify" in modules:
        result = parse_disk_partition_metadata(path, max_bytes=max_bytes)
        result = enrich_disk_filesystem_metadata(path, result)
        result["artifacts"].insert(0, ("file_identification", ident["label"], None, None,
                                      {"mime": ident["mime"], "basis": ident["basis"]}))
        return result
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
    if ident.get("mime") == "application/x-pcapng" and ("indicators" in modules or "network" in modules):
        result = parse_pcapng(path, max_bytes)
        if "identify" in modules:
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
                            indicator_type = kind
                            if kind == "ipv6_candidate":
                                try:
                                    val = str(ipaddress.IPv6Address(val))
                                except ValueError:
                                    continue
                                indicator_type = "ipv6"
                            if indicator_type in ("email", "md5", "sha1", "sha256"):
                                val = val.lower()
                            rec = found.setdefault((indicator_type, val), [0, line_no])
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



def process_file(path, ident, modules, tz, year, max_bytes):
    """Run deterministic parsers plus bounded format-specific metadata adapters."""
    result = _process_file_core(path, ident, modules, tz, year, max_bytes)
    if "identify" not in modules:
        return result
    try:
        from .metadata_extractors import extract_metadata
        metadata_result = extract_metadata(path, ident.get("filename", ""), max_bytes, ident.get("mime"))
        metadata_artifacts = metadata_result.get("artifacts", [])
        result["artifacts"].extend(metadata_artifacts)
        # Extract deterministic indicators from text recovered inside PDFs/DOCX
        # and other format adapters. Keep a direct artifact reference to the
        # extracted-text record so reports can trace every match to its page,
        # paragraph, table row or source container.
        if "indicators" in modules:
            for artifact in list(metadata_artifacts):
                if artifact[0] not in ("extracted_text", "transcript_segment"):
                    continue
                text_value = str(artifact[1])[:200_000]
                source_data = artifact[4] if isinstance(artifact[4], dict) else {}
                source_ref = {key: source_data[key] for key in
                              ("source_format", "page", "paragraph", "table", "row", "start", "end", "engine")
                              if key in source_data}
                for indicator_kind, pattern in INDICATOR_PATTERNS.items():
                    matches = pattern.findall(text_value)
                    for match in matches[:100]:
                        value = match.rstrip(".,;)") if indicator_kind == "url" else match
                        normal_kind = indicator_kind
                        if indicator_kind == "ipv6_candidate":
                            try:
                                value = str(ipaddress.IPv6Address(value))
                            except ValueError:
                                continue
                            normal_kind = "ipv6"
                        if normal_kind in ("email", "md5", "sha1", "sha256"):
                            value = value.lower()
                        result["artifacts"].append((
                            "indicator", value, None, None,
                            {"indicator_type": normal_kind, "count": 1,
                             "extraction_source": ("timestamped_audio_transcript" if artifact[0] == "transcript_segment" else "embedded_document_text"),
                             "source_location": source_ref,
                             "requires_human_review": True}
                        ))
        from .metadata_analysis import analyse_metadata
        result["artifacts"].extend(
            analyse_metadata(metadata_artifacts, ident.get("filename", ""), ident.get("mime", ""))
        )
        from .metasleuth_analysis import analyse_file as analyse_metasleuth
        result["artifacts"].extend(
            analyse_metasleuth(path, ident.get("filename", ""), metadata_artifacts,
                               ident.get("mime", ""))
        )
        result["limitations"].extend(metadata_result.get("limitations", []))
        result["supported"] = bool(result.get("supported") or metadata_result.get("supported"))
    except Exception as exc:
        result["limitations"].append(
            f"Format-specific metadata adapter failed safely: {type(exc).__name__}."
        )
    return result
