"""Resolve structural locators against the immutable bytes actually published."""
from __future__ import annotations
import json
import re


def resolve_json_path(body, path: str):
    if not path.startswith("$"):
        raise ValueError("Unsupported JSON locator")
    remaining = path[1:]
    value = body
    while remaining:
        match = re.match(r"(?:\.([A-Za-z_][A-Za-z_0-9]*)|\[(\d+)\])", remaining)
        if not match:
            raise ValueError("Locator is not an exact JSON path")
        key, index = match.groups()
        value = value[key] if key is not None else value[int(index)]
        remaining = remaining[match.end():]
    return value


def bind(record: dict, raw: list[tuple[str, bytes]]) -> None:
    from .core import digest, SiteParser
    bodies = dict(raw)
    snapshots = {ev["snapshot_id"]: ev for ev in record["source_snapshots"]}
    for sid, ev in snapshots.items():
        if sid not in bodies or digest(bodies[sid]) != ev["content_sha256"]:
            raise ValueError("Missing or mismatched immutable source bytes")
        parent = ev.get("derived_from_snapshot")
        if parent:
            upstream = json.loads(bodies[parent])
            rows = upstream["_embedded"]["enheter"]
            entity = json.loads(bodies[sid])
            if not any(row == entity and str(row.get("organisasjonsnummer")) == record["organization_number"] for row in rows):
                raise ValueError("Registry projection is absent from raw batch")
    for claim in record["claims"]:
        raw_body = bodies[claim["snapshot_id"]]
        selector = claim["selector"]
        if selector.startswith("$"):
            source_value = resolve_json_path(json.loads(raw_body), selector)
            claim["source_locator"] = {"kind": "json_path", "path": selector, "source_value": source_value}
            if snapshots[claim["snapshot_id"]]["source_type"] == "official_job_feed":
                from .nav_jobs import extract_job, instant
                links = claim.get("identity_evidence_ids", [])
                subunit = json.loads(bodies[links[0]]) if len(links) == 1 else None
                if links:
                    from .core import REG
                    link_meta = snapshots[links[0]]
                    if (len(links) != 1 or link_meta["source_type"] != "official_register"
                        or link_meta["url"] != REG + "/underenheter/" + claim["value"]["employer_orgnr"]):
                        raise ValueError("NAV employer relationship has the wrong official source")
                if extract_job(json.loads(raw_body), record["organization_number"],
                               instant(snapshots[claim["snapshot_id"]]["retrieved_at"]), subunit=subunit) != claim["value"]:
                    raise ValueError("NAV job differs from exact active source")
        elif selector == "html:visible_exact_orgnr":
            parser = SiteParser()
            parser.feed(raw_body.decode("utf-8", "replace"))
            from .siteintel import orgs_in_visible
            visible = " ".join(parser.parts)
            if orgs_in_visible(visible) != {record["organization_number"]}:
                raise ValueError("Missing exact website identity span")
            # This quotation is parsed visible text; the raw HTML remains stored.
            candidates = re.finditer(r"(?<!\d)(?:\d[ .-]{0,3}){8}\d(?!\d)", visible)
            match = next(m for m in candidates if re.sub(r"\D", "", m.group()) == record["organization_number"])
            claim["source_locator"] = {"kind": "html_visible_text", "quote": match.group(),
                                       "start": match.start(), "end": match.end()}
        else:
            # Typed extractors supply exact structured/element locators when available.
            claim.setdefault("source_locator", {"kind": "extraction_selector", "selector": selector,
                                                "exact_span_verified": False})

