import json
import math
from datetime import datetime
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..models import Evidence, EvidenceCorrelation


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _meta_map(ev: Evidence) -> dict[str, str]:
    out = {}
    for m in ev.metadata_records:
        if m.field_value:
            out[m.field_key] = m.field_value
    return out


def _extract_primary_dt(mm: dict[str, str]) -> datetime | None:
    for key in ("DateTimeOriginal", "CreationDate", "created", "DateTime", "ModDate", "modified"):
        val = mm.get(key)
        if not val:
            continue
        s = val.strip()
        if s.startswith("D:") and len(s) >= 16:
            try:
                return datetime.strptime(s[2:16], "%Y%m%d%H%M%S")
            except Exception:
                pass
        for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(s[:len(fmt) + 2].strip(), fmt)
            except Exception:
                continue
    return None


def _entity_set(mm: dict[str, str]) -> set[str]:
    ents: set[str] = set()
    for k in ("emails", "ip_addresses", "urls", "phone_numbers"):
        if k in mm:
            try:
                for item in json.loads(mm[k]):
                    ents.add(f"{k}:{str(item).lower().strip()}")
            except Exception:
                pass
    return ents


def compute_case_correlations(case_id: str, evidence_items: list[Evidence]) -> list[EvidenceCorrelation]:
    correlations: list[EvidenceCorrelation] = []
    n = len(evidence_items)
    if n < 2:
        return correlations

    meta_maps = [_meta_map(e) for e in evidence_items]
    dts = [_extract_primary_dt(mm) for mm in meta_maps]
    ent_sets = [_entity_set(mm) for mm in meta_maps]

    # Compute content similarity matrix if >= 2 items have text
    text_indices = [i for i, e in enumerate(evidence_items) if e.extracted_text and len(e.extracted_text.strip()) >= 30]
    sim_map: dict[tuple[int, int], float] = {}
    if len(text_indices) >= 2:
        try:
            docs = [evidence_items[i].extracted_text[:10000] for i in text_indices]
            vec = TfidfVectorizer(stop_words="english", max_features=1000)
            mat = vec.fit_transform(docs)
            cs = cosine_similarity(mat)
            for a_idx, i in enumerate(text_indices):
                for b_idx in range(a_idx + 1, len(text_indices)):
                    j = text_indices[b_idx]
                    score = float(cs[a_idx, b_idx])
                    if score >= 0.25:
                        sim_map[(i, j)] = score
        except Exception:
            pass

    for i in range(n):
        ea = evidence_items[i]
        ma = meta_maps[i]
        for j in range(i + 1, n):
            eb = evidence_items[j]
            mb = meta_maps[j]

            # 1. Exact SHA-256 duplicate
            if ea.sha256_hash == eb.sha256_hash:
                correlations.append(EvidenceCorrelation(
                    case_id=case_id,
                    evidence_a_id=ea.id,
                    evidence_b_id=eb.id,
                    correlation_type="exact_hash",
                    strength=1.0,
                    explanation=f"Exact byte-for-byte duplicate detected (matching SHA-256: {ea.sha256_hash[:16]}...).",
                    details_json={"sha256": ea.sha256_hash},
                ))

            # 2. GPS proximity (within 5 km)
            if ea.gps_locations and eb.gps_locations:
                ga = ea.gps_locations[0]
                gb = eb.gps_locations[0]
                dist_km = haversine_km(ga.latitude, ga.longitude, gb.latitude, gb.longitude)
                if dist_km <= 5.0:
                    strength = max(0.35, min(1.0, 1.0 - (dist_km / 5.0) * 0.65))
                    correlations.append(EvidenceCorrelation(
                        case_id=case_id,
                        evidence_a_id=ea.id,
                        evidence_b_id=eb.id,
                        correlation_type="gps_proximity",
                        strength=strength,
                        explanation=(
                            f"Embedded GPS coordinates are approximately {round(dist_km, 2)} km apart. "
                            "Note: embedded GPS metadata does not confirm an incident location by itself."
                        ),
                        details_json={"distance_km": round(dist_km, 3)},
                    ))

            # 3. Temporal proximity (within 24 hours)
            if dts[i] and dts[j]:
                delta_hours = abs((dts[i] - dts[j]).total_seconds()) / 3600.0
                if delta_hours <= 24.0:
                    strength = max(0.3, min(1.0, 1.0 - (delta_hours / 24.0) * 0.7))
                    correlations.append(EvidenceCorrelation(
                        case_id=case_id,
                        evidence_a_id=ea.id,
                        evidence_b_id=eb.id,
                        correlation_type="temporal",
                        strength=strength,
                        explanation=f"Recorded metadata timestamps are {round(delta_hours, 1)} hours apart.",
                        details_json={"delta_hours": round(delta_hours, 2)},
                    ))

            # 4. Shared metadata (camera Make/Model, Author, Software)
            shared_meta = []
            for key in ("Model", "Author", "creator", "Software"):
                va, vb = ma.get(key), mb.get(key)
                if va and vb and va.strip().lower() == vb.strip().lower():
                    shared_meta.append(f"{key}: {va}")
            if shared_meta:
                correlations.append(EvidenceCorrelation(
                    case_id=case_id,
                    evidence_a_id=ea.id,
                    evidence_b_id=eb.id,
                    correlation_type="shared_metadata",
                    strength=min(0.9, 0.5 + 0.15 * len(shared_meta)),
                    explanation=f"Shared metadata attribute(s): {', '.join(shared_meta)}.",
                    details_json={"shared_fields": shared_meta},
                ))

            # 5. Shared extracted entities
            overlap = ent_sets[i].intersection(ent_sets[j])
            if overlap:
                sample = sorted(overlap)[:6]
                correlations.append(EvidenceCorrelation(
                    case_id=case_id,
                    evidence_a_id=ea.id,
                    evidence_b_id=eb.id,
                    correlation_type="shared_entity",
                    strength=min(0.95, 0.55 + 0.1 * len(overlap)),
                    explanation=f"Shared extracted entity identifier(s): {', '.join(sample)}.",
                    details_json={"shared_entities": sample},
                ))

            # 6. Content similarity
            if (i, j) in sim_map:
                score = sim_map[(i, j)]
                correlations.append(EvidenceCorrelation(
                    case_id=case_id,
                    evidence_a_id=ea.id,
                    evidence_b_id=eb.id,
                    correlation_type="content_similarity",
                    strength=min(0.95, score),
                    explanation=f"Extracted text exhibits TF-IDF cosine similarity of {round(score, 2)}.",
                    details_json={"cosine_similarity": round(score, 4)},
                ))

    return correlations
