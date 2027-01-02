from flask import Blueprint, g, jsonify, request

from ..audit import log_audit_event
from ..models import HistoricalCase, KnowledgeGraphEdge
from ..security import require_auth, sanitize_text
from ..services.historical_rag import (
    discover_and_store_historical_cases,
    generate_case_narrative,
    rag_search_existing,
    rebuild_knowledge_graph_edges,
)

historical_bp = Blueprint("historical", __name__, url_prefix="/api/historical")


@historical_bp.get("/cases")
@require_auth
def search_historical():
    q = sanitize_text(request.args.get("q"), 200)
    country = sanitize_text(request.args.get("country"), 100) or None
    category = sanitize_text(request.args.get("category"), 100) or None
    sort_by = sanitize_text(request.args.get("sort"), 32) or "india_first"
    try:
        limit = max(1, min(int(request.args.get("limit", 48)), 100))
    except (ValueError, TypeError):
        limit = 48
    try:
        offset = max(0, int(request.args.get("offset", 0)))
    except (ValueError, TypeError):
        offset = 0
    results, total = rag_search_existing(q, country=country, category=category, sort_by=sort_by, limit=limit, offset=offset)
    all_countries = sorted({c.country for c in HistoricalCase.query.with_entities(HistoricalCase.country).all() if c.country and c.country != "Unspecified"})
    all_categories = sorted({c.incident_category for c in HistoricalCase.query.with_entities(HistoricalCase.incident_category).all() if c.incident_category})
    return jsonify({
        "cases": results,
        "total": total,
        "offset": offset,
        "limit": limit,
        "facets": {"countries": all_countries, "categories": all_categories},
    })


@historical_bp.post("/discover")
@require_auth
def discover_historical():
    body = request.get_json(silent=True) or {}
    query = sanitize_text(body.get("query"), 200)
    if not query or len(query) < 3:
        return jsonify({"error": "Please enter a search query (at least 3 characters)."}), 400
    try:
        limit = max(1, min(int(body.get("limit", 16)), 24))
    except (ValueError, TypeError):
        limit = 16

    result = discover_and_store_historical_cases(query, limit=limit)

    log_audit_event(
        event_type="HISTORICAL_RAG_DISCOVERY",
        investigator_id_str=g.current_user.investigator_id,
        details={"query": query, "retrieved_count": result["count"]},
    )
    return jsonify(result)


@historical_bp.get("/cases/<case_id>")
@require_auth
def get_historical_case(case_id: str):
    hc = HistoricalCase.query.get(case_id)
    if not hc:
        return jsonify({"error": "Historical case not found."}), 404
    edges = KnowledgeGraphEdge.query.filter(
        (KnowledgeGraphEdge.source_case_id == hc.id) | (KnowledgeGraphEdge.target_case_id == hc.id)
    ).all()
    connected_ids = set()
    for e in edges:
        connected_ids.add(e.target_case_id if e.source_case_id == hc.id else e.source_case_id)
    connected = HistoricalCase.query.filter(HistoricalCase.id.in_(connected_ids)).all() if connected_ids else []
    return jsonify({
        "case": hc.to_dict(),
        "connected_cases": [c.to_dict() for c in connected],
        "edges": [e.to_dict() for e in edges],
    })


@historical_bp.get("/cases/<case_id>/narrate")
@require_auth
def narrate_historical_case(case_id: str):
    hc = HistoricalCase.query.get(case_id)
    if not hc:
        return jsonify({"error": "Historical case not found."}), 404
    narrative = generate_case_narrative(hc)
    return jsonify({
        "case_id": hc.id,
        "title": hc.title,
        "narrative": narrative,
        "sources": hc.sources_json or [],
    })


@historical_bp.get("/graph")
@require_auth
def get_knowledge_graph():
    q = sanitize_text(request.args.get("q"), 200)
    country = sanitize_text(request.args.get("country"), 100) or None
    category = sanitize_text(request.args.get("category"), 100) or None
    if q or country or category:
        matched, _ = rag_search_existing(q, country=country, category=category, sort_by="india_first", limit=40)
        matched_ids = {m["id"] for m in matched}
        cases = HistoricalCase.query.filter(HistoricalCase.id.in_(matched_ids)).all() if matched_ids else []
        edges = (
            KnowledgeGraphEdge.query.filter(
                KnowledgeGraphEdge.source_case_id.in_(matched_ids),
                KnowledgeGraphEdge.target_case_id.in_(matched_ids),
            ).all()
            if len(matched_ids) >= 2
            else []
        )
    else:
        cases = HistoricalCase.query.all()
        edges = KnowledgeGraphEdge.query.all()

    nodes = [
        {
            "id": c.id,
            "title": c.title,
            "country": c.country or "Unspecified",
            "location": c.location or "",
            "continent": c.continent or "Unspecified",
            "incident_category": c.incident_category or "Historical Investigation",
            "short_description": c.short_description or "",
            "event_date": c.event_date or "",
            "publication_date": c.publication_date or "",
            "retrieved_at": (c.retrieved_at or c.created_at).isoformat() if (c.retrieved_at or c.created_at) else None,
            "retrieved_via": c.retrieved_via,
            "information_type": c.information_type or "SOURCED_PUBLIC",
            "sources": c.sources_json or [],
            "latitude": c.latitude,
            "longitude": c.longitude,
        }
        for c in cases
    ]
    return jsonify({"nodes": nodes, "edges": [e.to_dict() for e in edges], "query": q})


@historical_bp.post("/graph/rebuild")
@require_auth
def rebuild_graph():
    created = rebuild_knowledge_graph_edges()
    return jsonify({"edges_created": created})


@historical_bp.post("/compare")
@require_auth
def compare_cases():
    body = request.get_json(silent=True) or {}
    ids = body.get("case_ids") or []
    if not isinstance(ids, list) or len(ids) < 2:
        return jsonify({"error": "Select at least two historical cases to compare."}), 400
    cases = HistoricalCase.query.filter(HistoricalCase.id.in_(ids[:4])).all()
    if len(cases) < 2:
        return jsonify({"error": "Could not find enough matching historical cases."}), 404

    # Shared entities and keywords
    shared_entities = set(e.lower() for e in (cases[0].people_entities_json or []))
    shared_keywords = set(k.lower() for k in (cases[0].keywords_json or []))
    for c in cases[1:]:
        shared_entities &= set(e.lower() for e in (c.people_entities_json or []))
        shared_keywords &= set(k.lower() for k in (c.keywords_json or []))

    return jsonify({
        "cases": [c.to_dict() for c in cases],
        "comparison": {
            "shared_entities": sorted(shared_entities)[:15],
            "shared_keywords": sorted(shared_keywords)[:15],
            "same_country": len({c.country for c in cases if c.country and c.country != "Unspecified"}) == 1,
            "same_category": len({c.incident_category for c in cases if c.incident_category}) == 1,
        },
    })
