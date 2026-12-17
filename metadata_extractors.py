"""Bounded, read-only metadata adapters for common digital evidence formats.

The adapters inspect metadata only. They never rewrite evidence, extract archive
members to disk, execute embedded content, or transmit evidence to external services.
"""
from __future__ import annotations

import json
import itertools
import os
import re
import shutil
import subprocess
import zipfile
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
                               ("Image frames", frame_count)):
                row = _artifact(key, value, source)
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
        try:
            root = reader.trailer.get("/Root", {})
            if root.get("/Metadata") is not None:
                artifacts.append(("metadata_observation", "PDF contains an XMP metadata stream; raw XML is not expanded by this adapter.",
                                  None, None, {"observation": "xmp_stream_present", "source_format": "application/pdf"}))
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
        "-probesize", "10M", "-analyzeduration", "10M", "-max_alloc", "64M",
        "-show_entries",
        "format=format_name,format_long_name,duration,size,bit_rate:"
        "stream=index,codec_type,codec_name,sample_rate,channels,channel_layout,duration,bit_rate",
        "-show_format", "-show_streams", "-of", "json", path,
    ]
    try:
        completed = subprocess.run(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=15, check=False, shell=False,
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
            "-probesize", "10M", "-analyzeduration", "10M", "-max_alloc", "64M",
            "-show_entries",
            "format=format_name,format_long_name,duration,size,bit_rate:"
            "stream=index,codec_type,codec_name,width,height,duration,bit_rate,sample_rate,channels",
            "-show_format", "-show_streams", "-of", "json", path,
        ]
        try:
            completed = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, timeout=25, check=False, shell=False)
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
    # pymediainfo's in-process native parser does not expose a reliable
    # wall-clock timeout. Do not invoke it on untrusted evidence in the API
    # process; FFprobe is used above with explicit resource/time limits.
    limitations.append(
        "MediaInfo in-process parsing is disabled because its native adapter does not provide a reliable timeout; use bounded FFprobe or the Mutagen MP4 fallback."
    )

    fallback_artifacts, fallback_limitations, fallback_supported = _video_mutagen(path)
    if fallback_supported:
        return fallback_artifacts, limitations + fallback_limitations, True
    return fallback_artifacts, limitations + fallback_limitations + [
        "Install FFprobe (recommended) or the MediaInfo native library for full video stream metadata."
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
    elif mime == "application/pdf" or extension == ".pdf":
        artifacts, limits, supported = _pdf(path)
    elif extension == ".docx":
        artifacts, limits, supported = _docx(path)
    elif mime.startswith("audio/") or extension in (".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".wma"):
        artifacts, limits, supported = _audio(path)
    elif mime.startswith("video/") or extension in (".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm"):
        artifacts, limits, supported = _video(path)
    else:
        return {"artifacts": common, "limitations": [], "supported": False}
    if size > max_bytes:
        limits.append(f"Metadata adapter inspected a {size}-byte file; configured parser budget is {max_bytes} bytes. The adapter reads container metadata only.")
    return {"artifacts": common + artifacts, "limitations": limits, "supported": supported}
