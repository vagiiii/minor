"""Optional LLM-assisted case synthesis with strict read-only evidence boundaries.

Only bounded structured summaries and source references are sent to the configured provider.
Original evidence bytes and raw file contents are never transmitted by this module.
"""
import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlsplit


class LLMConfigurationError(RuntimeError):
    pass


def _provider_settings():
    api_key = os.environ.get("TRACE_DF_LLM_API_KEY", "").strip()
    model = os.environ.get("TRACE_DF_LLM_MODEL", "").strip()
    base_url = os.environ.get("TRACE_DF_LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    parsed = urlsplit(base_url)
    local_loopback = (
        parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")
        and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment
    )
    remote_https = (
        parsed.scheme == "https" and bool(parsed.hostname)
        and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment
    )
    return api_key, model, base_url, bool(model and (local_loopback or (remote_https and api_key)))


def configured():
    return _provider_settings()[3]


def synthesize(case_id, evidence_context):
    """Request a bounded, cited synthesis from an OpenAI-compatible chat-completions API."""
    api_key, model, base_url, is_configured = _provider_settings()
    if not is_configured:
        raise LLMConfigurationError(
            "LLM is not configured. Set a model and either an HTTPS provider URL plus API key, "
            "or a loopback Ollama URL such as http://127.0.0.1:11434/v1."
        )
    if len(api_key) > 4096 or len(model) > 200 or len(base_url) > 500:
        raise LLMConfigurationError("LLM configuration exceeds allowed length.")
    parsed_url = urlsplit(base_url)
    local_loopback = parsed_url.scheme == "http" and parsed_url.hostname in ("127.0.0.1", "localhost", "::1")
    if ((parsed_url.scheme != "https" and not local_loopback) or not parsed_url.hostname
            or parsed_url.username or parsed_url.password
            or parsed_url.query or parsed_url.fragment):
        raise LLMConfigurationError("Remote LLM endpoints must use HTTPS; HTTP is permitted only for localhost/loopback Ollama.")
    payload = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": (
                "You are an investigative analysis assistant. You receive only structured, bounded "
                "metadata and extracted artifact summaries, never original evidence. Return JSON with "
                "keys summary, observations, limitations. Every observation must cite one or more "
                "source_refs exactly as supplied. Do not infer identity, intent, causation, guilt, or "
                "legal conclusions. Distinguish observations from hypotheses. If context is insufficient, "
                "say so. Do not invent facts or references."
            )},
            {"role": "user", "content": json.dumps({
                "case_id": case_id,
                "context": evidence_context,
                "required_observation_shape": {
                    "claim": "bounded statement",
                    "classification": "observation or hypothesis",
                    "source_refs": ["exact supplied evidence/artifact reference"],
                    "confidence": "low, moderate, or undetermined",
                },
            }, ensure_ascii=False)},
        ],
    }
    request_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if len(request_body) > 256 * 1024:
        raise RuntimeError("LLM synthesis context exceeds the 256 KiB request budget; reduce the case summary before retrying.")
    request = urllib.request.Request(
        base_url + "/chat/completions",
        data=request_body,
        headers={**({"Authorization": "Bearer " + api_key} if api_key else {}),
                 "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read(512 * 1024 + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError("Configured LLM provider request failed.") from exc
    if len(raw) > 512 * 1024:
        raise RuntimeError("LLM provider response exceeded 512 KiB.")
    try:
        envelope = json.loads(raw.decode("utf-8"))
        text = envelope["choices"][0]["message"]["content"]
        result = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("LLM provider returned an invalid structured response.") from exc
    if not isinstance(result, dict) or not isinstance(result.get("summary"), str):
        raise RuntimeError("LLM response does not match the required schema.")
    if len(result["summary"]) > 4000 or not isinstance(result.get("observations", []), list):
        raise RuntimeError("LLM response exceeded schema limits.")
    supplied_refs = set()
    for group in evidence_context:
        for item in group.get("observations", []):
            for key in ("evidence_ref", "artifact_id", "run_id"):
                if item.get(key) is not None:
                    supplied_refs.add(str(item[key]))
            supplied_refs.update(str(ref) for ref in item.get("evidence_refs", []))
    observations = []
    for item in result.get("observations", [])[:100]:
        if not isinstance(item, dict):
            continue
        refs = item.get("source_refs", [])
        if not isinstance(refs, list) or not refs or any(str(ref) not in supplied_refs for ref in refs):
            continue
        claim = item.get("claim")
        if not isinstance(claim, str) or not claim.strip() or len(claim) > 1200:
            continue
        classification = item.get("classification")
        if classification not in ("observation", "hypothesis"):
            classification = "hypothesis"
        confidence = item.get("confidence")
        if confidence not in ("low", "moderate", "undetermined"):
            confidence = "undetermined"
        observations.append({"claim": claim, "classification": classification,
                             "source_refs": [str(ref) for ref in refs],
                             "confidence": confidence, "requires_human_review": True})
    return {
        "summary": result["summary"][:4000],
        "observations": observations,
        "counts": {"observations": len(observations)},
        "provider_model": model,
        "warning": "LLM-generated review aid. Uncited or unvalidated claims were discarded. Human verification is mandatory.",
        "limitations": [
            "Only structured metadata and extracted summaries were sent; original evidence bytes were not sent.",
            "Provider output can be inaccurate or incomplete; no conclusion is authoritative.",
            "LLM suggestions cannot create, submit or approve findings and cannot modify evidence.",
            "Only observations with exact references to supplied source identifiers are retained.",
        ],
    }
