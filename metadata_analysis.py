"""Conservative, explainable metadata anomaly triage.

These checks identify gaps and inconsistencies for human review. They do not
prove tampering, identity, intent, or the authenticity of a source file.
"""
from __future__ import annotations

from datetime import datetime

EDITING_SOFTWARE = (
    "photoshop", "gimp", "lightroom", "affinity", "pixelmator",
    "paint.net", "darktable", "snapseed", "canva",
)

DATE_FORMATS = (
    "%Y:%m:%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d",
    "D:%Y%m%d%H%M%S",
)


def _parse_date(value: str):
    """Parse common metadata dates without silently discarding timezone offsets."""
    value = str(value or "").replace("'", "").strip()
    if not value:
        return None
    iso_value = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    try:
        return datetime.fromisoformat(iso_value)
    except ValueError:
        pass
    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(value, date_format)
        except ValueError:
            continue
    return None


def analyse_metadata(artifacts, filename: str, mime: str):
    """Return source-linked triage artifacts derived only from extracted metadata."""
    values = {}
    for kind, value, _line_no, _timestamp, data in artifacts:
        if kind == "file_metadata" and isinstance(data, dict):
            key = data.get("key")
            if isinstance(key, str) and key:
                values[key] = str(value)
        elif kind == "metadata_observation" and isinstance(data, dict):
            values.setdefault("_observations", []).append(data)

    findings = []
    score = 0

    def add(code, title, detail, severity, points, basis, caveat):
        nonlocal score
        score += points
        findings.append((
            "forensic_indicator",
            title,
            None,
            None,
            {
                "indicator_id": code,
                "severity": severity,
                "triage_points": points,
                "basis": basis,
                "detail": detail,
                "caveat": caveat,
                "source_file": filename,
                "requires_human_review": True,
            },
        ))

    lower_keys = {key.lower(): value for key, value in values.items()}
    is_image = mime.lower().startswith("image/")
    is_pdf = mime.lower() == "application/pdf"
    is_docx = filename.lower().endswith(".docx")

    if is_image:
        exif_absent = any(
            item.get("observation") == "exif_absent"
            for item in values.get("_observations", [])
        )
        if exif_absent:
            add(
                "IMAGE_EXIF_ABSENT",
                "Image contains no readable EXIF metadata",
                "The metadata adapter did not find an EXIF directory in this image.",
                "low",
                5,
                ["EXIF directory absence"],
                "Screenshots, messaging apps, social platforms, exports and privacy settings commonly remove EXIF. This alone does not indicate deliberate sanitisation.",
            )

        has_camera = bool(lower_keys.get("make") or lower_keys.get("model"))
        has_capture_context = any(
            key in lower_keys for key in ("datetime", "datetimeoriginal", "datetime digitized".replace(" ", ""))
        )
        has_exif_values = bool(values) and not exif_absent
        if has_exif_values and not has_camera and has_capture_context:
            add(
                "IMAGE_CAMERA_FIELDS_ABSENT",
                "Image has capture timestamps but no camera make/model",
                "Capture-related timestamp metadata exists while camera identification fields were not observed.",
                "low",
                5,
                ["Capture timestamp present", "Camera Make/Model absent"],
                "Some devices and editing/export workflows omit camera identification. Verify against an original image or device record.",
            )

        has_gps_ref = "gpslatituderef" in lower_keys or "gpslongituderef" in lower_keys
        has_gps = any(kind == "gps_coordinate" for kind, *_rest in artifacts)
        if has_gps_ref and not has_gps:
            add(
                "IMAGE_GPS_PARTIAL",
                "GPS reference tags exist without a normalised coordinate",
                "GPS direction/reference metadata was present but a valid latitude/longitude pair was not extracted.",
                "moderate",
                15,
                ["GPS latitude/longitude reference tags", "No gps_coordinate artifact"],
                "Partial or malformed GPS metadata can result from truncated files or parser limitations. It is not proof of GPS wiping.",
            )

        software = lower_keys.get("software", "")
        matched = next((tool for tool in EDITING_SOFTWARE if tool in software.lower()), None)
        if matched:
            add(
                "IMAGE_EDITING_SOFTWARE",
                "Image metadata names an editing application",
                f"The Software metadata field contains an application name matching '{matched}'.",
                "info",
                0,
                ["Software metadata field"],
                "An editing application may be part of a normal workflow. Its presence does not prove manipulation of image content.",
            )

    if is_pdf:
        authoring_fields = ("author", "creator", "producer")
        if not any(lower_keys.get(key) for key in authoring_fields):
            add(
                "PDF_AUTHORING_FIELDS_ABSENT",
                "PDF authoring fields were not observed",
                "Author, Creator and Producer metadata fields are all empty or absent.",
                "low",
                5,
                ["PDF Info dictionary fields"],
                "PDF generators and sanitisation tools differ; many legitimate PDFs commonly omit these fields. Missing authoring metadata is not proof of tampering.",
            )
        date_fields = ("creation date", "modified date")
        if not any(lower_keys.get(key) for key in date_fields):
            add(
                "PDF_DATES_ABSENT",
                "PDF creation/modification dates were not observed",
                "Neither Creation Date nor Modified Date was extracted from the PDF Info dictionary.",
                "low",
                5,
                ["PDF Info dictionary date fields"],
                "Metadata dates are optional and may be removed by ordinary export or privacy settings.",
            )

    if is_docx and not lower_keys.get("author"):
        add(
            "DOCX_AUTHOR_ABSENT",
            "DOCX core properties have no author value",
            "The document core properties did not provide an Author value.",
            "low",
            5,
            ["DOCX core_properties.author"],
            "Blank authors are common in templates, shared documents and privacy-sanitised files.",
        )

    created = lower_keys.get("creation date") or lower_keys.get("created")
    modified = lower_keys.get("modified date") or lower_keys.get("modified")
    created_dt, modified_dt = _parse_date(created), _parse_date(modified)
    comparable_timestamps = bool(created_dt and modified_dt) and (
        (created_dt.tzinfo is None and modified_dt.tzinfo is None)
        or (created_dt.tzinfo is not None and modified_dt.tzinfo is not None)
    )
    if comparable_timestamps and created_dt.tzinfo is not None:
        from datetime import timezone
        created_dt = created_dt.astimezone(timezone.utc)
        modified_dt = modified_dt.astimezone(timezone.utc)
    if comparable_timestamps and modified_dt < created_dt:
        add(
            "TIMESTAMP_ORDER_INCONSISTENT",
            "Document modification timestamp precedes its creation timestamp",
            f"Parsed Modified value ({modified}) is earlier than Created value ({created}).",
            "moderate",
            15,
            ["Creation Date/Created", "Modified Date/Modified"],
            "Metadata clocks, timezone handling, copying, conversion and parser interpretation can produce apparent ordering differences. Verify original raw values and timezones.",
        )

    score = min(score, 100)
    level = "low" if score <= 20 else "moderate" if score <= 50 else "high"
    summary = (
        f"Metadata triage score {score}/100 ({level.upper()}); "
        f"{len(findings)} review indicator(s)."
    )
    assessment = (
        "metadata_risk_assessment",
        summary,
        None,
        None,
        {
            "score": score,
            "level": level,
            "indicator_count": len(findings),
            "method": "conservative_metadata_heuristics",
            "source_file": filename,
            "requires_human_review": True,
            "limitations": [
                "This is a triage score, not a probability of tampering or a finding of fact.",
                "Missing metadata is common in legitimate screenshots, exports, messaging and privacy workflows.",
                "Every indicator must be verified against original evidence and independent context.",
            ],
        },
    )
    return findings + [assessment]
