"""Conservative MetaSleuth-inspired forensic triage adapters.

Read-only checks for file-signature mismatches and metadata anomalies. Findings
are leads for examiner review, never proof of tampering or attribution.
"""
from __future__ import annotations

import os
from pathlib import Path

SIGNATURES = (
    (b"\\xff\\xd8\\xff", "JPEG", {".jpg", ".jpeg"}),
    (b"\\x89PNG\\r\\n\\x1a\\n", "PNG", {".png"}),
    (b"GIF87a", "GIF", {".gif"}),
    (b"GIF89a", "GIF", {".gif"}),
    (b"%PDF-", "PDF", {".pdf"}),
    (b"PK\\x03\\x04", "ZIP container", {".zip", ".docx", ".xlsx", ".pptx", ".odt"}),
    (b"II*\\x00", "TIFF", {".tif", ".tiff"}),
    (b"MM\\x00*", "TIFF", {".tif", ".tiff"}),
    (b"BM", "BMP", {".bmp"}),
    (b"ID3", "MP3", {".mp3"}),
    (b"fLaC", "FLAC", {".flac"}),
    (b"\\x7fELF", "ELF executable", {".elf", ".so"}),
    (b"MZ", "Windows PE executable", {".exe", ".dll", ".sys"}),
    (b"Rar!\\x1a\\x07", "RAR archive", {".rar"}),
    (b"7z\\xbc\\xaf\\x27\\x1c", "7-Zip archive", {".7z"}),
)

def analyse_file(path: str, filename: str, metadata_artifacts: list, mime: str):
    """Return explainable MetaSleuth-style indicators from bounded local evidence."""
    findings = []
    suffix = Path(filename or path).suffix.lower()
    try:
        with open(path, "rb") as stream:
            header = stream.read(64)
        matched = next(((label, exts) for magic, label, exts in SIGNATURES
                        if header.startswith(magic)), None)
        if matched:
            label, expected = matched
            if suffix and suffix not in expected:
                findings.append(("forensic_indicator",
                    f"File extension/signature mismatch: {suffix} vs {label}",
                    None, None, {
                        "indicator_id": "FILE_SIGNATURE_EXTENSION_MISMATCH",
                        "severity": "high" if label.endswith("executable") else "moderate",
                        "basis": [f"Header signature identifies {label}", f"Filename extension is {suffix}"],
                        "detail": "The file's content signature does not match its filename extension.",
                        "recommendation": "Preserve the original, do not execute it, and verify the source and expected format.",
                        "source_file": filename, "requires_human_review": True,
                        "signature_hex": header[:16].hex(" ").upper(),
                        "detected_format": label,
                    }))
            elif label.endswith("executable") and suffix not in expected:
                findings.append(("forensic_indicator", f"Executable signature in {suffix or 'extensionless'} evidence",
                    None, None, {"indicator_id":"EXECUTABLE_SIGNATURE", "severity":"high",
                    "basis":[f"Header signature identifies {label}"], "source_file":filename,
                    "detail":"Executable content was identified from its file header. Do not execute evidence.",
                    "requires_human_review":True}))
        values = {}
        observations = []
        for row in metadata_artifacts:
            if len(row) < 5: continue
            kind, value, _line, _ts, data = row
            if kind == "file_metadata" and isinstance(data, dict):
                values[str(data.get("key", "")).lower()] = str(value).strip()
            elif kind == "metadata_observation" and isinstance(data, dict):
                observations.append(data.get("observation"))
        is_image = (mime or "").startswith("image/")
        if is_image and "exif_absent" in observations:
            findings.append(("forensic_indicator", "Image has no readable EXIF directory", None, None, {
                "indicator_id":"IMAGE_METADATA_ABSENCE_REVIEW", "severity":"low",
                "basis":["Image parser did not observe an EXIF directory"],
                "detail":"This is a metadata-availability observation, not a conclusion that metadata was wiped.",
                "caveat":"Screenshots, messaging platforms, exports and privacy settings commonly remove EXIF.",
                "recommendation":"Compare with the original device/file and independent acquisition records.",
                "source_file":filename, "requires_human_review":True}))
        if mime == "application/pdf":
            if not any(values.get(k) for k in ("author","creator","producer")):
                findings.append(("forensic_indicator","PDF authoring metadata fields absent",None,None,{
                    "indicator_id":"PDF_AUTHORING_METADATA_ABSENT","severity":"low",
                    "basis":["Author, Creator and Producer fields absent or blank"],
                    "detail":"The examined Info metadata did not expose these authoring fields.",
                    "caveat":"PDF producers differ; legitimate PDFs may omit these optional fields.",
                    "source_file":filename,"requires_human_review":True}))
        if suffix == ".docx" and not values.get("author"):
            findings.append(("forensic_indicator","DOCX author property absent",None,None,{
                "indicator_id":"DOCX_AUTHOR_METADATA_ABSENT","severity":"low",
                "basis":["DOCX core-properties author field absent or blank"],
                "caveat":"Templates, shared documents and privacy sanitisation commonly omit author properties.",
                "source_file":filename,"requires_human_review":True}))
        created = values.get("creation date") or values.get("created") or values.get("datetimeoriginal")
        modified = values.get("modified date") or values.get("modified") or values.get("datetimedigitized")
        if created and modified:
            from .metadata_analysis import _parse_date
            c, m = _parse_date(created), _parse_date(modified)
            if c and m and m < c:
                findings.append(("forensic_indicator","Metadata modification time precedes creation time",None,None,{
                    "indicator_id":"METADATA_TIMESTAMP_ORDER","severity":"moderate",
                    "basis":[f"Creation value: {created}",f"Modified value: {modified}"],
                    "detail":"Parsed metadata values are out of chronological order.",
                    "caveat":"Timezone, device-clock and parser differences can produce apparent inconsistencies.",
                    "source_file":filename,"requires_human_review":True}))
    except OSError as exc:
        return [("forensic_limitation", "MetaSleuth triage could not read the evidence header.", None, None,
                 {"reason":type(exc).__name__,"source_file":filename})]
    score = min(100, sum({"high":30,"moderate":15,"low":5}.get(row[4].get("severity"),0) for row in findings))
    summary = ("MetaSleuth triage: " + str(len(findings)) + " review indicator(s), score " +
               str(score) + "/100. This is a heuristic triage score, not a probability.")
    findings.append(("metasleuth_assessment", summary, None, None, {
        "score":score, "indicator_count":len(findings),
        "level":"high" if score>=50 else "moderate" if score>=20 else "low",
        "method":"bounded_signature_and_metadata_heuristics",
        "source_file":filename, "requires_human_review":True,
        "limitations":["Missing metadata is not proof of deliberate removal.",
                       "File signatures can be incomplete or ambiguous for container formats.",
                       "Verify all indicators against original evidence and independent context."]
    }))
    return findings
