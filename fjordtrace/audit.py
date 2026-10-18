"""Deterministic, independent contract and evidence-integrity audit.

Checks protocol safety, never estimates Builderr recall or precision without a
hand-reviewed reference corpus. This does not replace the official evaluator.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import sqlite3
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from .core import STATES, FAMILIES, org_from, read_batch, valid_org


def run_audit(input_file: Path, output_file: Path, db_file: Path | None = None) -> dict:
    originals = read_batch(input_file)
    records = [json.loads(line) for line in output_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    errors = []
    findings = Counter()
    if len(originals) != len(records):
        errors.append(f"Input/output count differs: {len(originals)} vs {len(records)}")
    db = None
    if db_file and not db_file.is_file():
        errors.append("Requested evidence database does not exist")
    if db_file and db_file.is_file():
        db = sqlite3.connect(f"file:{db_file.resolve()}?mode=ro", uri=True)
        from .roles_archive import audit_archive_rows
        archive_errors, verified = audit_archive_rows(records, db_file)
        errors.extend(archive_errors)
        if verified:
            findings['roles_archive_rows_verified'] = verified
    for i, record in enumerate(records):
        org = str(record.get("organization_number", ""))
        if i >= len(originals) or org != originals[i]:
            errors.append(f"Row {i}: output company number not identical to input")
        if record.get("status") not in STATES:
            errors.append(f"Row {i}: invalid terminal state")
        for family in FAMILIES:
            if record.get("availability", {}).get(family) not in STATES:
                errors.append(f"Row {i}: invalid availability state {family}")
        snap = {x.get("snapshot_id"): x for x in record.get("source_snapshots", [])}
        if len(snap) != len(record.get("source_snapshots", [])):
            errors.append(f"Row {i}: duplicate snapshot identifier")
        if record.get("legal_identity") and not any(c.get("field")=="legal_identity" for c in record.get("claims", [])):
            errors.append(f"Row {i}: legal identity without source claim")
        for job in record.get("jobs", []):
            backing = [c for c in record.get("claims", []) if c.get("field") == "jobs" and c.get("value") == job]
            if not backing or not any(
                snap.get(c.get("snapshot_id"), {}).get("source_type") == "official_job_feed"
                or record.get("website_identity") == "exact_org_number_visible" for c in backing):
                errors.append(f"Row {i}: job published without exact employer evidence")
        if record.get("public_activity") and record.get("website_identity") != "exact_org_number_visible":
            errors.append(f"Row {i}: activity published without exact website identity")
        for ev in record.get("source_snapshots", []):
            sid = ev.get("snapshot_id")
            if not sid or not ev.get("retrieved_at") or not ev.get("url") or not ev.get("content_sha256"):
                errors.append(f"Row {i}: incomplete evidence metadata")
            if db:
                item = db.execute("SELECT content FROM snapshots WHERE organization_number=? AND id=?", (org,sid)).fetchone()
                if not item:
                    errors.append(f"Row {i}: snapshot missing from evidence DB")
                elif hashlib.sha256(item[0]).hexdigest() != ev.get("content_sha256"):
                    errors.append(f"Row {i}: snapshot content hash mismatch")
        for c in record.get("claims", []):
            findings["published_claims"] += 1
            if c.get("snapshot_id") not in snap:
                errors.append(f"Row {i}: claim with unbacked snapshot")
                continue
            ev = snap[c["snapshot_id"]]
            locator = c.get("source_locator", {})
            if db and locator.get("kind") == "json_path":
                item = db.execute("SELECT content FROM snapshots WHERE organization_number=? AND id=?", (org, c["snapshot_id"])).fetchone()
                if item:
                    try:
                        from .provenance import resolve_json_path
                        source_body = json.loads(item[0])
                        resolved = resolve_json_path(source_body, locator["path"])
                        if resolved != locator.get("source_value"):
                            errors.append(f"Row {i}: source locator does not resolve to recorded value")
                        if c.get("field") == "legal_identity":
                            from .core import fmt_address
                            entity_source = source_body if isinstance(source_body, dict) else {}
                            paths = {"name": "$.navn", "legal_form": "$.organisasjonsform.kode",
                                     "registered_address": "$.forretningsadresse", "industry": "$.naeringskode1.beskrivelse",
                                     "employees": "$.antallAnsatte", "registered_date": "$.registreringsdatoEnhetsregisteret",
                                     "activity": "$.aktivitet" if entity_source.get("aktivitet") else "$.vedtektsfestetFormaal"}
                            key = c.get("key")
                            expected_path = paths.get(key)
                            if (ev.get("source_type") != "official_register"
                                or str(entity_source.get("organisasjonsnummer", "")) != org
                                or expected_path != locator["path"]):
                                errors.append(f"Row {i}: legal identity source, company or field differs from claim")
                            else:
                                expected_value = fmt_address(resolved) if key == "registered_address" else resolved
                                if c.get("value") != expected_value or record.get("legal_identity", {}).get(key) != expected_value:
                                    errors.append(f"Row {i}: legal identity value differs from immutable registry source")
                        if ev.get("source_type") == "official_job_feed":
                            from .nav_jobs import extract_job, instant
                            links = c.get("identity_evidence_ids", [])
                            linked = db.execute("SELECT content FROM snapshots WHERE organization_number=? AND id=?", (org, links[0])).fetchone() if len(links) == 1 else None
                            subunit = json.loads(linked[0]) if linked else None
                            if links:
                                from .core import REG
                                meta = snap.get(links[0], {})
                                if (len(links) != 1 or meta.get("source_type") != "official_register"
                                    or meta.get("url") != REG + "/underenheter/" + c["value"].get("employer_orgnr", "")):
                                    errors.append(f"Row {i}: NAV employer relationship has the wrong official source")
                            if c.get("field") != "jobs" or extract_job(source_body, org, instant(ev["retrieved_at"]), subunit=subunit) != c.get("value"):
                                errors.append(f"Row {i}: job identity, status, date or title differs from NAV source")
                        if c.get("field") == "annual_accounts" and str(c.get("key", "")).startswith("financial:"):
                            if resolved != c.get("value", {}).get("amount"):
                                errors.append(f"Row {i}: financial amount differs from immutable source cell")
                            # Exact period and legal-entity scope must agree with
                            # the same array record as the amount, not another filing.
                            import re
                            match = re.match(r"\$\[(\d+)\]", locator["path"])
                            account = source_body[int(match.group(1))] if match else source_body
                            if (str(account.get("virksomhet", {}).get("organisasjonsnummer")) != org
                                or account.get("regnskapstype") not in (None, "SELSKAP")
                                or account.get("regnskapsperiode", {}).get("tilDato") != c.get("reporting_period")
                                or account.get("valuta") != c.get("value", {}).get("currency")):
                                errors.append(f"Row {i}: financial identity, scope, period or currency differs from source")
                        findings["resolved_json_locators"] += 1
                    except (ValueError, KeyError, TypeError, IndexError):
                        errors.append(f"Row {i}: invalid exact source locator")
            if c.get("source_url") != ev.get("url") or c.get("content_sha256") != ev.get("content_sha256"):
                errors.append(f"Row {i}: source metadata mismatched evidence")
            if not c.get("retrieved_at") or not c.get("selector") or c.get("identity_verified") is not True:
                errors.append(f"Row {i}: missing provenance/identity gate")
            if c.get("field") == "annual_accounts" and str(c.get("key", "")).startswith("financial:"):
                value = c.get("value")
                if not isinstance(value, dict) or not isinstance(value.get("amount"), (int,float)) or isinstance(value.get("amount"),bool) or not math.isfinite(value["amount"]):
                    errors.append(f"Row {i}: invalid financial amount")
                if not c.get("reporting_period") or not value.get("period_end") or c["reporting_period"] != value["period_end"]:
                    errors.append(f"Row {i}: financial reporting period missing or inconsistent")
                if ev.get("source_type") != "official_register":
                    errors.append(f"Row {i}: financial figure from non-official source")
                findings["financial_claims"] += 1
            if ev.get("source_type") == "company_website" and record.get("website_identity") != "exact_org_number_visible":
                errors.append(f"Row {i}: website facts without verified entity")
        findings["profiles_with_verified_legal_identity"] += record.get("availability",{}).get("legal_identity") == "available"
        findings["profiles_with_jobs"] += bool(record.get("jobs"))
        findings["profiles_with_activity"] += bool(record.get("public_activity"))
        findings["profiles_with_verified_site"] += record.get("website_identity")=="exact_org_number_visible"
        findings["profiles_with_financials"] += bool(record.get("annual_accounts",{}).get("figures"))
        findings["errors_reported"] += len(record.get("errors", []))
    if db:
        db.close()
    return {"valid": not errors, "input_count": len(originals), "output_count": len(records),
            "findings": dict(findings), "audit_errors": errors[:200], "audit_error_count": len(errors),
            "important_note": "This is a structural/evidence integrity audit, NOT an accuracy, recall, permission or official Builderr score."}


def main(argv=None):
    p=argparse.ArgumentParser(description="FjordTrace claim-level evidence and contract auditor")
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--db",type=Path)
    p.add_argument("--report",type=Path,required=True)
    args=p.parse_args(argv)
    report=run_audit(args.input,args.output,args.db)
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print(json.dumps(report,indent=2,ensure_ascii=False))
    return 0 if report["valid"] else 2

if __name__=="__main__":
    raise SystemExit(main())
