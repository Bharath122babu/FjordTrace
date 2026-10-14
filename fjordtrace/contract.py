"""Evaluator-facing projections. Never create new source facts here."""
from __future__ import annotations
from typing import Any

CANONICAL = {
    "legal_identity": "company_record", "annual_accounts": "financials",
    "leadership": "people", "workplaces": "locations",
    "website": "company_website", "jobs": "jobs", "public_activity": "public_activity",
    "relationships": "relationships",
}

TERMINAL = {"available": "complete", "not_available": "not_found",
            "blocked": "blocked_policy", "not_applicable": "not_applicable",
            "ambiguous": "source_error", "failed": "source_error"}


def terminal_metadata(record: dict, run_id: str, started_at: str, completed_at: str) -> None:
    """Starter-kit terminal protocol, alongside the six-state research protocol."""
    record["organisation_number"] = record["organization_number"]
    record["run"] = {"run_id": run_id, "started_at": started_at,
                     "completed_at": completed_at,
                     "terminal_status": "failed" if record["status"] == "failed" else "completed"}
    record.update(run_id=run_id, started_at=started_at, completed_at=completed_at,
                  state=TERMINAL[record["status"]])
    record["modules"] = {family: {"state": TERMINAL[state], "retry_count": 0,
                                 "final_timestamp": completed_at}
                         for family, state in record["availability"].items()}

def finalize(record: dict[str, Any], run_id: str, started_at: str, completed_at: str) -> dict[str, Any]:
    """Map verified claims to traceable facts and visible decision summaries."""
    org = record["organization_number"]
    evidence = []
    evidence_map = {}
    for ev in record.get("source_snapshots", []):
        eid = ev["snapshot_id"]
        item = {**ev, "id": eid, "source_url": ev["url"], "source_class": ev["source_type"]}
        evidence_map[eid] = item
        evidence.append(item)
    record["evidence"] = evidence
    canonical = {key: [] for key in CANONICAL.values()}
    facts = []
    for claim in record.get("claims", []):
        eid = claim["snapshot_id"]
        if eid not in evidence_map:
            raise ValueError(f"Dangling evidence reference: {eid}")
        claim["availability"] = "available"
        claim["evidence_ids"] = [eid]
        if evidence_map[eid]["source_type"] == "official_job_feed":
            identity_ids = claim.get("identity_evidence_ids", [])
            if any(i not in evidence_map or evidence_map[i]["source_type"] != "official_register" for i in identity_ids):
                raise ValueError("NAV job affiliation lacks official relationship evidence")
            claim["evidence_ids"] = list(dict.fromkeys([eid, *identity_ids]))
        if evidence_map[eid]["source_type"] == "company_website":
            identity = next((c["snapshot_id"] for c in record.get("claims", []) if c["key"] == "verified_site_identity"), None)
            if not identity or identity not in evidence_map:
                raise ValueError("Website claim lacks identity-proof evidence")
            claim["identity_evidence_ids"] = [identity]
            claim["evidence_ids"] = list(dict.fromkeys([eid, identity]))
        claim.pop("confidence", None)
        claim["evidence_category"] = evidence_map[eid]["source_type"]
        # Selector is a structural extraction locator, NOT necessarily a string span.
        area = CANONICAL.get(claim["field"])
        if area:
            fact = {"canonical_field": claim["field"] + "." + claim["key"],
                    "source_field": claim["field"], "value": claim["value"],
                    "availability": "available", "evidence_category": claim["evidence_category"],
                    "evidence_ids": claim["evidence_ids"], "source_locator": claim.get("source_locator"),
                    "reporting_period": claim.get("reporting_period")}
            facts.append(fact)
            canonical[area].append(fact)
    record["identity_anchor"] = {
        "organisation_number": org,
        "legal_name": (record.get("legal_identity") or {}).get("name"),
        "state": record.get("availability", {}).get("legal_identity", "not_available"),
        "evidence_ids": [c["snapshot_id"] for c in record.get("claims", []) if c["field"] == "legal_identity"][:1],
    }
    terminal_metadata(record, run_id, started_at, completed_at)
    record["operations"] = {"requests": record.get("request_count", 0),
                            "runtime_ms": record.get("runtime_ms", 0),
                            "third_party_cost_usd": 0.0}
    record["changes"] = record.get("refresh", {}).get("changes", [])
    record["canonical_facts"] = facts
    record["canonical_profile"] = {"schema_version": "fjordtrace-canonical-1",
                                   "organisation_number": org,
                                   **canonical, "availability": record.get("availability", {})}
    from .brief import build_brief
    brief = build_brief(record)
    if brief:
        record["summary"] = " ".join(section["text"] for section in brief)
    cited = [x["snapshot_id"] for x in record.get("claims", []) if x["field"] in ("legal_identity", "annual_accounts")]
    record["synthesis"] = {
        "schema_version": "fjordtrace-synthesis-1", "organisation_number": org,
        "sections": brief or [{"key": "overview", "title": "Source-backed profile",
                      "text": record.get("summary", ""),
                      "evidence_ids": sorted(set(cited))}],
        "what_changed": {"change_count": len(record["changes"]), "changes": record["changes"]},
        "unknowns": [field for field, state in record.get("availability", {}).items() if state != "available"],
        "generation": {"mode": "deterministic_zero_network", "llm_used": False, "new_facts_created": False},
    }
    record["profile"] = {"organisation_number": org, "legal_identity": record.get("legal_identity"),
                         "availability": record["availability"], "canonical_profile": record["canonical_profile"],
                         "claims": record["claims"], "evidence": record["evidence"], "summary": record.get("summary", "")}
    return record
