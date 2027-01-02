import re
from datetime import datetime, timezone
import requests
from flask import current_app
from ..extensions import db
from ..models import Case, Evidence, HistoricalCase, KnowledgeGraphEdge
from ..security import neutralize_prompt_injection
from .correlation import haversine_km
from .embeddings import compute_embedding, cosine_sim

USER_AGENT = "TRACE-DF/1.1 (Digital Forensic Research Platform; academic/investigative use)"

COUNTRY_CONTINENT = {
    "united states": "North America", "usa": "North America", "canada": "North America", "mexico": "North America",
    "united kingdom": "Europe", "uk": "Europe", "england": "Europe", "scotland": "Europe", "france": "Europe",
    "germany": "Europe", "italy": "Europe", "spain": "Europe", "russia": "Europe", "netherlands": "Europe",
    "belgium": "Europe", "sweden": "Europe", "norway": "Europe", "poland": "Europe", "switzerland": "Europe",
    "austria": "Europe", "portugal": "Europe", "ireland": "Europe", "greece": "Europe", "ukraine": "Europe",
    "india": "Asia", "china": "Asia", "japan": "Asia", "south korea": "Asia", "pakistan": "Asia",
    "indonesia": "Asia", "thailand": "Asia", "vietnam": "Asia", "philippines": "Asia", "malaysia": "Asia",
    "israel": "Asia", "iran": "Asia", "iraq": "Asia", "turkey": "Asia", "saudi arabia": "Asia",
    "singapore": "Asia", "bangladesh": "Asia", "sri lanka": "Asia", "nepal": "Asia", "uae": "Asia",
    "australia": "Oceania", "new zealand": "Oceania",
    "brazil": "South America", "argentina": "South America", "colombia": "South America", "chile": "South America", "peru": "South America",
    "south africa": "Africa", "egypt": "Africa", "nigeria": "Africa", "kenya": "Africa", "morocco": "Africa",
}

INDIA_HINTS = {
    "mumbai", "delhi", "new delhi", "bengaluru", "bangalore", "chennai", "kolkata", "hyderabad",
    "pune", "ahmedabad", "jaipur", "lucknow", "noida", "gurgaon", "gurugram", "kerala", "maharashtra",
    "tamil nadu", "karnataka", "gujarat", "rajasthan", "uttar pradesh", "punjab", "cbi", "nia",
}

CATEGORY_RULES = [
    ("Cybercrime & Digital Fraud", ["cyber", "hacker", "hacking", "ransomware", "malware", "phishing", "data breach", "cryptocurrency", "bitcoin", "dark web", "botnet", "ddos"]),
    ("Financial Crime", ["fraud", "embezzlement", "ponzi", "money laundering", "bribery", "insider trading", "scandal", "forgery", "scam", "financial"]),
    ("Homicide / Violent Crime", ["murder", "homicide", "serial killer", "assassination", "shooting", "kidnapping", "abduction", "killing", "manslaughter"]),
    ("Missing Persons / Cold Case", ["disappearance", "missing person", "cold case", "unidentified", "vanished"]),
    ("Terrorism / Extremism", ["terrorism", "terrorist", "bombing", "hijacking", "extremist", "attack", "blasts"]),
    ("Espionage / Intelligence", ["espionage", "spy", "intelligence", "classified", "leak", "whistleblower", "surveillance"]),
    ("Heist / Robbery", ["robbery", "heist", "theft", "burglary", "art theft", "bank heist"]),
]

CASE_INDICATOR_TERMS = (
    "case", "murder", "fraud", "scam", "hack", "breach", "attack", "robbery", "heist",
    "disappearance", "killing", "bombing", "terror", "scandal", "investigation", "convict",
    "arrest", "trial", "crime", "criminal", "espionage", "spy", "leak", "kidnap", "abduct",
    "cyber", "ransomware", "malware", "ponzi", "laundering", "shooting", "assassination",
)

STOP_WORDS = {
    "about", "after", "again", "against", "between", "could", "during", "first", "found",
    "their", "there", "these", "those", "under", "where", "which", "while", "with", "would",
    "being", "other", "state", "years", "later", "police", "known", "case", "cases", "from",
    "that", "this", "have", "were", "been", "into", "over", "also", "more", "some", "such",
}


def _infer_category(text: str) -> str:
    low = (text or "").lower()
    for label, kws in CATEGORY_RULES:
        if any(k in low for k in kws):
            return label
    return "Historical Investigation"


def _infer_country_continent(text: str) -> tuple[str, str]:
    low = (text or "").lower()
    for country, continent in COUNTRY_CONTINENT.items():
        if re.search(rf"\b{re.escape(country)}\b", low):
            return country.title(), continent
    for city in INDIA_HINTS:
        if re.search(rf"\b{re.escape(city)}\b", low):
            return "India", "Asia"
    return "Unspecified", "Unspecified"


def _extract_event_date(text: str) -> str:
    m_full = re.search(
        r"\b(\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:19|20)\d{2})\b",
        text or "",
        re.IGNORECASE,
    )
    if m_full:
        return m_full.group(1)
    m_yr = re.search(r"\b(19\d{2}|20[0-2]\d)\b", text or "")
    return m_yr.group(1) if m_yr else ""


def _extract_timeline(text: str) -> list[dict]:
    sentences = re.split(r"(?<=[.!?])\s+", text or "")
    items = []
    seen = set()
    for s in sentences:
        m = re.search(r"\b(19\d{2}|20[0-2]\d)\b", s)
        if m and 25 <= len(s) <= 320:
            clean = s.strip()
            if clean not in seen:
                seen.add(clean)
                items.append({"date": m.group(1), "event": clean})
    items.sort(key=lambda x: x["date"])
    return items[:12]


def _extract_entities(text: str) -> list[str]:
    matches = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}\b", text or "")
    stop = {"The", "This", "That", "In", "On", "At", "During", "After", "Before", "United States", "New York"}
    counts: dict[str, int] = {}
    for m in matches:
        if m in stop or len(m) < 5:
            continue
        counts[m] = counts.get(m, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    return [k for k, _ in ranked[:12]]


def _extract_keywords(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z]{5,}", (text or "").lower())
    counts: dict[str, int] = {}
    for w in words:
        if w in STOP_WORDS:
            continue
        counts[w] = counts.get(w, 0) + 1
    return [k for k, _ in sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:15]]


def _is_disambiguation_or_stub(title: str, extract: str) -> bool:
    t_low = (title or "").lower()
    e_low = (extract or "").lower()
    if "(disambiguation)" in t_low or t_low.startswith("list of ") or t_low.startswith("index of "):
        return True
    if "may refer to:" in e_low[:300]:
        return True
    if len(extract.strip()) < 120:
        return True
    return False


def _score_case_relevance(title: str, extract: str, query: str) -> float:
    q_tokens = [t for t in re.findall(r"[a-zA-Z0-9]{3,}", query.lower()) if t not in STOP_WORDS]
    t_low = title.lower()
    e_low = extract.lower()
    score = 0.0
    if any(term in t_low for term in CASE_INDICATOR_TERMS):
        score += 0.25
    if any(term in e_low[:600] for term in CASE_INDICATOR_TERMS):
        score += 0.15
    for tok in q_tokens:
        if tok in t_low:
            score += 0.3
        elif tok in e_low:
            score += 0.12
    # Slightly penalize pure dictionary/generic single-word topic pages that match only the keyword
    if len(q_tokens) == 1 and t_low.strip() == q_tokens[0] and not any(term in e_low[:400] for term in CASE_INDICATOR_TERMS):
        score -= 0.4
    return score


def _canonical_url(url: str) -> str:
    return (url or "").strip().rstrip("/").lower()


SOUTH_ASIA_COUNTRIES = {"india", "pakistan", "bangladesh", "sri lanka", "nepal", "bhutan", "maldives", "afghanistan"}

ASIA_COUNTRIES = SOUTH_ASIA_COUNTRIES | {
    "china", "japan", "south korea", "indonesia", "thailand", "vietnam", "philippines",
    "malaysia", "israel", "iran", "iraq", "turkey", "saudi arabia", "singapore", "uae", "myanmar",
}

def _india_first_priority_boost(country: str | None, continent: str | None, text: str) -> float:
    """Gentle India-first prioritization without excluding genuinely relevant international cases."""
    c_low = (country or "").lower().strip()
    cont_low = (continent or "").lower().strip()
    t_low = (text or "").lower()
    if c_low == "india" or any(re.search(rf"\b{re.escape(h)}\b", t_low) for h in INDIA_HINTS):
        return 0.28
    if c_low in SOUTH_ASIA_COUNTRIES:
        return 0.16
    if c_low in ASIA_COUNTRIES or cont_low == "asia":
        return 0.08
    return 0.0


def search_wikipedia_cases(query: str, limit: int = 18) -> list[dict]:
    """Query the official Wikipedia Action API (no scraping) with India-first multi-query discovery."""
    clean_query = (query or "").strip()
    if len(clean_query) < 2:
        return []

    q_words = clean_query.split()
    search_queries = [clean_query]
    if "india" not in clean_query.lower():
        search_queries.append(f"{clean_query} India")
    if len(q_words) <= 3 and not any(t in clean_query.lower() for t in ("case", "murder", "fraud", "attack", "scandal", "crime", "investigation")):
        search_queries.append(f"{clean_query} criminal case investigation")
        search_queries.append(f"{clean_query} notable cases")

    seen_page_ids = set()
    candidates = []

    for sq in search_queries:
        try:
            search_resp = requests.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": sq,
                    "srlimit": min(max(limit, 10), 20),
                    "format": "json",
                },
                headers={"User-Agent": USER_AGENT},
                timeout=15,
            )
            search_resp.raise_for_status()
            hits = search_resp.json().get("query", {}).get("search", [])
        except Exception:
            continue

        page_ids = [h["pageid"] for h in hits if h.get("pageid") and h["pageid"] not in seen_page_ids]
        if not page_ids:
            continue
        seen_page_ids.update(page_ids)

        # Batch fetch in chunks of 10 (Wikipedia API extract limit friendly)
        for chunk_start in range(0, min(len(page_ids), 30), 10):
            chunk = page_ids[chunk_start:chunk_start + 10]
            try:
                detail_resp = requests.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "prop": "extracts|coordinates|info|revisions",
                        "exintro": False,
                        "exchars": 3800,
                        "explaintext": True,
                        "inprop": "url",
                        "rvprop": "timestamp",
                        "pageids": "|".join(str(pid) for pid in chunk),
                        "format": "json",
                    },
                    headers={"User-Agent": USER_AGENT},
                    timeout=15,
                )
                detail_resp.raise_for_status()
                pages = detail_resp.json().get("query", {}).get("pages", {})
            except Exception:
                continue

            now_iso = datetime.now(timezone.utc)
            for pid_str, page in pages.items():
                title = (page.get("title") or "").strip()
                extract = neutralize_prompt_injection((page.get("extract") or "").strip())
                if not title or _is_disambiguation_or_stub(title, extract):
                    continue

                country, continent = _infer_country_continent(f"{title} {extract}")
                rel_score = _score_case_relevance(title, extract, clean_query) + _india_first_priority_boost(country, continent, f"{title} {extract[:500]}")
                if rel_score < 0.0:
                    continue

                full_url = page.get("fullurl") or f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
                coords = page.get("coordinates", [])
                lat = coords[0].get("lat") if coords else None
                lon = coords[0].get("lon") if coords else None
                if lat is not None and lon is not None:
                    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                        lat, lon = None, None

                revs = page.get("revisions", [])
                pub_date = revs[0].get("timestamp", "")[:10] if revs else ""

                category = _infer_category(f"{title} {extract}")
                paragraphs = [p.strip() for p in extract.split("\n") if p.strip() and len(p.strip()) > 35]
                short_desc = paragraphs[0][:380] if paragraphs else extract[:380]
                background = "\n\n".join(paragraphs[:4])[:3200]
                timeline = _extract_timeline(extract)
                entities = _extract_entities(extract)
                keywords = _extract_keywords(extract)
                event_date = _extract_event_date(extract)

                candidates.append((rel_score, {
                    "external_source_id": f"wikipedia:{pid_str}",
                    "title": title,
                    "location": country if country != "Unspecified" else "",
                    "country": country,
                    "continent": continent,
                    "incident_category": category,
                    "latitude": lat,
                    "longitude": lon,
                    "short_description": short_desc,
                    "background": background,
                    "people_entities": entities,
                    "events": [t["event"] for t in timeline[:6]],
                    "timeline": timeline,
                    "milestones": [t for t in timeline if any(w in t["event"].lower() for w in ("arrest", "convict", "trial", "sentenc", "discov", "identif", "investigat", "indict", "charge", "guilty"))][:6],
                    "findings": paragraphs[-1][:900] if len(paragraphs) > 1 else "",
                    "outcome": next((t["event"] for t in reversed(timeline) if any(w in t["event"].lower() for w in ("sentenc", "convict", "acquit", "settle", "resolv", "closed", "prison", "died", "arrest"))), ""),
                    "sources": [{
                        "title": f"Wikipedia: {title}",
                        "url": full_url,
                        "source_type": "public_encyclopedia_api",
                        "publication_date": pub_date,
                        "retrieved_at": now_iso.isoformat(),
                    }],
                    "keywords": keywords,
                    "retrieved_via": "wikipedia_api",
                    "event_date": event_date,
                    "publication_date": pub_date,
                    "retrieved_at": now_iso,
                    "information_type": "SOURCED_PUBLIC",
                    "source_quality": "SECONDARY",
                }))

    candidates.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in candidates[:limit]]


def _search_tavily_if_configured(query: str, limit: int) -> tuple[list[dict], str | None]:
    tavily_key = current_app.config.get("TAVILY_API_KEY", "")
    if not tavily_key:
        return [], "Optional Tavily Search API key is not configured; using official Wikipedia API."
    results = []
    now_iso = datetime.now(timezone.utc)
    try:
        resp = requests.post(
            "https://api.tavily.com/search",
            json={"api_key": tavily_key, "query": query, "max_results": min(limit, 5)},
            timeout=15,
        )
        resp.raise_for_status()
        for r in resp.json().get("results", []):
            url = (r.get("url") or "").strip()
            content = neutralize_prompt_injection((r.get("content") or "").strip())
            title = (r.get("title") or "").strip()
            if not title or not url or len(content) < 80:
                continue
            pub_date = str(r.get("published_date") or "")[:20]
            country, continent = _infer_country_continent(f"{title} {content}")
            results.append({
                "external_source_id": f"tavily:{_canonical_url(url)[:220]}",
                "title": title[:280],
                "location": country if country != "Unspecified" else "",
                "country": country,
                "continent": continent,
                "incident_category": _infer_category(f"{title} {content}"),
                "latitude": None,
                "longitude": None,
                "short_description": content[:380],
                "background": content[:2200],
                "people_entities": _extract_entities(content),
                "events": [],
                "timeline": _extract_timeline(content),
                "milestones": [],
                "findings": "",
                "outcome": "",
                "sources": [{
                    "title": title,
                    "url": url,
                    "source_type": "tavily_search_api",
                    "publication_date": pub_date,
                    "retrieved_at": now_iso.isoformat(),
                }],
                "keywords": _extract_keywords(content),
                "retrieved_via": "tavily_api",
                "event_date": _extract_event_date(content),
                "publication_date": pub_date,
                "retrieved_at": now_iso,
                "information_type": "REPORTED_CLAIM",
                "source_quality": "NEWS",
            })
        return results, None
    except Exception:
        return [], "Configured Tavily Search API request failed."


def _search_newsapi_if_configured(query: str, limit: int) -> tuple[list[dict], str | None]:
    news_key = current_app.config.get("NEWSAPI_KEY", "")
    if not news_key:
        return [], None
    results = []
    now_iso = datetime.now(timezone.utc)
    try:
        resp = requests.get(
            "https://newsapi.org/v2/everything",
            params={"q": query, "pageSize": min(limit, 5), "sortBy": "relevancy", "apiKey": news_key},
            timeout=15,
        )
        resp.raise_for_status()
        for a in resp.json().get("articles", []):
            url = (a.get("url") or "").strip()
            title = (a.get("title") or "").strip()
            desc = neutralize_prompt_injection(((a.get("description") or "") + " " + (a.get("content") or "")).strip())
            if not title or not url or len(desc) < 60:
                continue
            pub_date = str(a.get("publishedAt") or "")[:10]
            source_name = (a.get("source") or {}).get("name") or "News Source"
            country, continent = _infer_country_continent(f"{title} {desc}")
            results.append({
                "external_source_id": f"newsapi:{_canonical_url(url)[:220]}",
                "title": title[:280],
                "location": country if country != "Unspecified" else "",
                "country": country,
                "continent": continent,
                "incident_category": _infer_category(f"{title} {desc}"),
                "latitude": None,
                "longitude": None,
                "short_description": desc[:380],
                "background": desc[:2000],
                "people_entities": _extract_entities(desc),
                "events": [],
                "timeline": _extract_timeline(desc),
                "milestones": [],
                "findings": "",
                "outcome": "",
                "sources": [{
                    "title": f"{source_name}: {title}",
                    "url": url,
                    "source_type": "news_api",
                    "publication_date": pub_date,
                    "retrieved_at": now_iso.isoformat(),
                }],
                "keywords": _extract_keywords(desc),
                "retrieved_via": "news_api",
                "event_date": _extract_event_date(desc) or pub_date[:4],
                "publication_date": pub_date,
                "retrieved_at": now_iso,
                "information_type": "REPORTED_CLAIM",
                "source_quality": "NEWS",
            })
        return results, None
    except Exception:
        return [], "Configured NewsAPI request failed."


def discover_and_store_historical_cases(query: str, limit: int = 6) -> dict:
    """
    Retrieves real public historical case information from Wikipedia API,
    plus optional configured Tavily / NewsAPI sources. Deduplicates, embeds,
    stores persistently, and rebuilds knowledge graph edges.
    """
    retrieved = search_wikipedia_cases(query, limit=limit)
    status_notes = []

    tavily_hits, tavily_note = _search_tavily_if_configured(query, limit)
    retrieved.extend(tavily_hits)
    if tavily_note:
        status_notes.append(tavily_note)

    news_hits, news_note = _search_newsapi_if_configured(query, limit)
    retrieved.extend(news_hits)
    if news_note:
        status_notes.append(news_note)

    if not retrieved:
        status_notes.append(
            "No relevant historical cases were returned for this query. Try a more specific case name, location, person, or incident keyword."
        )

    stored: list[HistoricalCase] = []
    seen_ext_ids = set()
    seen_urls = set()

    for item in retrieved:
        ext_id = item["external_source_id"]
        src_url = _canonical_url(item["sources"][0]["url"]) if item.get("sources") else ""
        if ext_id in seen_ext_ids or (src_url and src_url in seen_urls):
            continue
        seen_ext_ids.add(ext_id)
        if src_url:
            seen_urls.add(src_url)

        existing = HistoricalCase.query.filter_by(external_source_id=ext_id).first()
        if existing:
            # Refresh missing provenance fields safely
            if not existing.event_date and item.get("event_date"):
                existing.event_date = item["event_date"]
            if not existing.publication_date and item.get("publication_date"):
                existing.publication_date = item["publication_date"]
            if not existing.retrieved_at:
                existing.retrieved_at = item.get("retrieved_at")
            stored.append(existing)
            continue

        embed_text = f"{item['title']} {item['incident_category']} {item['country']} {item['short_description']} {' '.join(item['keywords'])}"
        emb = compute_embedding(embed_text)

        hc = HistoricalCase(
            external_source_id=ext_id,
            title=item["title"],
            location=item["location"],
            country=item["country"],
            continent=item["continent"],
            incident_category=item["incident_category"],
            latitude=item["latitude"],
            longitude=item["longitude"],
            short_description=item["short_description"],
            background=item["background"],
            people_entities_json=item["people_entities"],
            events_json=item["events"],
            timeline_json=item["timeline"],
            milestones_json=item["milestones"],
            findings=item["findings"],
            outcome=item["outcome"],
            sources_json=item["sources"],
            keywords_json=item["keywords"],
            embedding_json=emb,
            retrieved_via=item["retrieved_via"],
            event_date=item.get("event_date"),
            publication_date=item.get("publication_date"),
            retrieved_at=item.get("retrieved_at") or datetime.now(timezone.utc),
            information_type=item.get("information_type", "SOURCED_PUBLIC"),
            source_quality=item.get("source_quality", "SECONDARY"),
        )
        db.session.add(hc)
        db.session.flush()
        stored.append(hc)

    db.session.commit()
    rebuild_knowledge_graph_edges()

    return {
        "query": query,
        "cases": [c.to_dict() for c in stored],
        "count": len(stored),
        "notes": status_notes,
    }


def rebuild_knowledge_graph_edges() -> int:
    cases = HistoricalCase.query.all()
    if len(cases) < 2:
        return 0

    KnowledgeGraphEdge.query.delete()
    db.session.flush()
    created = 0

    for i in range(len(cases)):
        a = cases[i]
        a_ents = set(e.lower() for e in (a.people_entities_json or []))
        a_kws = set(k.lower() for k in (a.keywords_json or []))
        for j in range(i + 1, len(cases)):
            b = cases[j]
            b_ents = set(e.lower() for e in (b.people_entities_json or []))
            b_kws = set(k.lower() for k in (b.keywords_json or []))

            ent_overlap = a_ents.intersection(b_ents)
            if ent_overlap:
                db.session.add(KnowledgeGraphEdge(
                    source_case_id=a.id,
                    target_case_id=b.id,
                    relationship_type="shared_entity",
                    weight=min(1.0, 0.55 + 0.1 * len(ent_overlap)),
                    description=f"Shared entities: {', '.join(sorted(ent_overlap)[:5])}",
                ))
                created += 1

            if a.country and b.country and a.country != "Unspecified" and a.country == b.country:
                db.session.add(KnowledgeGraphEdge(
                    source_case_id=a.id,
                    target_case_id=b.id,
                    relationship_type="geographical",
                    weight=0.75,
                    description=f"Both cases reference {a.country}.",
                ))
                created += 1
            elif a.continent and b.continent and a.continent != "Unspecified" and a.continent == b.continent:
                db.session.add(KnowledgeGraphEdge(
                    source_case_id=a.id,
                    target_case_id=b.id,
                    relationship_type="geographical",
                    weight=0.45,
                    description=f"Both cases are located in {a.continent}.",
                ))
                created += 1

            if a.incident_category and b.incident_category and a.incident_category != "Historical Investigation" and a.incident_category == b.incident_category:
                db.session.add(KnowledgeGraphEdge(
                    source_case_id=a.id,
                    target_case_id=b.id,
                    relationship_type="category",
                    weight=0.7,
                    description=f"Same incident category: {a.incident_category}.",
                ))
                created += 1

            kw_overlap = a_kws.intersection(b_kws)
            sim = cosine_sim(a.embedding_json, b.embedding_json)
            if len(kw_overlap) >= 3 or sim >= 0.35:
                db.session.add(KnowledgeGraphEdge(
                    source_case_id=a.id,
                    target_case_id=b.id,
                    relationship_type="investigative_pattern",
                    weight=max(0.4, min(0.95, sim if sim >= 0.35 else 0.45 + 0.05 * len(kw_overlap))),
                    description=(
                        f"Shared investigative context ({len(kw_overlap)} terms)"
                        + (f", semantic similarity {round(sim, 2)}" if sim >= 0.35 else "")
                    ),
                ))
                created += 1

    db.session.commit()
    return created


def rag_search_existing(
    query: str,
    country: str | None = None,
    category: str | None = None,
    sort_by: str = "india_first",
    limit: int = 60,
    offset: int = 0,
) -> tuple[list[dict], int]:
    cases = HistoricalCase.query.all()
    if not cases:
        return [], 0
    q_emb = compute_embedding(query) if query else None
    q_low = (query or "").lower().strip()
    q_tokens = [t for t in re.findall(r"[a-zA-Z0-9]{2,}", q_low) if t not in STOP_WORDS]
    scored = []
    for c in cases:
        if country and (c.country or "").lower() != country.lower():
            continue
        if category and (c.incident_category or "").lower() != category.lower():
            continue
        score = 0.0
        if q_low:
            title_low = (c.title or "").lower()
            meta_hay = f"{c.location} {c.country} {c.continent} {c.incident_category} {' '.join(c.people_entities_json or [])}".lower()
            body_hay = f"{c.short_description} {c.background} {' '.join(c.keywords_json or [])}".lower()
            if q_low in title_low:
                score += 0.85
            elif q_low in meta_hay:
                score += 0.65
            elif q_low in body_hay:
                score += 0.45
            else:
                hits = 0
                for tok in q_tokens:
                    if tok in title_low:
                        score += 0.3
                        hits += 1
                    elif tok in meta_hay:
                        score += 0.2
                        hits += 1
                    elif tok in body_hay:
                        score += 0.12
                        hits += 1
                if hits == 0 and q_emb and c.embedding_json:
                    sim = cosine_sim(q_emb, c.embedding_json)
                    if sim >= 0.35:
                        score += sim * 0.45
            if q_emb and c.embedding_json and score > 0:
                score += cosine_sim(q_emb, c.embedding_json) * 0.25
        else:
            score = 0.5

        if score > 0.08 or not q_low:
            boost = _india_first_priority_boost(c.country, c.continent, f"{c.title} {c.short_description or ''}")
            rank_score = score + (boost if sort_by == "india_first" else 0.0)
            d = c.to_dict()
            d["relevance_score"] = round(min(1.0, score + (boost * 0.5)), 3)
            d["india_priority"] = boost > 0.15
            scored.append((rank_score, d))

    if sort_by == "date":
        scored.sort(key=lambda x: str(x[1].get("event_date") or "0000"), reverse=True)
    else:
        scored.sort(key=lambda x: x[0], reverse=True)

    total = len(scored)
    return [d for _, d in scored[offset:offset + limit]], total


def find_related_historical_for_case(case: Case, active_evidence: list[Evidence], limit: int = 8) -> dict:
    """
    Match an active investigation against persisted historical cases using multi-factor
    evidence signals (location, GPS proximity, category, entities, narrative overlap).
    Never claims a link based on a single generic keyword alone.
    """
    hist_cases = HistoricalCase.query.all()
    case_text = f"{case.name} {case.victim_name} "
    case_gps: list[tuple[float, float]] = []
    case_entities: set[str] = set()

    for ev in active_evidence:
        case_text += f" {ev.original_filename} "
        if ev.extracted_text:
            case_text += f" {ev.extracted_text[:1500]} "
        for g_loc in ev.gps_locations:
            case_gps.append((g_loc.latitude, g_loc.longitude))
        for m in ev.metadata_records:
            if m.category == "entities" and m.field_value:
                case_entities.add(m.field_value.lower()[:120])

    case_tokens = set(t for t in re.findall(r"[a-zA-Z]{4,}", case_text.lower()) if t not in STOP_WORDS)
    case_category = _infer_category(case_text)
    case_country, case_continent = _infer_country_continent(case_text)
    case_emb = compute_embedding(case_text[:4000])

    matches = []
    for hc in hist_cases:
        similarities = []
        differences = []
        score = 0.0
        strong_factors = 0

        # 1. GPS proximity (configurable radius up to 500 km, exact vs regional)
        if case_gps and hc.latitude is not None and hc.longitude is not None:
            min_dist = min(haversine_km(lat, lon, hc.latitude, hc.longitude) for lat, lon in case_gps)
            if min_dist <= 500.0:
                score += 0.42 if min_dist <= 50.0 else 0.28
                strong_factors += 1
                proximity_label = "Local/exact region" if min_dist <= 50.0 else "Broader regional proximity"
                similarities.append(f"{proximity_label} (~{round(min_dist, 1)} km from extracted case GPS metadata).")

        # India-first gentle prioritization
        score += _india_first_priority_boost(hc.country, hc.continent, f"{hc.title} {hc.short_description or ''}") * 0.45

        # 2. Country/Region match
        if case_country != "Unspecified" and hc.country and hc.country != "Unspecified":
            if hc.country.lower() == case_country.lower():
                score += 0.28
                strong_factors += 1
                similarities.append(f"Same documented country/region ({hc.country}).")
            else:
                differences.append(f"Different country: historical case is in {hc.country} vs. active case indicators referencing {case_country}.")
        elif hc.country and hc.country != "Unspecified":
            differences.append(f"Historical case jurisdiction: {hc.country} ({hc.continent}).")

        # 3. Category alignment
        if case_category != "Historical Investigation" and hc.incident_category == case_category:
            score += 0.25
            strong_factors += 1
            similarities.append(f"Matching incident pattern/category ({hc.incident_category}).")
        elif hc.incident_category:
            differences.append(f"Historical category: {hc.incident_category}.")

        # 4. Multi-term keyword/entity context (require >=2 shared terms to count as a factor)
        hc_kws = set(k.lower() for k in (hc.keywords_json or []))
        hc_ents = set(e.lower() for e in (hc.people_entities_json or []))
        ent_overlap = [e for e in hc_ents if any(tok in e for tok in case_tokens if len(tok) >= 5)]
        kw_overlap = sorted(case_tokens.intersection(hc_kws))

        if ent_overlap:
            score += min(0.3, 0.15 * len(ent_overlap))
            strong_factors += 1
            similarities.append(f"Related named entity reference(s): {', '.join(ent_overlap[:3])}.")
        if len(kw_overlap) >= 2:
            score += min(0.25, 0.06 * len(kw_overlap))
            if len(kw_overlap) >= 3:
                strong_factors += 1
            similarities.append(f"Multiple shared investigative terms: {', '.join(kw_overlap[:5])}.")

        # 5. Semantic embedding similarity
        sim = cosine_sim(case_emb, hc.embedding_json) if hc.embedding_json else 0.0
        if sim >= 0.3:
            score += sim * 0.25
            if sim >= 0.45:
                strong_factors += 1
                similarities.append(f"High contextual similarity score ({round(sim, 2)}).")

        # Temporal difference note
        if hc.event_date:
            differences.append(f"Historical event timeframe: {hc.event_date} (separate from current case).")

        # Require meaningful multi-factor or high-confidence evidence — never a single generic keyword
        if score >= 0.28 and (strong_factors >= 1 or sim >= 0.38):
            explanation = (
                f"Identified via {len(similarities)} factual overlap signal(s); "
                "this is an AI-assisted investigative comparison and does not confirm a causal link."
            )
            matches.append((score, {
                "historical_case": hc.to_dict(),
                "relevance_score": round(min(1.0, score), 3),
                "similarities": similarities,
                "differences": differences,
                "relevance_explanation": explanation,
                "classification": "AI_OBSERVATION",
            }))

    matches.sort(key=lambda x: x[0], reverse=True)
    return {
        "inferred_case_category": case_category,
        "inferred_case_country": case_country,
        "extracted_gps_count": len(case_gps),
        "related_cases": [m for _, m in matches[:limit]],
        "caveat": (
            "Historical cases are retrieved from public sources and kept strictly separate from active evidence. "
            "Suggested relationships are AI-assisted observations, not verified case links."
        ),
    }


def generate_case_narrative(hc: HistoricalCase) -> str:
    parts = [f"{hc.title}."]
    if hc.event_date:
        parts.append(f"Documented timeframe: {hc.event_date}.")
    if hc.country and hc.country != "Unspecified":
        loc = f"{hc.location}, {hc.country}" if hc.location and hc.location != hc.country else hc.country
        parts.append(f"Documented location: {loc} ({hc.continent}).")
    if hc.incident_category:
        parts.append(f"Category: {hc.incident_category}.")
    if hc.background:
        parts.append(hc.background[:1800])
    elif hc.short_description:
        parts.append(hc.short_description)
    if hc.milestones_json:
        m_texts = [f"In {m['date']}, {m['event']}" for m in hc.milestones_json[:4] if m.get("event")]
        if m_texts:
            parts.append("Key investigation milestones: " + " ".join(m_texts))
    if hc.outcome:
        parts.append(f"Documented outcome: {hc.outcome}")
    if hc.sources_json:
        src_titles = [s.get("title", "") for s in hc.sources_json if s.get("title")]
        if src_titles:
            parts.append(f"Sources referenced: {', '.join(src_titles)}.")
    return " ".join(parts)
