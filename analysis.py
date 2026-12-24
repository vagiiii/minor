"""P1 reconstruction: timeline, cross-evidence correlation, relationship graph.
Everything is derived from stored artifacts of each evidence item's latest completed run,
and every result carries evidence references and the run that produced it."""
import ipaddress
import json
import math
from collections import defaultdict
from urllib.parse import urlsplit, urlunsplit

from flask import Blueprint, g, jsonify, request

from .auth import has_case_access, require_role
from .cases import get_case
from .db import get_db
from .util import err, now_iso, norm_ts, sha256_hex

bp = Blueprint("analysis", __name__, url_prefix="/api")


def latest_runs(db, case_id):
    """Only active evidence contributes to current analysis projections."""
    rows = db.execute(
        "SELECT r.run_id FROM processing_runs r JOIN evidence e ON e.evidence_id=r.evidence_id"
        " WHERE e.case_id=? AND e.deleted_at IS NULL AND r.status='completed' AND r.id=("
        "  SELECT MAX(id) FROM processing_runs WHERE evidence_id=r.evidence_id AND status='completed')",
        (case_id,))
    return [r["run_id"] for r in rows]


def _case_or_404(db):
    case_id = request.args.get("case_id", "")
    return (case_id, None) if get_case(db, case_id) else (case_id, err("case_id missing or unknown", 404))


def _bounded_page(default=100, maximum=200):
    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", str(default)))
    except (TypeError, ValueError):
        return None, err("page and per_page must be integers", 400)
    if page < 1 or per_page < 1 or per_page > maximum:
        return None, err(f"page must be positive and per_page must be between 1 and {maximum}", 400)
    return (page, per_page, (page - 1) * per_page), None


def _pagination(page, per_page, total):
    pages = (total + per_page - 1) // per_page
    return {"page": page, "per_page": per_page, "total": total, "pages": pages,
            "has_previous": page > 1, "has_next": page < pages}


@bp.get("/timeline")
@require_role()
def timeline():
    db = get_db()
    case_id, bad = _case_or_404(db)
    if bad:
        return bad
    page_args, bad_page = _bounded_page(default=100, maximum=200)
    if bad_page:
        return bad_page
    page, per_page, offset = page_args
    runs = latest_runs(db, case_id)
    if not runs:
        return jsonify({"case_id": case_id, "events": [], "count": 0, "timezone": "UTC",
                        "pagination": _pagination(page, per_page, 0)})
    sql = ("SELECT a.*, e.sha256, e.original_name FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id"
           " WHERE a.type='log_event' AND a.run_id IN (%s)" % ",".join("?" * len(runs)))
    count_sql = ("SELECT COUNT(*) FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id"
                 " WHERE a.type='log_event' AND a.run_id IN (%s)" % ",".join("?" * len(runs)))
    args = list(runs)
    try:
        if request.args.get("from"):
            sql, args = sql + " AND a.ts>=?", args + [norm_ts(request.args["from"])]
        if request.args.get("to"):
            sql, args = sql + " AND a.ts<=?", args + [norm_ts(request.args["to"])]
    except ValueError:
        return err("'from'/'to' must be ISO 8601 timestamps")
    if request.args.get("evidence_id"):
        sql, args = sql + " AND a.evidence_id=?", args + [request.args["evidence_id"]]
    filter_suffix = sql.split(" WHERE a.type='log_event' AND a.run_id IN (%s)" % ",".join("?" * len(runs)), 1)[1]
    total = db.execute(count_sql + filter_suffix, args).fetchone()[0]
    events = []
    for r in db.execute(sql + " ORDER BY a.ts, a.evidence_id, a.line_no LIMIT ? OFFSET ?", args + [per_page, offset]):
        data = json.loads(r["data_json"] or "{}")
        events.append({"timestamp": r["ts"], "description": r["value"], "evidence_ref": r["evidence_id"],
                       "source_file": r["original_name"], "line_no": r["line_no"], "run_id": r["run_id"],
                       "evidence_sha256": r["sha256"], "assumptions": {k: v for k, v in data.items() if k != "format"},
                       "format": data.get("format")})
    return jsonify({"case_id": case_id, "timezone": "UTC", "count": total, "events": events,
                    "pagination": _pagination(page, per_page, total)})


@bp.get("/timeline/analysis")
@require_role()
def timeline_analysis():
    """Surface timestamp assumptions and same-time divergent observations without asserting causation."""
    db = get_db()
    case_id, bad = _case_or_404(db)
    if bad:
        return bad
    runs = latest_runs(db, case_id)
    if not runs:
        return jsonify({
            "case_id": case_id, "event_count": 0, "assumption_count": 0,
            "timestamp_collisions": [], "limitations": [
                "Only parsed log events from each active evidence item's latest completed run are considered."
            ],
        })
    placeholders = ",".join("?" for _ in runs)
    rows = db.execute(
        "SELECT a.id, a.evidence_id, a.run_id, a.ts, a.value, a.line_no, a.data_json, "
        "e.original_name, e.sha256 FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id "
        f"WHERE a.type='log_event' AND a.run_id IN ({placeholders}) "
        "ORDER BY a.ts, a.evidence_id, a.line_no LIMIT 5001",
        runs,
    )
    by_timestamp = defaultdict(list)
    assumption_count = 0
    event_count = 0
    truncated = False
    for row in rows:
        if event_count >= 5000:
            truncated = True
            break
        data = json.loads(row["data_json"] or "{}")
        event_count += 1
        assumptions = {key: value for key, value in data.items()
                       if key in ("timezone_assumed", "year_assumed") and value is True}
        assumption_count += bool(assumptions)
        by_timestamp[row["ts"]].append({
            "artifact_id": row["id"], "evidence_id": row["evidence_id"],
            "run_id": row["run_id"], "timestamp": row["ts"],
            "description": row["value"], "line_no": row["line_no"],
            "source_file": row["original_name"], "evidence_sha256": row["sha256"],
            "timestamp_assumptions": assumptions, "format": data.get("format"),
        })
    collisions = []
    for timestamp, occurrences in sorted(by_timestamp.items()):
        evidence_refs = sorted({item["evidence_id"] for item in occurrences})
        descriptions = sorted({item["description"] for item in occurrences})
        if len(evidence_refs) < 2 or len(descriptions) < 2:
            continue
        collision_id = "TIME-" + sha256_hex(
            f"{case_id}|{timestamp}|{'|'.join(evidence_refs)}".encode()
        )[:10].upper()
        collisions.append({
            "event_id": collision_id, "timestamp": timestamp,
            "type": "same_timestamp_divergent_observations",
            "status": "requires_review", "confidence": None,
            "evidence_refs": evidence_refs, "occurrences": occurrences,
            "limitations": [
                "Different descriptions at the same normalized timestamp are a review lead, not proof of a clock conflict or causal relationship.",
                "Timestamp assumptions are retained per source; verify original records, timezone and clock accuracy.",
            ],
        })
    return jsonify({
        "case_id": case_id, "event_count": event_count,
        "assumption_count": int(assumption_count),
        "timestamp_collisions": collisions[:100],
        "truncated": truncated or len(collisions) > 100,
        "limits": {"events_scanned": 5000, "collisions_returned": 100},
        "limitations": [
            "Only log events from each active evidence item's latest completed run are considered.",
            "Timestamps are normalized to UTC by the parser; assumed timezone/year values are flagged, not silently treated as verified.",
            "No event is discarded or reordered in the underlying evidence; this endpoint is an investigative projection.",
        ],
    })


def normalize_indicator(kind, value):
    """Return a conservative comparison key; never guess malformed indicators."""
    raw = value.strip()
    try:
        if kind in ("ipv4", "ipv6"):
            address = ipaddress.ip_address(raw)
            if (kind == "ipv4" and address.version != 4) or (kind == "ipv6" and address.version != 6):
                return None
            return address.compressed
        if kind == "domain":
            host = raw.rstrip(".").encode("idna").decode("ascii").lower()
            labels = host.split(".")
            if not host or len(host) > 253 or any(
                not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
                or not all(ch.isalnum() or ch == "-" for ch in label)
                for label in labels
            ):
                return None
            return host
        if kind == "email":
            local, separator, domain = raw.rpartition("@")
            if not separator or not local or not domain:
                return None
            host = domain.rstrip(".").encode("idna").decode("ascii").lower()
            if not host or len(host) > 253 or any(not part for part in host.split(".")):
                return None
            # Preserve local-part case: RFC permits case-sensitive local parts.
            return f"{local}@{host}"
        if kind in ("md5", "sha1", "sha256"):
            expected = {"md5": 32, "sha1": 40, "sha256": 64}[kind]
            return raw.lower() if len(raw) == expected and all(ch in "0123456789abcdefABCDEF" for ch in raw) else None
        if kind == "url":
            parsed = urlsplit(raw)
            if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
                return None
            host = parsed.hostname.encode("idna").decode("ascii").lower()
            port = parsed.port
            if port is not None and not 1 <= port <= 65535:
                return None
            default_port = (parsed.scheme.lower() == "http" and port == 80) or (
                parsed.scheme.lower() == "https" and port == 443
            )
            netloc = host if port is None or default_port else f"{host}:{port}"
            if ":" in host and not host.startswith("["):
                netloc = f"[{host}]" if port is None or default_port else f"[{host}]:{port}"
            return urlunsplit((parsed.scheme.lower(), netloc, parsed.path or "/", parsed.query, ""))
    except (ValueError, UnicodeError):
        return None
    return raw.casefold() or None


def shared_indicators(db, case_id):
    runs = latest_runs(db, case_id)
    if not runs:
        return {}
    rows = db.execute(
        "SELECT evidence_id, run_id, value, line_no, data_json FROM artifacts WHERE type='indicator' AND run_id IN (%s) LIMIT 10001"
        % ",".join("?" * len(runs)), runs)
    groups = defaultdict(list)
    for r in rows:
        data = json.loads(r["data_json"])
        kind = data.get("indicator_type")
        normalized = normalize_indicator(kind, r["value"]) if isinstance(kind, str) else None
        if normalized is None:
            continue
        groups[(kind, normalized)].append({
            "evidence_id": r["evidence_id"], "run_id": r["run_id"],
            "count": data.get("count", 1), "first_line": r["line_no"],
            "original_value": r["value"],
        })
    return {
        key: sorted(items, key=lambda item: (item["evidence_id"], item["run_id"], item["original_value"]))
        for key, items in groups.items()
        if len({item["evidence_id"] for item in items}) >= 2
    }



def shared_gps(db, case_id):
    """Group exact GPS coordinates across latest completed evidence runs."""
    runs = latest_runs(db, case_id)
    if not runs:
        return {}
    rows = db.execute(
        "SELECT id, evidence_id, run_id, value, data_json FROM artifacts "
        "WHERE type='gps_coordinate' AND run_id IN (%s) LIMIT 10001" % ",".join("?" * len(runs)),
        runs,
    )
    groups = defaultdict(list)
    for row in rows:
        data = json.loads(row["data_json"] or "{}")
        try:
            latitude = float(data["latitude"])
            longitude = float(data["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (math.isfinite(latitude) and math.isfinite(longitude)
                and -90 <= latitude <= 90 and -180 <= longitude <= 180):
            continue
        key = (round(latitude, 6), round(longitude, 6))
        groups[key].append({
            "artifact_id": row["id"], "evidence_id": row["evidence_id"],
            "run_id": row["run_id"], "value": row["value"],
        })
    return {
        key: sorted(items, key=lambda item: (item["evidence_id"], item["artifact_id"]))
        for key, items in groups.items()
        if len({item["evidence_id"] for item in items}) >= 2
    }


@bp.get("/correlation")
@require_role()
def correlation():
    db = get_db()
    case_id, bad = _case_or_404(db)
    if bad:
        return bad
    now, findings = now_iso(), []
    for (kind, value), occ in sorted(shared_indicators(db, case_id).items()):
        refs = sorted({o["evidence_id"] for o in occ})
        findings.append({
            "finding_id": "CORR-" + sha256_hex(f"{case_id}|{kind}|{value}".encode())[:8].upper(),
            "case_id": case_id, "type": "cross_evidence_indicator",
            "description": f"{kind} '{value}' appears in {len(refs)} evidence items",
            "evidence_refs": refs, "method": "validated_normalized_indicator_match", "confidence": None,
            "status": "requires_review",
            "limitations": [
                "Normalization is limited to safe syntax-level canonicalization; a shared indicator does not prove attribution or a relationship.",
                "URL paths and queries remain case-sensitive; email local-part case is preserved.",
                "Validate every occurrence against its original evidence before relying on this correlation.",
            ],
            "created_at": now, "details": {
                "indicator_type": kind, "normalized_value": value,
                "original_values": sorted({item["original_value"] for item in occ}),
                "normalization": "type_specific_syntax", "occurrences": occ}})
    for (latitude, longitude), occ in sorted(shared_gps(db, case_id).items()):
        refs = sorted({item["evidence_id"] for item in occ})
        findings.append({
            "finding_id": "GPS-" + sha256_hex(f"{case_id}|{latitude:.6f}|{longitude:.6f}".encode())[:8].upper(),
            "case_id": case_id, "type": "shared_gps_location",
            "description": f"GPS coordinate {latitude:.6f}, {longitude:.6f} appears in {len(refs)} evidence items",
            "evidence_refs": refs, "method": "exact_gps_coordinate_match", "confidence": None,
            "status": "requires_review",
            "limitations": [
                "Exact EXIF/metadata coordinate match only; it does not establish where a person was, who captured the file, or when the coordinates were recorded."
            ],
            "created_at": now,
            "details": {"latitude": latitude, "longitude": longitude, "occurrences": occ},
        })
    return jsonify({"case_id": case_id, "count": len(findings), "findings": findings[:100],
                    "truncated": len(findings) > 100, "limits": {"findings_returned": 100}})


@bp.get("/graph")
@require_role()
def graph():
    db = get_db()
    case_id, bad = _case_or_404(db)
    if bad:
        return bad
    shared = shared_indicators(db, case_id)
    nodes = [{"id": r["evidence_id"], "type": "evidence", "label": r["original_name"]}
             for r in db.execute(
                 "SELECT evidence_id, original_name FROM evidence WHERE case_id=? AND deleted_at IS NULL ORDER BY id LIMIT 501",
                 (case_id,),
             )]
    edges = []
    for (kind, value), occ in sorted(shared.items()):
        node_id = f"IND:{kind}:{value}"
        nodes.append({"id": node_id, "type": "indicator", "indicator_type": kind, "label": value, "shared": True})
        for o in occ:
            edges.append({"source": o["evidence_id"], "target": node_id, "relation": "contains",
                          "run_id": o["run_id"], "count": o["count"]})
    for (latitude, longitude), occ in sorted(shared_gps(db, case_id).items()):
        node_id = f"GPS:{latitude:.6f},{longitude:.6f}"
        nodes.append({"id": node_id, "type": "gps_location",
                      "label": f"{latitude:.6f}, {longitude:.6f}", "shared": True,
                      "latitude": latitude, "longitude": longitude})
        for item in occ:
            edges.append({"source": item["evidence_id"], "target": node_id,
                          "relation": "records_gps_coordinate", "run_id": item["run_id"],
                          "artifact_id": item["artifact_id"]})
    truncated = len(nodes) > 500 or len(edges) > 1000
    return jsonify({"case_id": case_id, "nodes": nodes[:500], "edges": edges[:1000],
                    "truncated": truncated, "limits": {"nodes_returned": 500, "edges_returned": 1000,
                    "indicator_rows_scanned": 10000, "gps_rows_scanned": 10000},
                    "note": "Only exact indicators and GPS coordinates shared by 2+ evidence items are drawn. Matches require investigator review. Results are bounded; truncated results require narrower case scope or filters."})

@bp.post("/correlation/cross-case")
@require_role()
def cross_case_correlation():
    """Compare selected cases without ever reading cases the caller cannot access."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return err("JSON request body is required")
    case_ids = body.get("case_ids")
    if (not isinstance(case_ids, list) or not 2 <= len(case_ids) <= 10
            or any(not isinstance(item, str) or not item.strip() for item in case_ids)
            or len(set(case_ids)) != len(case_ids)):
        return err("case_ids must contain 2 to 10 distinct case identifiers")
    db = get_db()
    # Fail closed before retrieving any artifact data. Do not reveal which case
    # failed authorization or whether an inaccessible case exists.
    for case_id in case_ids:
        if not get_case(db, case_id) or not has_case_access(db, g.user,
                                                             g.role, case_id):
            return err("one or more selected cases are unavailable", 404)

    grouped = defaultdict(list)
    for case_id in case_ids:
        runs = latest_runs(db, case_id)
        if not runs:
            continue
        placeholders = ",".join("?" for _ in runs)
        rows = db.execute(
            "SELECT a.evidence_id, a.run_id, a.value, a.line_no, a.data_json "
            "FROM artifacts a WHERE a.type='indicator' AND a.run_id IN (" + placeholders + ") LIMIT 10001",
            runs,
        )
        for row in rows:
            data = json.loads(row["data_json"] or "{}")
            kind = data.get("indicator_type")
            value = normalize_indicator(kind, row["value"]) if isinstance(kind, str) else None
            if value is None:
                continue
            grouped[(kind, value)].append({
                "case_id": case_id,
                "evidence_id": row["evidence_id"],
                "run_id": row["run_id"],
                "line_no": row["line_no"],
                "original_value": row["value"],
            })
    candidates = []
    for (kind, value), occurrences in sorted(grouped.items()):
        related_cases = sorted({item["case_id"] for item in occurrences})
        if len(related_cases) < 2:
            continue
        candidates.append({
            "correlation_id": "XCASE-" + sha256_hex(
                "|".join([kind, value] + related_cases).encode()
            )[:12].upper(),
            "indicator_type": kind,
            "normalized_value": value,
            "case_ids": related_cases,
            "case_count": len(related_cases),
            "occurrences": sorted(occurrences, key=lambda item: (
                item["case_id"], item["evidence_id"], item["line_no"] or 0
            )),
            "status": "requires_review",
            "method": "validated_normalized_indicator_match",
            "limitations": [
                "A shared indicator is a correlation lead, not proof of common ownership, attribution, causation or case linkage.",
                "Every occurrence must be checked against its original evidence and acquisition provenance.",
                "Only the explicitly selected, currently accessible cases and their latest completed runs were compared.",
            ],
        })
    return jsonify({
        "selected_case_ids": case_ids,
        "count": len(candidates),
        "candidates": candidates[:200],
        "truncated": len(candidates) > 200,
        "limits": {"selected_cases": 10, "returned_candidates": 200},
    })
