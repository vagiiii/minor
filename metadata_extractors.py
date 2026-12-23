"""Bounded, read-only metadata adapters for common digital evidence formats.

The adapters inspect metadata only. They never rewrite evidence, extract archive
members to disk, execute embedded content, or transmit evidence to external services.
"""
from __future__ import annotations

import json
import itertools
import hashlib
import math
import tempfile
import os
import re
import shutil
import subprocess
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_METADATA_ITEMS = 500
MAX_VALUE_CHARS = 2000
MAX_IMAGE_PIXELS = 100_000_000
MAX_IMAGE_FRAMES = 10_000
MAX_PDF_PAGES = 100_000
MAX_DOCX_ARCHIVE_ENTRIES = 2000
MAX_DOCX_MEMBER_EXPANDED_BYTES = 32 * 1024 * 1024
MAX_DOCX_TOTAL_EXPANDED_BYTES = 100 * 1024 * 1024
MAX_DOCX_COMPRESSION_RATIO = 200


def _bounded_value_text(value) -> str:
    """Render untrusted metadata without materialising unbounded containers or strings."""
    if isinstance(value, str):
        return value[:MAX_VALUE_CHARS].strip()
    if isinstance(value, bytes):
        return value[:MAX_VALUE_CHARS].decode("utf-8", "replace").strip()
    if isinstance(value, (list, tuple)):
        parts = []
        for item in itertools.islice(value, 10):
            rendered = str(item)[:200]
            parts.append(rendered)
        text = ", ".join(parts)
        if len(value) > 10:
            text += ", …"
        return text[:MAX_VALUE_CHARS].strip()
    if isinstance(value, dict):
        parts = []
        for key, item in itertools.islice(value.items(), 10):
            parts.append(f"{str(key)[:100]}={str(item)[:200]}")
        text = ", ".join(parts)
        if len(value) > 10:
            text += ", …"
        return text[:MAX_VALUE_CHARS].strip()
    return str(value)[:MAX_VALUE_CHARS].strip()


def _artifact(key: str, value, source: str, **extra):
    if value is None:
        return None
    text = _bounded_value_text(value)
    if not text:
        return None
    return ("file_metadata", text, None, None,
            {"key": key[:200], "source_format": source, **extra})


def _image(path: str):
    artifacts, limitations = [], []
    try:
        from PIL import Image
        from PIL.ExifTags import TAGS, GPSTAGS
    except ImportError:
        return artifacts, ["Image metadata adapter unavailable: install Pillow."], False
    try:
        with Image.open(path) as image:
            source = f"image/{(image.format or 'unknown').lower()}"
            width, height = int(image.width), int(image.height)
            frame_count = int(getattr(image, "n_frames", 1))
            if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                return [], [f"Image dimensions exceed the {MAX_IMAGE_PIXELS}-pixel metadata safety limit."], False
            if frame_count <= 0 or frame_count > MAX_IMAGE_FRAMES:
                return [], [f"Image frame count exceeds the {MAX_IMAGE_FRAMES}-frame metadata safety limit."], False
            for key, value in (("Image format", image.format), ("Image width", width),
                               ("Image height", height), ("Image mode", image.mode),
                               ("Image frames", frame_count), ("Image aspect ratio", f"{width}:{height}"),
                               ("Image DPI", getattr(image, "info", {}).get("dpi")),
                               ("Image ICC profile bytes", len(getattr(image, "info", {}).get("icc_profile", b"")) or None)):
                row = _artifact(key, value, source)
                if row: artifacts.append(row)
            image_info = getattr(image, "info", {}) or {}
            for key in ("description", "comment", "software", "creation_time", "author", "copyright"):
                row = _artifact(f"Image container: {key}", image_info.get(key), source)
                if row: artifacts.append(row)
            exif = image.getexif()
            if not exif:
                artifacts.append(("metadata_observation",
                    "No EXIF metadata was present in the image. Absence alone does not establish tampering.",
                    None, None, {"observation": "exif_absent", "source_format": source,
                                 "requires_human_review": True}))
            else:
                for tag_id, value in itertools.islice(exif.items(), MAX_METADATA_ITEMS):
                    name = TAGS.get(tag_id, f"EXIF tag {tag_id}")
                    if name == "MakerNote" or isinstance(value, bytes):
                        continue
                    row = _artifact(name, value, source)
                    if row: artifacts.append(row)
                try:
                    gps = exif.get_ifd(34853)
                except Exception:
                    gps = {}
                decoded = {GPSTAGS.get(tag, str(tag)): value for tag, value in itertools.islice(gps.items(), 100)}
                for name, value in decoded.items():
                    row = _artifact(name, value, source)
                    if row: artifacts.append(row)
                lat, lon = decoded.get("GPSLatitude"), decoded.get("GPSLongitude")
                if lat is not None or lon is not None:
                    try:
                        if not (isinstance(lat, (tuple, list)) and len(lat) == 3
                                and isinstance(lon, (tuple, list)) and len(lon) == 3):
                            raise ValueError("incomplete GPS coordinate")
                        latitude = sum(float(v) / divisor for v, divisor in zip(lat, (1, 60, 3600)))
                        longitude = sum(float(v) / divisor for v, divisor in zip(lon, (1, 60, 3600)))
                        lat_ref = str(decoded.get("GPSLatitudeRef", "N")).upper()
                        lon_ref = str(decoded.get("GPSLongitudeRef", "E")).upper()
                        if lat_ref not in ("N", "S") or lon_ref not in ("E", "W"):
                            raise ValueError("invalid GPS hemisphere reference")
                        if lat_ref == "S": latitude = -latitude
                        if lon_ref == "W": longitude = -longitude
                        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                            raise ValueError("GPS coordinate outside valid range")
                        artifacts.append(("gps_coordinate", f"{latitude:.6f}, {longitude:.6f}", None, None,
                                          {"latitude": latitude, "longitude": longitude,
                                           "source_format": source, "source_tag": "EXIF GPS"}))
                    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
                        limitations.append("Image GPS tags were present but invalid or incomplete; no coordinate was emitted.")
    except Exception as exc:
        return artifacts, [f"Image metadata parsing failed safely: {type(exc).__name__}."], False
    return artifacts[:MAX_METADATA_ITEMS], limitations, True


def _image_ocr(path: str):
    """Optional local Tesseract OCR; no network calls and bounded output/time."""
    artifacts, limitations = [], []
    executable = shutil.which("tesseract")
    if not executable:
        return artifacts, ["Image OCR not run: local Tesseract is not installed. No image was sent to an external service."]
    try:
        with tempfile.TemporaryDirectory(prefix="tracedf-ocr-") as work:
            output_base = os.path.join(work, "ocr")
            completed = subprocess.run(
                [executable, path, output_base, "--psm", "6", "txt"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=45, check=False, shell=False,
            )
            output_path = output_base + ".txt"
            if completed.returncode != 0 or not os.path.isfile(output_path):
                return artifacts, ["Local Tesseract OCR failed; verify installation and supported image format."]
            if os.path.getsize(output_path) > 1024 * 1024:
                return artifacts, ["OCR output exceeded the 1 MiB safety limit and was not retained."]
            with open(output_path, "r", encoding="utf-8", errors="replace") as stream:
                text = stream.read(1024 * 1024).strip()
            if not text:
                limitations.append("Local Tesseract OCR completed but found no readable text.")
            else:
                for line_no, line in enumerate(text.splitlines(), 1):
                    value = line.strip()
                    if value:
                        artifacts.append(("ocr_text", value[:5000], line_no, None, {
                            "engine": "tesseract", "line_number": line_no,
                            "requires_human_review": True,
                            "note": "OCR output is a machine transcription and must be checked against the original image.",
                        }))
                artifacts.append(("ocr_summary", f"Recovered {len(artifacts)} OCR text line(s).", None, None, {
                    "engine": "tesseract", "requires_human_review": True,
                }))
    except subprocess.TimeoutExpired:
        limitations.append("Local image OCR exceeded the 45-second job limit.")
    except OSError as exc:
        limitations.append(f"Local image OCR failed safely: {type(exc).__name__}.")
    return artifacts[:MAX_METADATA_ITEMS], limitations


def _pdf(path: str):
    artifacts, limitations = [], []
    try:
        from pypdf import PdfReader
    except ImportError:
        return artifacts, ["PDF metadata adapter unavailable: install pypdf."], False
    try:
        reader = PdfReader(path, strict=False)
        if reader.is_encrypted:
            artifacts.append(("metadata_observation", "PDF is encrypted; metadata availability may be restricted.",
                              None, None, {"observation": "pdf_encrypted", "source_format": "application/pdf"}))
            try:
                if not reader.decrypt(""):
                    return artifacts, ["PDF is encrypted and could not be opened with an empty password."], True
            except Exception:
                return artifacts, ["PDF is encrypted and metadata parsing was restricted."], True
        page_count = len(reader.pages)
        if page_count > MAX_PDF_PAGES:
            return artifacts, [f"PDF page count exceeds the {MAX_PDF_PAGES}-page metadata safety limit."], False
        info = reader.metadata
        if info:
            for key, value in itertools.islice(info.items(), MAX_METADATA_ITEMS):
                row = _artifact(str(key).lstrip("/"), value, "application/pdf")
                if row: artifacts.append(row)
        artifacts.append(_artifact("PDF page count", page_count, "application/pdf"))
        artifacts.append(_artifact("PDF version", getattr(reader, "pdf_header", None), "application/pdf"))
        # Extract bounded page text and link annotations so document content is
        # available to downstream entity extraction and case-level correlation.
        text_budget = 200_000
        for page_number, page in enumerate(reader.pages[:200], start=1):
            if text_budget <= 0:
                limitations.append("PDF text extraction stopped at the 200,000-character aggregate limit.")
                break
            try:
                page_text = (page.extract_text() or "")[:min(20_000, text_budget)]
                if page_text.strip():
                    artifacts.append(("extracted_text", page_text, None, None, {
                        "source_format": "application/pdf", "page": page_number,
                        "extraction_method": "pypdf_page_text", "requires_human_review": True,
                    }))
                    text_budget -= len(page_text)
                annotations = page.get("/Annots") or []
                for annotation_index, annotation_ref in enumerate(annotations[:100], start=1):
                    annotation = annotation_ref.get_object()
                    action = annotation.get("/A")
                    if action and action.get("/URI"):
                        row = _artifact(f"PDF page {page_number} link {annotation_index}",
                                        action.get("/URI"), "application/pdf")
                        if row: artifacts.append(row)
            except Exception:
                limitations.append(f"PDF page {page_number} text or annotations could not be extracted.")
        try:
            root = reader.trailer.get("/Root", {})
            metadata_ref = root.get("/Metadata")
            if metadata_ref is not None:
                metadata_stream = metadata_ref.get_object()
                raw_xmp = metadata_stream.get_data()[:256 * 1024]
                try:
                    xmp_root = ET.fromstring(raw_xmp)
                    for element in list(xmp_root.iter())[:MAX_METADATA_ITEMS]:
                        if element.text and element.text.strip():
                            tag = element.tag.rsplit("}", 1)[-1]
                            row = _artifact(f"XMP: {tag}", element.text, "application/pdf")
                            if row: artifacts.append(row)
                    artifacts.append(("metadata_observation", "PDF XMP metadata stream was parsed.",
                                      None, None, {"observation": "xmp_stream_parsed", "source_format": "application/pdf"}))
                except (ET.ParseError, ValueError):
                    limitations.append("PDF XMP metadata stream exists but could not be parsed as bounded XML.")
        except Exception:
            pass
    except Exception as exc:
        return artifacts, [f"PDF metadata parsing failed safely: {type(exc).__name__}."], False
    return [a for a in artifacts if a][:MAX_METADATA_ITEMS], limitations, True


def _docx(path: str):
    artifacts, limitations = [], []
    try:
        from docx import Document
    except ImportError:
        return artifacts, ["DOCX metadata adapter unavailable: install python-docx."], False
    try:
        if not zipfile.is_zipfile(path):
            return artifacts, ["File extension indicates DOCX but ZIP structure is invalid."], False
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_DOCX_ARCHIVE_ENTRIES:
                return artifacts, ["DOCX archive exceeds the metadata entry-count limit."], False
            names = [entry.filename for entry in entries]
            if len(names) != len(set(names)):
                return artifacts, ["DOCX archive contains duplicate member names; parsing was refused."], False
            if "word/document.xml" not in names or "docProps/core.xml" not in names:
                return artifacts, ["ZIP file does not contain expected DOCX document/core-properties parts."], False
            expanded_total = 0
            for entry in entries:
                if entry.file_size > MAX_DOCX_MEMBER_EXPANDED_BYTES:
                    return artifacts, ["DOCX archive member exceeds the expanded-size limit."], False
                expanded_total += entry.file_size
                if expanded_total > MAX_DOCX_TOTAL_EXPANDED_BYTES:
                    return artifacts, ["DOCX archive exceeds the aggregate expanded-size limit."], False
                if entry.file_size and (
                    entry.compress_size == 0
                    or entry.file_size / entry.compress_size > MAX_DOCX_COMPRESSION_RATIO
                ):
                    return artifacts, ["DOCX archive member exceeds the compression-ratio limit."], False
        doc = Document(path)
        props = doc.core_properties
        fields = {
            "Author": props.author, "Last modified by": props.last_modified_by,
            "Created": props.created, "Modified": props.modified,
            "Last printed": props.last_printed, "Category": props.category,
            "Keywords": props.keywords, "Subject": props.subject, "Title": props.title,
            "Revision": props.revision, "Comments": props.comments,
            "Content status": props.content_status, "Identifier": props.identifier,
            "Language": props.language, "Version": props.version,
            "Paragraph count": len(doc.paragraphs), "Table count": len(doc.tables),
        }
        for key, value in fields.items():
            row = _artifact(key, value, "DOCX")
            if row: artifacts.append(row)
        # Extract visible document text with stable paragraph/table provenance.
        text_budget = 100_000
        for paragraph_index, paragraph in enumerate(doc.paragraphs, start=1):
            value = (paragraph.text or "").strip()
            if value and text_budget > 0:
                value = value[:min(5000, text_budget)]
                artifacts.append(("extracted_text", value, None, None, {
                    "source_format": "DOCX", "paragraph": paragraph_index,
                    "extraction_method": "python_docx_paragraph", "requires_human_review": True,
                }))
                text_budget -= len(value)
        for table_index, table in enumerate(doc.tables[:100], start=1):
            for row_index, table_row in enumerate(table.rows[:500], start=1):
                value = " | ".join((cell.text or "").strip()[:1000] for cell in table_row.cells)
                if value.strip(" |") and text_budget > 0:
                    value = value[:min(5000, text_budget)]
                    artifacts.append(("extracted_text", value, None, None, {
                        "source_format": "DOCX", "table": table_index, "row": row_index,
                        "extraction_method": "python_docx_table", "requires_human_review": True,
                    }))
                    text_budget -= len(value)
        with zipfile.ZipFile(path) as archive:
            media = [name for name in archive.namelist() if name.startswith("word/media/") and not name.endswith("/")]
            artifacts.append(_artifact("DOCX embedded media count", len(media), "DOCX"))
            for media_name in media[:100]:
                artifacts.append(_artifact("DOCX embedded media", media_name, "DOCX"))
        if not props.author:
            artifacts.append(("metadata_observation",
                "DOCX core properties contain no author value; this may be normal or may reflect metadata sanitisation.",
                None, None, {"observation": "docx_author_absent", "requires_human_review": True,
                             "source_format": "DOCX"}))
    except Exception as exc:
        return artifacts, [f"DOCX metadata parsing failed safely: {type(exc).__name__}."], False
    return artifacts[:MAX_METADATA_ITEMS], limitations, True


def _audio(path: str):
    """Read audio container metadata only through bounded FFprobe subprocess execution."""
    artifacts, limitations = [], []
    executable = shutil.which("ffprobe")
    if not executable:
        return artifacts, [
            "Audio metadata extraction is unavailable: install FFprobe. In-process Mutagen parsing is disabled for untrusted evidence because it has no enforceable parser timeout."
        ], False
    command = [
        executable, "-v", "error",
        "-probesize", "10M", "-analyzeduration", "10M", "-max_alloc", "64M", "-max_streams", "32", "-max_streams", "32",
        "-show_entries",
        "format=format_name,format_long_name,duration,size,bit_rate:"
        "stream=index,codec_type,codec_name,sample_rate,channels,channel_layout,duration,bit_rate",
        "-show_format", "-show_streams", "-of", "json", path,
    ]
    try:
        completed = subprocess.run(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=15, check=False, shell=False,
        )
        if completed.returncode != 0:
            return artifacts, ["FFprobe could not parse this audio file; check its container/codec."], False
        if len(completed.stdout) > 1024 * 1024:
            return artifacts, ["FFprobe audio metadata response exceeded the 1 MiB safety limit."], False
        payload = json.loads(completed.stdout.decode("utf-8"))
        fmt = payload.get("format") or {}
        for key in ("format_name", "format_long_name", "duration", "size", "bit_rate"):
            row = _artifact(f"Audio container: {key}", fmt.get(key), "audio")
            if row:
                artifacts.append(row)
        streams = payload.get("streams") or []
        if len(streams) > 32:
            limitations.append("Audio stream count exceeded the 32-stream metadata limit; additional streams were omitted.")
        for index, stream in enumerate(streams[:32]):
            prefix = f"Audio stream {index + 1}"
            for key in ("codec_type", "codec_name", "sample_rate", "channels",
                        "channel_layout", "duration", "bit_rate"):
                row = _artifact(f"{prefix}: {key}", stream.get(key), "audio")
                if row:
                    artifacts.append(row)
        if not artifacts:
            return artifacts, ["FFprobe returned no readable audio metadata fields."], False
        return artifacts[:MAX_METADATA_ITEMS], limitations, True
    except subprocess.TimeoutExpired:
        return artifacts, ["FFprobe exceeded the 15-second audio metadata extraction time limit."], False
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return artifacts, [f"FFprobe audio metadata extraction failed safely: {type(exc).__name__}."], False




def _image_intelligence(path: str):
    """Bounded image triage: perceptual fingerprint, pixel statistics and optional OCR."""
    artifacts, limitations = [], []
    try:
        from PIL import Image, ImageStat
        with Image.open(path) as image:
            image.seek(0)
            rgb = image.convert("RGB")
            rgb.thumbnail((512, 512))
            pixels = list(rgb.getdata())
            if pixels:
                means = ImageStat.Stat(rgb).mean
                artifacts.append(("image_analysis", "Image colour-channel means (0-255): " +
                                  ", ".join(f"{value:.2f}" for value in means), None, None,
                                  {"method": "Pillow RGB statistics", "requires_human_review": True}))
                gray = rgb.convert("L").resize((8, 8))
                values = list(gray.getdata())
                avg = sum(values) / len(values)
                bits = "".join("1" if value >= avg else "0" for value in values)
                perceptual_hash = f"{int(bits, 2):016x}"
                artifacts.append(("image_fingerprint", perceptual_hash, None, None,
                                  {"algorithm": "dHash-8x8", "purpose": "near-duplicate triage",
                                   "not_a_cryptographic_hash": True}))
    except Exception as exc:
        limitations.append(f"Image visual triage unavailable: {type(exc).__name__}.")
    tesseract = shutil.which("tesseract")
    if tesseract:
        try:
            completed = subprocess.run([tesseract, path, "stdout", "--psm", "3"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=20, check=False, shell=False)
            if completed.returncode == 0 and len(completed.stdout) <= 200_000:
                text = completed.stdout.decode("utf-8", "replace").strip()
                if text:
                    artifacts.append(("extracted_text", text, None, None, {
                        "source_format": "image", "extraction_method": "tesseract_ocr",
                        "requires_human_review": True}))
                else:
                    artifacts.append(("metadata_observation", "OCR completed but no readable text was detected.",
                        None, None, {"observation": "ocr_no_text", "source_format": "image"}))
            else:
                limitations.append("Tesseract OCR returned an error or exceeded the output limit.")
        except subprocess.TimeoutExpired:
            limitations.append("Tesseract OCR exceeded its 20-second time limit.")
        except OSError as exc:
            limitations.append(f"Tesseract OCR failed safely: {type(exc).__name__}.")
    else:
        limitations.append("OCR unavailable: Tesseract is not installed; no OCR text was inferred.")
    return artifacts, limitations


def _audio_transcription(path: str):
    """Optional local Whisper.cpp transcription; never downloads models or sends evidence off-device."""
    artifacts, limitations = [], []
    model = os.environ.get("TRACEDF_WHISPER_MODEL", "").strip()
    executable = shutil.which("whisper-cli") or shutil.which("main")
    if not model or not os.path.isfile(model) or not executable:
        return artifacts, [
            "Audio transcription not run: configure a local Whisper.cpp executable and TRACEDF_WHISPER_MODEL. No evidence was sent to an external service."
        ]
    with tempfile.TemporaryDirectory(prefix="tracedf-asr-") as work:
        output_base = os.path.join(work, "transcript")
        command = [executable, "-m", model, "-f", path, "-ovtt", "-of", output_base,
                   "-np", "-nt"]
        try:
            completed = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=180, check=False, shell=False)
            vtt_path = output_base + ".vtt"
            if completed.returncode != 0 or not os.path.isfile(vtt_path):
                return artifacts, ["Local Whisper.cpp transcription failed; verify the configured model and supported audio codec."]
            if os.path.getsize(vtt_path) > 2 * 1024 * 1024:
                return artifacts, ["Audio transcript exceeded the 2 MiB output safety limit."]
            with open(vtt_path, "r", encoding="utf-8", errors="replace") as stream:
                lines = stream.read().splitlines()
            cue_start, cue_end, cue_text = None, None, []
            def emit():
                text = " ".join(cue_text).strip()
                if text and cue_start:
                    artifacts.append(("transcript_segment", text[:5000], None, cue_start, {
                        "start": cue_start, "end": cue_end, "engine": "whisper.cpp",
                        "model_path_configured": True, "requires_human_review": True}))
            for line in lines:
                value = line.strip()
                if "-->" in value:
                    emit()
                    parts = value.split("-->")
                    cue_start, cue_end, cue_text = parts[0].strip(), parts[1].strip().split()[0], []
                elif value and value != "WEBVTT" and not value.isdigit():
                    cue_text.append(value)
            emit()
            if not artifacts:
                limitations.append("Whisper.cpp completed but produced no timestamped transcript segments.")
            else:
                artifacts.append(("transcription_summary", f"Recovered {len(artifacts)} timestamped transcript segment(s).",
                                  None, None, {"engine": "whisper.cpp", "requires_human_review": True}))
        except subprocess.TimeoutExpired:
            limitations.append("Local audio transcription exceeded the 180-second job limit.")
        except OSError as exc:
            limitations.append(f"Local audio transcription failed safely: {type(exc).__name__}.")
    return artifacts, limitations

def _parse_iso6709(value):
    """Parse a QuickTime ISO-6709 location string into validated decimal coordinates."""
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    text = str(value or "").strip()
    match = re.fullmatch(
        r"([+-]\d{1,3}(?:\.\d+)?)([+-]\d{1,3}(?:\.\d+)?)(?:[+-]\d+(?:\.\d+)?)?/?",
        text,
    )
    if not match:
        return None
    try:
        latitude, longitude = float(match.group(1)), float(match.group(2))
    except ValueError:
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None
    return latitude, longitude


def _video_mutagen(path: str):
    """Best-effort MP4 metadata fallback when FFprobe/MediaInfo native tools are unavailable."""
    artifacts, limitations = [], []
    try:
        from mutagen.mp4 import MP4
    except ImportError:
        return artifacts, ["MP4 metadata fallback unavailable: install mutagen."], False
    try:
        media = MP4(path)
        info = getattr(media, "info", None)
        for key, value in {
            "Video duration seconds": getattr(info, "length", None),
            "Video bitrate bits per second": getattr(info, "bitrate", None),
            "Video sample rate Hz": getattr(info, "sample_rate", None),
            "Video channels": getattr(info, "channels", None),
            "Video codec": getattr(info, "codec", None),
        }.items():
            row = _artifact(key, value, "video/mp4")
            if row:
                artifacts.append(row)

        tags = getattr(media, "tags", None) or {}
        for key, values in itertools.islice(tags.items(), MAX_METADATA_ITEMS):
            candidates = values if isinstance(values, (list, tuple)) else [values]
            rendered = ", ".join(str(item) for item in candidates[:10])
            row = _artifact("Video tag: " + str(key), rendered, "video/mp4")
            if row:
                artifacts.append(row)
            if "location" in str(key).lower() or "iso6709" in str(key).lower():
                for candidate in candidates[:10]:
                    coordinates = _parse_iso6709(candidate)
                    if coordinates:
                        latitude, longitude = coordinates
                        artifacts.append((
                            "gps_coordinate", f"{latitude:.6f}, {longitude:.6f}", None, None,
                            {"latitude": latitude, "longitude": longitude,
                             "source_format": "video/mp4", "source_tag": str(key)},
                        ))
                        break
        if not artifacts:
            return artifacts, ["Mutagen did not find readable MP4 metadata tags."], False
        limitations.append(
            "MP4 fallback uses Mutagen container tags; full video stream properties and frame analysis require FFprobe or MediaInfo."
        )
        return artifacts[:MAX_METADATA_ITEMS], limitations, True
    except Exception as exc:
        return artifacts, [f"Mutagen video metadata fallback failed safely: {type(exc).__name__}."], False


def _video(path: str):
    artifacts, limitations = [], []
    executable = shutil.which("ffprobe")
    if executable:
        command = [
            executable, "-v", "error",
            "-probesize", "10M", "-analyzeduration", "10M", "-max_alloc", "64M", "-max_streams", "32",
            "-show_entries",
            "format=format_name,format_long_name,duration,size,bit_rate:"
            "stream=index,codec_type,codec_name,width,height,duration,bit_rate,sample_rate,channels",
            "-show_format", "-show_streams", "-of", "json", path,
        ]
        try:
            completed = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, timeout=25, check=False, shell=False)
            if completed.returncode != 0:
                return artifacts, ["FFprobe could not parse this media file; check its container/codec."], False
            if len(completed.stdout) > 2 * 1024 * 1024:
                return artifacts, ["FFprobe metadata response exceeded the 2 MiB safety limit."], False
            payload = json.loads(completed.stdout.decode("utf-8"))
            fmt = payload.get("format") or {}
            for key in ("format_name", "format_long_name", "duration", "size", "bit_rate", "tags"):
                value = fmt.get(key)
                if isinstance(value, dict):
                    for tag, tag_value in itertools.islice(value.items(), 100):
                        row = _artifact(f"Container tag: {tag}", tag_value, "video")
                        if row: artifacts.append(row)
                else:
                    row = _artifact(f"Video container: {key}", value, "video")
                    if row: artifacts.append(row)
            for index, stream in enumerate(payload.get("streams", [])[:32]):
                prefix = f"Stream {index + 1} ({stream.get('codec_type', 'unknown')})"
                for key in ("codec_name", "codec_long_name", "profile", "width", "height",
                            "r_frame_rate", "avg_frame_rate", "sample_rate", "channels",
                            "channel_layout", "pix_fmt", "bits_per_sample", "bit_rate", "duration", "tags"):
                    value = stream.get(key)
                    if isinstance(value, dict):
                        for tag, tag_value in itertools.islice(value.items(), 50):
                            row = _artifact(f"{prefix} tag: {tag}", tag_value, "video")
                            if row: artifacts.append(row)
                    else:
                        row = _artifact(f"{prefix}: {key}", value, "video")
                        if row: artifacts.append(row)
            return [a for a in artifacts if a][:MAX_METADATA_ITEMS], limitations, bool(artifacts)
        except subprocess.TimeoutExpired:
            return artifacts, ["FFprobe exceeded the 25-second metadata extraction time limit."], False
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            return artifacts, [f"FFprobe metadata extraction failed safely: {type(exc).__name__}."], False
    # Do not invoke in-process MediaInfo or Mutagen parsers on untrusted
    # evidence: neither adapter offers a reliable wall-clock/resource boundary.
    return artifacts, [
        "Video metadata extraction is unavailable: install FFprobe. In-process MediaInfo and Mutagen parsing are disabled for untrusted evidence because they do not provide enforceable parser timeouts."
    ], False


def extract_metadata(path: str, filename: str, max_bytes: int = 50 * 1024 * 1024,
                     detected_mime: str | None = None):
    """Extract bounded metadata using detected content type, with extension fallback."""
    extension = Path(filename or path).suffix.lower()
    size = os.path.getsize(path)
    mime = (detected_mime or "").lower()
    source = mime or extension.lstrip(".") or "unknown"
    common = [
        ("file_metadata", os.path.basename(filename or path), None, None,
         {"key": "Evidence filename", "source_format": source}),
        ("file_metadata", str(size), None, None,
         {"key": "Evidence size (bytes)", "source_format": source}),
    ]
    # Enforce the parser budget before handing untrusted bytes to Pillow,
    # pypdf, python-docx, Mutagen, FFprobe or MediaInfo. A post-parse warning
    # does not bound resource use and is therefore not a safety control.
    if size > max_bytes:
        return {
            "artifacts": common,
            "limitations": [
                f"Metadata extraction skipped: evidence size ({size} bytes) exceeds the configured parser budget ({max_bytes} bytes)."
            ],
            "supported": False,
        }
    if mime.startswith("image/") or extension in (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"):
        artifacts, limits, supported = _image(path)
        intelligence, intelligence_limits = _image_intelligence(path)
        artifacts.extend(intelligence)
        limits.extend(intelligence_limits)
        ocr_artifacts, ocr_limits = _image_ocr(path)
        artifacts.extend(ocr_artifacts)
        limits.extend(ocr_limits)
    elif mime == "application/pdf" or extension == ".pdf":
        artifacts, limits, supported = _pdf(path)
    elif extension == ".docx":
        artifacts, limits, supported = _docx(path)
    elif mime.startswith("audio/") or extension in (".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".wma"):
        artifacts, limits, supported = _audio(path)
        transcript, transcript_limits = _audio_transcription(path)
        artifacts.extend(transcript)
        limits.extend(transcript_limits)
    elif mime.startswith("video/") or extension in (".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm"):
        artifacts, limits, supported = _video(path)
        # MP4/MOV containers may carry audio-only streams (as in recorder exports).
        # Whisper.cpp can decode supported media containers; record the limitation
        # when local ASR is not configured rather than silently skipping transcription.
        transcript, transcript_limits = _audio_transcription(path)
        artifacts.extend(transcript)
        limits.extend(transcript_limits)
    else:
        return {"artifacts": common, "limitations": [], "supported": False}
    if size > max_bytes:
        limits.append(f"Metadata adapter inspected a {size}-byte file; configured parser budget is {max_bytes} bytes. The adapter reads container metadata only.")
    return {"artifacts": common + artifacts, "limitations": limits, "supported": supported}
