"""Readable, cited sections derived solely from already-published canonical facts."""
from __future__ import annotations
import math


def build_brief(record: dict) -> list[dict]:
    facts = [f for f in record.get('canonical_facts', []) if f.get('availability') == 'available']
    sections = []
    def rows(field):
        return [f for f in facts if f.get('source_field') == field]
    def keyed(field, key):
        return next((f for f in rows(field) if f.get('canonical_field') == field+'.'+key), None)
    def section(key, title, parts):
        used = [fact for _, fact in parts]
        if not parts: return
        sections.append({'key':key,'title':title,'text':' '.join(text for text,_ in parts),
            'source_fields':list(dict.fromkeys(f['canonical_field'] for f in used)),
            'evidence_ids':list(dict.fromkeys(e for f in used for e in f.get('evidence_ids', [])))})

    identity=[]
    name=keyed('legal_identity','name')
    if name: identity.append((f"{name['value']} is the legal company anchored to organisation number {record['organization_number']}.",name))
    for key,label in [('industry','Registered industry'),('activity','Registered activity'),
                      ('registered_purpose','Registered purpose'),('employees','Registered employee count')]:
        fact=keyed('legal_identity',key)
        if fact:
            value=fact['value']
            if isinstance(value,list):value='; '.join(map(str,value))
            text=str(value)
            # Long registry narratives remain inspectable as full claims.
            text=text[:600]+('…' if len(text)>600 else '')
            identity.append((f'{label}: {text}.',fact))
    section('company','Company and activity',identity)

    money=[]
    monetary=[f for f in rows('annual_accounts') if f.get('canonical_field','').startswith('annual_accounts.financial:') and isinstance(f.get('value'),dict)]
    periods=[f['value'].get('period_end') for f in monetary if isinstance(f['value'].get('period_end'),str)]
    latest=max(periods) if periods else None
    for metric,label in [('revenue','Revenue'),('operating_profit','Operating result'),('net_profit','Annual result'),('assets','Assets')]:
        candidates=[f for f in monetary if f['value'].get('period_end')==latest and f['canonical_field'].endswith(':'+metric)]
        if len(candidates)!=1:continue
        fact=candidates[0];value=fact['value'];amount=value.get('amount')
        if type(amount) not in (int,float) or not math.isfinite(amount):continue
        currency=value.get('currency') or 'currency not reported'
        unit=value.get('unit') or 'unit not reported'
        money.append((f'{label}: {amount:,} {currency} (unit: {unit}), as reported for the period ending {latest}.',fact))
    section('accounts','Latest supported accounts',money)

    leaders=[]
    people=[f for f in rows('leadership') if isinstance(f.get('value'),dict)]
    people.sort(key=lambda f: ({'DAGL':0,'LEDE':1}.get((f.get('value') or {}).get('role_code'),2),str((f.get('value') or {}).get('name',''))))
    for fact in people[:3]:
        value=fact.get('value')
        if isinstance(value,dict) and value.get('name') and value.get('role'):
            leaders.append((f"{value['name']} is recorded as {value['role']}.",fact))
    section('people','Recorded leadership',leaders)

    signals=[]
    website=keyed('website','verified_site_identity')
    if website:signals.append((f"Verified company website: {website['value']}.",website))
    for field,label in [('jobs','Job record'),('public_activity','Company-site publication')]:
        for fact in rows(field)[:2]:
            value=fact.get('value')
            if isinstance(value,dict) and value.get('title'):
                date=value.get('posted') or value.get('published') or 'date not reported'
                signals.append((f"{label}: {value['title']} ({date}); check the cited source for status and context.",fact))
    section('signals','Website and public records',signals)
    return sections
