"""Self-contained, mobile-responsive local evidence browser (no network/CDN)."""
import html
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

STYLE = """
:root{color-scheme:light;--ink:#182334;--muted:#667385;--line:#e2e7ed;--bg:#f5f7f9;--card:#fff;--blue:#155eef}
*{box-sizing:border-box}body{margin:0;background:var(--bg);font-family:system-ui,-apple-system,Segoe UI,sans-serif;color:var(--ink);line-height:1.5}
header{background:#fff;border-bottom:1px solid var(--line);padding:22px max(20px,calc((100vw - 1040px)/2))}h1{margin:0;font-size:1.5rem;letter-spacing:-.03em}
main{max-width:1040px;margin:24px auto;padding:0 16px}small,.muted{color:var(--muted)}
.search{width:100%;padding:14px 16px;border:1px solid #bbc4cf;border-radius:11px;font:inherit;margin-bottom:18px;background:white}
article{border:1px solid var(--line);border-radius:15px;background:var(--card);margin-bottom:16px;padding:22px;box-shadow:0 1px 3px #0012}
.top{display:flex;gap:12px;align-items:flex-start;justify-content:space-between}h2{font-size:1.16rem;margin:0 0 6px}h3{font-size:.88rem;text-transform:uppercase;letter-spacing:.06em;color:#526171;margin:18px 0 5px}
.badge{font-size:.74rem;border-radius:999px;background:#e9eef8;padding:3px 10px;white-space:nowrap}.available{background:#e5f5e8;color:#135e35}
.claim{padding:8px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere;word-break:break-word}.claim b{display:inline-block;min-width:180px;font-weight:550}.claim a{font-size:.82rem;color:var(--blue)}
a{color:var(--blue)}summary{cursor:pointer;padding:10px 0;color:#273955}.meta{font-size:.75rem;color:var(--muted)}
footer{padding:30px;text-align:center;color:var(--muted)}
@media(max-width:600px){article{padding:15px}.claim b{display:block;min-width:0}.top{flex-wrap:wrap}.search{font-size:16px}}
.pick{display:inline-flex;align-items:center;gap:8px;padding:10px;cursor:pointer}.pick input{width:18px;height:18px}
.comparison{background:white;border:1px solid var(--line);border-radius:15px;padding:16px;margin-bottom:20px}.comparison h2{margin:0}button{font:inherit;padding:9px 14px;border:1px solid #bbc4cf;background:white;border-radius:8px;cursor:pointer}button:focus-visible,input:focus-visible,summary:focus-visible,a:focus-visible{outline:3px solid #155eef;outline-offset:3px}
.table-scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;table-layout:fixed}caption{text-align:left;color:var(--muted);padding:12px 0}th,td{text-align:left;vertical-align:top;padding:12px;border-bottom:1px solid var(--line);overflow-wrap:anywhere}th:first-child{width:22%}td p{margin:0 0 8px}.table-scroll:focus-visible{outline:3px solid #155eef}
.paging{display:flex;gap:12px;align-items:center;margin:16px 0;flex-wrap:wrap}
@media(max-width:600px){th,td{padding:8px;font-size:.85rem}.comparison{padding:10px}.pick{padding-left:0}table{min-width:0}thead tr,tbody tr{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr)}th:first-child{width:auto}thead th:first-child,tbody th{grid-column:1/-1}tbody th{background:var(--bg)}}
"""

def h(s):
    return html.escape(str(s), quote=True)


def url_link(s):
    try:
        p=urlsplit(s)
        if p.scheme == "https" and p.hostname and not p.username and not p.password and p.port in (None,443):
            return f'<a href="{h(s)}" target="_blank" rel="noopener noreferrer">source ↗</a>'
    except (ValueError, TypeError):
        pass
    return '<span class="muted">no public link</span>'


def stringify(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def comparison_record(record):
    """Descriptive comparison of published claims; no ranking or imputed values."""
    claims=record.get('claims',[])
    snapshots={e['snapshot_id']:e for e in record.get('source_snapshots',[])}
    def cell(claim, text=None):
        sources=[{'url':claim.get('source_url',''),'retrieved':claim.get('retrieved_at',''),
                  'hash':claim.get('content_sha256','')[:12],'label':'Source'}]
        for eid in claim.get('identity_evidence_ids',[]):
            ev=snapshots.get(eid)
            if ev and ev.get('url')!=claim.get('source_url'):
                sources.append({'url':ev['url'],'retrieved':ev.get('retrieved_at',''),
                                'hash':ev.get('content_sha256','')[:12],'label':'Identity source'})
        item={'text':stringify(claim.get('value')) if text is None else text,'sources':sources}
        if claim.get('field')=='jobs' and isinstance(claim.get('value'),dict):
            item['public_url']=claim['value'].get('url')
        return item
    def one(field,key):
        found=[c for c in claims if c.get('field')==field and c.get('key')==key]
        return found[0] if len(found)==1 else None
    cells={}
    for key,label in [('name','Legal name'),('industry','Registered industry'),('employees','Registered employees')]:
        c=one('legal_identity',key)
        if c:cells[label]=[cell(c)]
    money=[c for c in claims if c.get('field')=='annual_accounts' and c.get('key','').startswith('financial:')
           and isinstance(c.get('value'),dict) and isinstance(c['value'].get('period_end'),str)]
    latest=max((c['value']['period_end'] for c in money),default=None)
    for metric,label in [('revenue','Revenue'),('net_profit','Annual result'),('assets','Assets')]:
        found=[c for c in money if c['key'].endswith(':'+metric) and c['value']['period_end']==latest]
        if len(found)!=1:continue
        c=found[0];v=c['value'];amount=v.get('amount')
        if type(amount) not in (int,float) or not math.isfinite(amount):continue
        cells[label]=[cell(c,f"{amount:,} {v.get('currency') or 'currency not reported'} (unit: {v.get('unit') or 'not reported'}); period ending {latest}")]
    for code,label in [('DAGL','Recorded chief executive'),('LEDE','Recorded chair')]:
        found=[c for c in claims if c.get('field')=='leadership' and isinstance(c.get('value'),dict) and c['value'].get('role_code')==code]
        if found:cells[label]=[cell(c,f"{c['value'].get('name','')} — {c['value'].get('role','')}") for c in found]
    c=one('website','verified_site_identity')
    if c:cells['Verified website']=[cell(c)]
    for field,label,date in [('jobs','Supported job records','posted'),('public_activity','Company-site publications','published')]:
        found=[c for c in claims if c.get('field')==field and isinstance(c.get('value'),dict)]
        if found:cells[label]=[cell(c,f"{c['value'].get('title','')} ({c['value'].get(date,'date not reported')})") for c in found]
    return {'name':(record.get('legal_identity') or {}).get('name') or record.get('organization_number','Unknown company'),
            'org':record.get('organization_number',''),'cells':cells}


COMPARISON_SCRIPT = """
const profiles=JSON.parse(document.getElementById('comparison-data').textContent),chosen=new Set();
const templates=[...document.querySelectorAll('template[data-search]')],pageSize=20;let page=0;
const status=document.getElementById('comparison-status'),panel=document.getElementById('comparison-table');
const fields=['Legal name','Registered industry','Registered employees','Revenue','Annual result','Assets','Recorded chief executive','Recorded chair','Verified website','Supported job records','Company-site publications'];
function node(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;}
function updateComparison(){
 const picks=[...chosen].map(i=>({...profiles[i],index:i}));panel.replaceChildren();
 document.querySelectorAll('.compare-pick').forEach(e=>{e.checked=chosen.has(Number(e.value));e.disabled=chosen.size===2&&!e.checked;});
 status.textContent=picks.length===2?'Two companies selected.':picks.length===1?picks[0].name+' selected. Select one more company.':'Select two companies to compare supported facts.';
 if(picks.length!==2)return;
 const table=node('table'),caption=node('caption','Check periods, currencies and units before comparing amounts. Missing claims are unknown, not zero. Job and publication lists may be incomplete.');table.append(caption);
 const head=node('thead'),hr=node('tr');let th=node('th','Supported information');th.scope='col';hr.append(th);
 picks.forEach(p=>{const t=node('th',p.name+' · '+p.org);t.scope='col';const remove=node('button','Remove '+p.name);remove.type='button';remove.addEventListener('click',()=>{chosen.delete(p.index);updateComparison();});t.append(node('br'),remove);hr.append(t);});head.append(hr);table.append(head);
 const body=node('tbody');fields.forEach(label=>{const tr=node('tr'),t=node('th',label);t.scope='row';tr.append(t);
 picks.forEach(p=>{const td=node('td'),values=p.cells[label];
 if(!values)td.append(node('p','No supported claim in this profile.'));
 else values.forEach(v=>{td.append(node('p',v.text));if(v.public_url){try{const u=new URL(v.public_url);if(u.protocol==='https:'&&!u.username&&!u.password&&(!u.port||u.port==='443')){const a=node('a','Public posting ↗');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';td.append(a);}}catch{}}v.sources.forEach(s=>{const meta=node('div');meta.className='meta';
 meta.append(node('span','Checked '+s.retrieved+' · '));try{const u=new URL(s.url);if(u.protocol==='https:'&&!u.username&&!u.password&&(!u.port||u.port==='443')){const a=node('a',s.label+' ↗');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';meta.append(a);}}catch{}
 meta.append(node('span',' · sha256 prefix '+s.hash));td.append(meta);});});tr.append(td);});body.append(tr);});table.append(body);panel.append(table);
}
function wirePicks(){document.querySelectorAll('.compare-pick').forEach(e=>e.addEventListener('change',()=>{const i=Number(e.value);if(e.checked&&chosen.size<2)chosen.add(i);else chosen.delete(i);updateComparison();}));}
document.getElementById('clear-comparison').addEventListener('click',()=>{chosen.clear();updateComparison();});
function renderProfiles(){const q=document.getElementById('search').value.trim().toLowerCase(),matches=templates.filter(t=>t.dataset.search.includes(q));
 const pages=Math.max(1,Math.ceil(matches.length/pageSize));page=Math.min(page,pages-1);const host=document.getElementById('profiles');host.replaceChildren();
 matches.slice(page*pageSize,(page+1)*pageSize).forEach(t=>host.append(t.content.cloneNode(true)));wirePicks();updateComparison();
 document.getElementById('search-status').textContent=matches.length+' matching profiles';document.getElementById('page-status').textContent='Page '+(page+1)+' of '+pages;
 document.getElementById('previous-page').disabled=page===0;document.getElementById('next-page').disabled=page===pages-1;}
document.getElementById('search').addEventListener('input',()=>{page=0;renderProfiles();});
document.getElementById('previous-page').addEventListener('click',()=>{page--;renderProfiles();});
document.getElementById('next-page').addEventListener('click',()=>{page++;renderProfiles();});renderProfiles();
"""


def generate(jsonl: Path, dest: Path):
    sections=[];comparison=[]
    for i, line in enumerate(jsonl.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        c=json.loads(line)
        comparison.append(comparison_record(c))
        legal=c.get('legal_identity') or {}
        title=legal.get('name') or c.get('organization_number') or 'Unknown company'
        status=c.get('status','failed')
        claims=c.get('claims',[])
        grouped={}
        for claim in claims:
            grouped.setdefault(claim.get('field','other'),[]).append(claim)
        facts=[]
        for field, items in grouped.items():
            chunks=[]
            for claim in items:
                src=claim.get('source_url','')
                chunks.append(f'<div class="claim"><b>{h(claim.get("key",""))}</b> {h(stringify(claim.get("value")))}<div class="meta">{h(claim.get("retrieved_at",""))} · {h(claim.get("reporting_period") or "not period-specific")} · {url_link(src)} · sha256 prefix {h((claim.get("content_sha256") or "")[:12])}</div></div>')
            label='Registered roles' if field=='leadership' else field.replace('_',' ')
            facts.append(f'<section><h3>{h(label)}</h3>{"".join(chunks)}</section>')
        unknown=''.join(f'<div class="claim"><b>{h(k)}</b> {h(v)}</div>' for k,v in c.get('availability',{}).items() if v!='available')
        changes=''.join(f'<div class="claim">{h(it.get("change_type"))}: {h(it.get("field"))} / {h(it.get("key"))}</div>' for it in c.get('refresh',{}).get('changes',[]))
        search=h(title+' '+str(c.get('organization_number',''))).lower()
        sections.append(f'''<template data-search="{search}"><article><div class="top"><div><h2>{h(title)}</h2><small>{h(c.get('organization_number',''))}</small></div><span class="badge {'available' if status=='available' else ''}">{h(status)}</span></div><label class="pick"><input class="compare-pick" type="checkbox" value="{len(comparison)-1}" aria-controls="comparison-table"> Compare {h(title)}</label>
<p>{h(c.get('summary',''))}</p><details><summary>Verified claims ({len(claims)})</summary>{''.join(facts) or '<p class="muted">No published claims</p>'}</details>
<details><summary>Unknown / blocked fields</summary>{unknown or '<p class="muted">No unavailable fields</p>'}</details>
<details><summary>Refresh changes ({len(c.get('refresh',{}).get('changes',[]))})</summary>{changes or '<p class="muted">No material change detected</p>'}</details></article></template>''')
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload=json.dumps(comparison,ensure_ascii=False).replace('<','\\u003c')
    dest.write_text(f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FjordTrace company evidence</title><style>{STYLE}</style></head>
<body><header><h1>FjordTrace</h1><div class="muted">Evidence-first Norwegian company profiles · {len(sections)} input results</div></header><main><label for="search">Search profiles by organisation number or name</label><input id="search" class="search" type="search" placeholder="Search companies" autocomplete="off" aria-label="Search companies"><p id="search-status" role="status">{len(sections)} matching profiles</p><section class="comparison" aria-labelledby="compare-heading"><div class="top"><h2 id="compare-heading">Compare companies</h2><button id="clear-comparison" type="button">Clear selections</button></div><p id="comparison-status" role="status"></p><div id="comparison-table" class="table-scroll" tabindex="0" role="region" aria-label="Company comparison"></div></section><div class="paging"><button id="previous-page" type="button">Previous page</button><span id="page-status" role="status"></span><button id="next-page" type="button">Next page</button></div><div id="profiles"></div>{''.join(sections)}<noscript>Enable JavaScript to search, browse and compare this local report.</noscript></main><footer>Verify primary sources. Missing data is not zero. Offline fixture reports are not real company research.</footer><script id="comparison-data" type="application/json">{payload}</script><script>{COMPARISON_SCRIPT}</script></body></html>''',encoding='utf-8')
