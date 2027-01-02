import json
import os
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from flask import current_app
from PIL import Image, ExifTags
from pypdf import PdfReader
from mutagen import File as MutagenFile


def _is_valid_gps(lat: float | None, lon: float | None) -> bool:
    if lat is None or lon is None:
        return False
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (ValueError, TypeError):
        return False
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return False
    # Reject 0,0 sentinel unless explicitly valid? Keep 0,0 out only if clearly unset by cameras.
    return True


def _parse_iso6709_location(raw: str) -> tuple[float, float, float | None] | None:
    """Parse QuickTime/MP4 ISO 6709 GPS string like '+37.7749-122.4194+010.5/'."""
    if not raw:
        return None
    m = re.search(r"([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)?", str(raw).strip())
    if not m:
        return None
    try:
        lat = float(m.group(1))
        lon = float(m.group(2))
        alt = float(m.group(3)) if m.group(3) else None
        if _is_valid_gps(lat, lon):
            return round(lat, 6), round(lon, 6), (round(alt, 2) if alt is not None else None)
    except ValueError:
        return None
    return None


def _extract_labeled_gps_from_text(text: str, source_field: str) -> list[dict]:
    """Extract explicitly labeled GPS coordinates from document/metadata text only."""
    if not text:
        return []
    found: list[dict] = []
    seen = set()
    # Pattern 1: "lat: 28.6139, lon: 77.2090" or "latitude=..., longitude=..."
    p1 = re.compile(
        r"(?:lat(?:itude)?)\s*[:=]\s*([+-]?\d{1,2}\.\d{3,})\s*[,;\s]+\s*(?:lon(?:gitude)?|lng)\s*[:=]\s*([+-]?\d{1,3}\.\d{3,})",
        re.IGNORECASE,
    )
    for m in p1.finditer(text):
        try:
            lat, lon = round(float(m.group(1)), 6), round(float(m.group(2)), 6)
            if _is_valid_gps(lat, lon) and (lat, lon) not in seen:
                seen.add((lat, lon))
                found.append({
                    "latitude": lat,
                    "longitude": lon,
                    "altitude": None,
                    "source_field": source_field,
                    "location_origin": "INFERRED",
                    "captured_at": None,
                })
        except ValueError:
            continue
    # Pattern 2: "GPS: 28.6139, 77.2090"
    p2 = re.compile(
        r"(?:gps|coordinates?|location)\s*[:=]\s*([+-]?\d{1,2}\.\d{3,})\s*,\s*([+-]?\d{1,3}\.\d{3,})",
        re.IGNORECASE,
    )
    for m in p2.finditer(text):
        try:
            lat, lon = round(float(m.group(1)), 6), round(float(m.group(2)), 6)
            if _is_valid_gps(lat, lon) and (lat, lon) not in seen:
                seen.add((lat, lon))
                found.append({
                    "latitude": lat,
                    "longitude": lon,
                    "altitude": None,
                    "source_field": source_field,
                    "location_origin": "INFERRED",
                    "captured_at": None,
                })
        except ValueError:
            continue
    return found[:5]


def _to_degrees(value) -> float | None:
    try:
        d = float(value[0])
        m = float(value[1])
        s = float(value[2])
        return d + (m / 60.0) + (s / 3600.0)
    except Exception:
        return None


def _safe_str(val: Any) -> str:
    if isinstance(val, bytes):
        try:
            return val.decode("utf-8", errors="replace").replace("\x00", "").strip()[:1000]
        except Exception:
            return f"<binary {len(val)} bytes>"
    return str(val).replace("\x00", "").strip()[:1000]


def _extract_entities_from_text(text: str) -> dict:
    if not text:
        return {}
    emails = sorted(set(re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)))[:25]
    urls = sorted(set(re.findall(r"https?://[^\s<>\"']+", text)))[:25]
    ips = sorted(set(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text)))[:25]
    phones = sorted(set(re.findall(r"(?:\+?\d[\d\s\-()]{7,}\d)", text)))[:15]
    dates = sorted(set(re.findall(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?\b", text)))[:25]
    entities = {}
    if emails:
        entities["emails"] = emails
    if urls:
        entities["urls"] = urls
    if ips:
        entities["ip_addresses"] = ips
    if phones:
        entities["phone_numbers"] = [p.strip() for p in phones if len(re.sub(r"\D", "", p)) >= 8]
    if dates:
        entities["iso_dates"] = dates
    return entities


def extract_image_metadata(path: Path) -> tuple[list[dict], list[dict], str | None]:
    meta: list[dict] = []
    gps_list: list[dict] = []

    with Image.open(path) as img:
        meta.append({"category": "exif", "field_key": "Format", "field_value": _safe_str(img.format)})
        meta.append({"category": "exif", "field_key": "ImageWidth", "field_value": str(img.width)})
        meta.append({"category": "exif", "field_key": "ImageHeight", "field_value": str(img.height)})
        meta.append({"category": "exif", "field_key": "ColorMode", "field_value": _safe_str(img.mode)})

        exif_raw = img.getexif()
        gps_info = {}
        captured_at = None

        if exif_raw:
            tag_map = ExifTags.TAGS
            gps_tag_map = ExifTags.GPSTAGS

            for tag_id, value in exif_raw.items():
                tag_name = tag_map.get(tag_id, f"Tag_{tag_id}")
                if tag_name == "GPSInfo":
                    try:
                        gps_ifd = exif_raw.get_ifd(tag_id)
                        for g_id, g_val in gps_ifd.items():
                            gps_info[gps_tag_map.get(g_id, str(g_id))] = g_val
                    except Exception:
                        if isinstance(value, dict):
                            for g_id, g_val in value.items():
                                gps_info[gps_tag_map.get(g_id, str(g_id))] = g_val
                    continue

                val_str = _safe_str(value)
                if val_str:
                    meta.append({"category": "exif", "field_key": str(tag_name), "field_value": val_str})
                    if tag_name in ("DateTimeOriginal", "DateTime", "DateTimeDigitized") and not captured_at:
                        captured_at = val_str

            # Also inspect Exif Sub-IFD (0x8769)
            try:
                exif_ifd = exif_raw.get_ifd(0x8769)
                for tag_id, value in exif_ifd.items():
                    tag_name = tag_map.get(tag_id, f"ExifTag_{tag_id}")
                    if tag_name in ("MakerNote", "UserComment") and isinstance(value, bytes) and len(value) > 256:
                        continue
                    val_str = _safe_str(value)
                    if val_str and not any(m["field_key"] == str(tag_name) for m in meta):
                        meta.append({"category": "exif", "field_key": str(tag_name), "field_value": val_str})
                        if tag_name == "DateTimeOriginal":
                            captured_at = val_str
            except Exception:
                pass

        if gps_info:
            lat = _to_degrees(gps_info.get("GPSLatitude"))
            lon = _to_degrees(gps_info.get("GPSLongitude"))
            lat_ref = str(gps_info.get("GPSLatitudeRef", "N")).upper()
            lon_ref = str(gps_info.get("GPSLongitudeRef", "E")).upper()
            alt = None
            if gps_info.get("GPSAltitude") is not None:
                try:
                    alt = float(gps_info.get("GPSAltitude"))
                    if str(gps_info.get("GPSAltitudeRef", "0")) in ("1", "b'\\x01'"):
                        alt = -alt
                except Exception:
                    alt = None

            if lat is not None and lon is not None:
                if lat_ref.startswith("S"):
                    lat = -abs(lat)
                if lon_ref.startswith("W"):
                    lon = -abs(lon)
                if _is_valid_gps(lat, lon):
                    gps_list.append({
                        "latitude": round(lat, 6),
                        "longitude": round(lon, 6),
                        "altitude": round(alt, 2) if alt is not None else None,
                        "source_field": "EXIF GPS",
                        "location_origin": "EXTRACTED",
                        "captured_at": captured_at,
                    })
                    meta.append({"category": "gps", "field_key": "Latitude", "field_value": str(round(lat, 6))})
                    meta.append({"category": "gps", "field_key": "Longitude", "field_value": str(round(lon, 6))})
                    if alt is not None:
                        meta.append({"category": "gps", "field_key": "Altitude", "field_value": f"{round(alt, 2)} m"})
                else:
                    meta.append({"category": "gps", "field_key": "GPSValidationStatus", "field_value": "Invalid coordinates rejected (out of range)."})

        # Check PNG/info text metadata
        if hasattr(img, "info") and isinstance(img.info, dict):
            for k, v in img.info.items():
                if k in ("exif", "icc_profile", "photoshop"):
                    continue
                if isinstance(v, (str, int, float)):
                    meta.append({"category": "exif", "field_key": _safe_str(k), "field_value": _safe_str(v)})

    return meta, gps_list, None


def extract_pdf_metadata(path: Path) -> tuple[list[dict], str]:
    meta: list[dict] = []
    text_parts: list[str] = []

    reader = PdfReader(str(path))
    meta.append({"category": "document", "field_key": "PageCount", "field_value": str(len(reader.pages))})
    if reader.is_encrypted:
        meta.append({"category": "document", "field_key": "Encrypted", "field_value": "True"})

    doc_info = reader.metadata
    if doc_info:
        for k, v in doc_info.items():
            key_clean = str(k).lstrip("/")
            val_clean = _safe_str(v)
            if val_clean:
                meta.append({"category": "document", "field_key": key_clean, "field_value": val_clean})

    for i, page in enumerate(reader.pages[:30]):
        try:
            t = page.extract_text() or ""
            if t.strip():
                text_parts.append(t)
        except Exception:
            continue
        if sum(len(x) for x in text_parts) > 50000:
            break

    return meta, "\n".join(text_parts)[:50000]


def extract_ooxml_metadata(path: Path) -> list[dict]:
    meta: list[dict] = []
    if not zipfile.is_zipfile(path):
        return meta
    try:
        with zipfile.ZipFile(path, "r") as zf:
            if "docProps/core.xml" in zf.namelist():
                raw = zf.read("docProps/core.xml")
                root = ET.fromstring(raw)
                for child in root:
                    tag = child.tag.split("}")[-1]
                    if child.text and child.text.strip():
                        meta.append({"category": "document", "field_key": tag, "field_value": _safe_str(child.text)})
            if "docProps/app.xml" in zf.namelist():
                raw = zf.read("docProps/app.xml")
                root = ET.fromstring(raw)
                for child in root:
                    tag = child.tag.split("}")[-1]
                    if child.text and child.text.strip() and tag in ("Application", "AppVersion", "Company", "Pages", "Words", "TotalTime"):
                        meta.append({"category": "document", "field_key": tag, "field_value": _safe_str(child.text)})
    except Exception:
        pass
    return meta


def extract_media_metadata(path: Path) -> tuple[list[dict], list[dict]]:
    meta: list[dict] = []
    gps_list: list[dict] = []
    try:
        m = MutagenFile(str(path), easy=False)
        if m is not None:
            info = getattr(m, "info", None)
            if info:
                for attr, label in [
                    ("length", "DurationSeconds"),
                    ("bitrate", "Bitrate"),
                    ("sample_rate", "SampleRate"),
                    ("channels", "Channels"),
                    ("codec", "Codec"),
                ]:
                    val = getattr(info, attr, None)
                    if val is not None:
                        if attr == "length":
                            meta.append({"category": "media", "field_key": label, "field_value": f"{round(float(val), 2)} s"})
                        else:
                            meta.append({"category": "media", "field_key": label, "field_value": _safe_str(val)})
            if getattr(m, "mime", None):
                meta.append({"category": "media", "field_key": "ContainerMime", "field_value": ", ".join(m.mime)})
            tags = getattr(m, "tags", None)
            if tags:
                count = 0
                for k in list(tags.keys()):
                    val = tags.get(k)
                    if val is None:
                        continue
                    s = _safe_str(val)
                    k_str = _safe_str(k)
                    k_low = k_str.lower()
                    # Check MP4/QuickTime ISO 6709 location tags
                    if any(tag_tok in k_low for tag_tok in ("©xyz", "xyz", "location", "gps", "com.apple.quicktime.location")):
                        parsed = _parse_iso6709_location(s)
                        if parsed:
                            lat, lon, alt = parsed
                            gps_list.append({
                                "latitude": lat,
                                "longitude": lon,
                                "altitude": alt,
                                "source_field": f"Media Metadata ({k_str})",
                                "location_origin": "EXTRACTED",
                                "captured_at": None,
                            })
                            meta.append({"category": "gps", "field_key": "Latitude", "field_value": str(lat)})
                            meta.append({"category": "gps", "field_key": "Longitude", "field_value": str(lon)})
                            if alt is not None:
                                meta.append({"category": "gps", "field_key": "Altitude", "field_value": f"{alt} m"})
                    if count < 40 and s and len(s) < 400:
                        meta.append({"category": "media", "field_key": k_str, "field_value": s})
                        count += 1
    except Exception:
        pass
    return meta, gps_list


def transcribe_audio_if_configured(path: Path) -> dict | None:
    provider = current_app.config.get("STT_PROVIDER", "none")
    api_key = current_app.config.get("STT_API_KEY", "")
    allow_ext = current_app.config.get("ALLOW_EXTERNAL_AI_TRANSMISSION", False)

    if provider == "none":
        return None
    if provider == "openai":
        if not api_key or not allow_ext:
            return {
                "status": "unconfigured",
                "message": "External audio transcription requires STT_API_KEY and ALLOW_EXTERNAL_AI_TRANSMISSION=true.",
                "segments": [],
            }
        try:
            import requests
            with open(path, "rb") as f:
                resp = requests.post(
                    "https://api.openai.com/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    files={"file": f},
                    data={
                        "model": current_app.config.get("STT_MODEL", "whisper-1"),
                        "response_format": "verbose_json",
                    },
                    timeout=90,
                )
            resp.raise_for_status()
            data = resp.json()
            return {
                "status": "completed",
                "provider": "openai",
                "text": data.get("text", ""),
                "segments": [
                    {
                        "start": s.get("start"),
                        "end": s.get("end"),
                        "text": s.get("text", "").strip(),
                    }
                    for s in data.get("segments", [])
                ],
            }
        except Exception as exc:
            return {"status": "failed", "message": f"Transcription error: {exc}", "segments": []}
    return {"status": "unconfigured", "message": f"Unsupported STT_PROVIDER: {provider}", "segments": []}


def extract_evidence(path: Path, category: str, original_filename: str) -> dict:
    """
    Main extraction entrypoint.
    Never fabricates metadata. If none is found, returns empty metadata_records.
    """
    metadata_records: list[dict] = []
    gps_locations: list[dict] = []
    extracted_text = ""
    transcript = None
    ext = original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else ""

    if category == "image":
        m, g, _ = extract_image_metadata(path)
        metadata_records.extend(m)
        gps_locations.extend(g)
    elif category == "document":
        if ext == "pdf":
            m, t = extract_pdf_metadata(path)
            metadata_records.extend(m)
            extracted_text = t
            gps_locations.extend(_extract_labeled_gps_from_text(t, "PDF Document Text"))
        elif ext in ("docx", "xlsx", "pptx"):
            metadata_records.extend(extract_ooxml_metadata(path))
        elif ext in ("txt", "csv", "json", "xml", "log", "md", "rtf", "html", "htm", "eml"):
            try:
                raw = path.read_bytes()[:200000]
                extracted_text = raw.decode("utf-8", errors="replace")
                line_count = extracted_text.count("\n") + 1
                metadata_records.append({"category": "document", "field_key": "LineCount", "field_value": str(line_count)})
                metadata_records.append({"category": "document", "field_key": "CharacterCount", "field_value": str(len(extracted_text))})
                gps_locations.extend(_extract_labeled_gps_from_text(extracted_text, "Document Text"))
            except Exception:
                pass
    elif category in ("audio", "video"):
        m_media, g_media = extract_media_metadata(path)
        metadata_records.extend(m_media)
        gps_locations.extend(g_media)
        if category == "audio":
            transcript = transcribe_audio_if_configured(path)
            if transcript and transcript.get("text"):
                extracted_text = transcript["text"]
    else:
        if ext == "zip" and zipfile.is_zipfile(path):
            try:
                with zipfile.ZipFile(path, "r") as zf:
                    names = zf.namelist()
                    metadata_records.append({"category": "system", "field_key": "ArchiveEntryCount", "field_value": str(len(names))})
                    metadata_records.append({"category": "system", "field_key": "ArchiveSample", "field_value": ", ".join(names[:15])})
            except Exception:
                pass

    if extracted_text:
        entities = _extract_entities_from_text(extracted_text)
        for ent_key, ent_vals in entities.items():
            metadata_records.append({
                "category": "entities",
                "field_key": ent_key,
                "field_value": json.dumps(ent_vals),
            })

    return {
        "metadata_records": metadata_records,
        "gps_locations": gps_locations,
        "extracted_text": extracted_text[:50000] if extracted_text else None,
        "transcript": transcript,
    }
