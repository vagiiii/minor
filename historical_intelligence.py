"""Case-aware historical intelligence retrieval and graph projection.

This is a transparent lexical retrieval baseline, not semantic GraphRAG or an LLM.
Historical references remain separate from active-case evidence. Candidate retrieval
never creates a link automatically; an investigator must review and link a reference.
"""
import json
import re
from collections import Counter

from flask import Blueprint, g, jsonify

from .auth import has_case_access, require_role
from .cases import get_case
from .db import get_db
from .util import err

bp = Blueprint("historical_intelligence", __name__, url_prefix="/api")


def _tokens(value):
    return {
        token for token in re.findall(r"[a-z0-9][a-z0-9._@-]{1,}", (value or "").casefold())
        if token not in {"the", "and", "for", "with", "from", "that", "this", "was", "were",
                         "into", "have", "has", "had", "case", "evidence", "incident"}
    }


def _sources(row):
    item = dict(row)
    item["source_refs"] = json.loads(item.pop("source_refs_json"))
    return item


def _profile_terms(item):
    """Collect searchable text from the structured, curator-reviewed case profile."""
    profile = item.get("profile") or {}
    values = [
        item.get("title", ""), item.get("jurisdiction", ""), item.get("category", ""),
        item.get("procedural_status", ""), item.get("summary", ""), item.get("narrative", ""),
    ]
    for key in ("background", "people_roles", "agencies", "evidence_categories",
                "chronology", "court_proceedings", "outcome", "forensic_lessons",
                "unresolved_questions"):
        value = profile.get(key)
        if value:
            values.append(json.dumps(value, ensure_ascii=False))
    return " ".join(values)


def _active_case_terms(db, case_id):
    case = get_case(db, case_id)
    if case is None:
        return err("case not found", 404)
    if not has_case_access(db, g.user, g.role, case_id):
        return None
    text = " ".join((case["title"], case["description"]))
    rows = db.execute(
        """SELECT a.type, a.value, a.data_json
           FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
           WHERE e.case_id=? AND a.type IN ('indicator', 'log_event')
           ORDER BY a.id DESC LIMIT 500""",
        (case_id,),
    )
    for row in rows:
        text += " " + row["value"]
        try:
            data = json.loads(row["data_json"])
            text += " " + " ".join(str(v) for v in data.values() if isinstance(v, (str, int, float)))
        except (TypeError, ValueError):
            pass
    return _tokens(text)


@bp.get("/cases/<case_id>/historical-candidates")
@require_role()
def historical_candidates(case_id):
    """Rank public historical references against the active case's recorded context."""
    db = get_db()
    terms = _active_case_terms(db, case_id)
    if terms is None:
        return err("case not found", 404)
    if not has_case_access(db, g.user, g.role, case_id):
        return err("case not found", 404)
    if not terms:
        return jsonify({
            "case_id": case_id, "retrieval_method": "lexical_overlap",
            "items": [], "note": "Insufficient active-case text for candidate retrieval.",
        })

    ranked = []
    for row in db.execute("SELECT * FROM historical_cases"):
        item = _sources(row)
        searchable = _profile_terms(item)
        matches = sorted(terms & _tokens(searchable))
        if not matches:
            continue
        score = len(matches) / max(1, len(terms))
        item["match_terms"] = matches[:20]
        item["retrieval_score"] = round(score, 4)
        item["relationship_status"] = "candidate_only"
        item["warning"] = (
            "Historical context only; not evidence in this active case. "
            "Review sources and create an investigator-approved link if relevant."
        )
        ranked.append(item)

    ranked.sort(key=lambda item: (-item["retrieval_score"], -(item["case_year"] or 0), item["id"]))
    return jsonify({
        "case_id": case_id,
        "retrieval_method": "lexical_overlap",
        "count": len(ranked),
        "items": ranked[:20],
        "limitations": [
            "Keyword overlap is not semantic similarity or proof of a relationship.",
            "No LLM generation is performed by this endpoint.",
            "Candidates are not linked to the active case automatically.",
        ],
    })


@bp.get("/cases/<case_id>/historical-graph")
@require_role()
def historical_graph(case_id):
    """Project investigator-approved historical links without merging evidence domains."""
    db = get_db()
    case = get_case(db, case_id)
    if case is None or not has_case_access(db, g.user, g.role, case_id):
        return err("case not found", 404)

    nodes = [{
        "id": f"ACTIVE:{case_id}", "type": "active_case",
        "label": case["title"], "case_id": case_id,
    }]
    edges = []
    rows = db.execute(
        """SELECT h.*, l.relevance, l.rationale, l.linked_by, l.linked_at, l.review_status,
                  l.reviewed_by, l.reviewed_at, l.review_note
           FROM case_historical_links l
           JOIN historical_cases h ON h.id=l.historical_case_id
           WHERE l.case_id=? ORDER BY l.linked_at DESC""",
        (case_id,),
    )
    for row in rows:
        item = _sources(row)
        historical_id = f"HIST:{item['id']}"
        nodes.append({
            "id": historical_id, "type": "historical_case",
            "label": item["title"], "historical_case_id": item["id"],
            "jurisdiction": item["jurisdiction"], "case_year": item["case_year"],
            "procedural_status": item["procedural_status"],
            "source_refs": item["source_refs"],
        })
        edges.append({
            "source": f"ACTIVE:{case_id}", "target": historical_id,
            "relation": "historical_context_reference",
            "relevance": item["relevance"], "rationale": item["rationale"],
            "linked_by": item["linked_by"], "linked_at": item["linked_at"],
            "review_status": item["review_status"],
            "reviewed_by": item["reviewed_by"], "reviewed_at": item["reviewed_at"],
            "review_note": item["review_note"],
            "warning": "This edge denotes contextual reference, not evidentiary connection.",
        })
    return jsonify({
        "case_id": case_id, "nodes": nodes, "edges": edges,
        "domains_separated": True,
        "note": "Historical cases are contextual references, never active-case evidence.",
    })
