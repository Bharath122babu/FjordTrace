"""Self-contained, mobile-responsive local evidence browser (no network/CDN)."""
import html
import json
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
"""

def h(s):
    return html.escape(str(s), quote=True)


def url_link(s):
    try:
        if urlsplit(s).scheme == "https":
            return f'<a href="{h(s)}" target="_blank" rel="noopener noreferrer">source ↗</a>'
    except (ValueError, TypeError):
        pass
    return '<span class="muted">no public link</span>'


def stringify(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def generate(jsonl: Path, dest: Path):
    sections=[]
    for i, line in enumerate(jsonl.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        c=json.loads(line)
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
                chunks.append(f'<div class="claim"><b>{h(claim.get("key",""))}</b> {h(stringify(claim.get("value")))}<div class="meta">{h(claim.get("retrieved_at",""))} · {h(claim.get("reporting_period") or "not period-specific")} · {url_link(src)} · sha256 {h((claim.get("content_sha256") or "")[:12])}</div></div>')
            facts.append(f'<section><h3>{h(field.replace("_"," "))}</h3>{"".join(chunks)}</section>')
        unknown=''.join(f'<div class="claim"><b>{h(k)}</b> {h(v)}</div>' for k,v in c.get('availability',{}).items() if v!='available')
        changes=''.join(f'<div class="claim">{h(it.get("change_type"))}: {h(it.get("field"))} / {h(it.get("key"))}</div>' for it in c.get('refresh',{}).get('changes',[]))
        search=h(title+' '+str(c.get('organization_number',''))).lower()
        sections.append(f'''<article data-search="{search}"><div class="top"><div><h2>{h(title)}</h2><small>{h(c.get('organization_number',''))}</small></div><span class="badge {'available' if status=='available' else ''}">{h(status)}</span></div>
<p>{h(c.get('summary',''))}</p><details><summary>Verified claims ({len(claims)})</summary>{''.join(facts) or '<p class="muted">No published claims</p>'}</details>
<details><summary>Unknown / blocked fields</summary>{unknown or '<p class="muted">No unavailable fields</p>'}</details>
<details><summary>Refresh changes ({len(c.get('refresh',{}).get('changes',[]))})</summary>{changes or '<p class="muted">No material change detected</p>'}</details></article>''')
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FjordTrace company evidence</title><style>{STYLE}</style></head>
<body><header><h1>FjordTrace</h1><div class="muted">Evidence-first Norwegian company profiles · {len(sections)} input results</div></header><main><label for="search">Search profiles by organisation number or name</label><input id="search" class="search" type="search" placeholder="Search companies" autocomplete="off" aria-label="Search companies">{''.join(sections)}</main><footer>Verify primary sources. Missing data is not zero. Offline fixture reports are not real company research.</footer><script>document.getElementById('search').addEventListener('input',function(){{let q=this.value.trim().toLowerCase();document.querySelectorAll('article[data-search]').forEach(function(a){{a.hidden=!a.dataset.search.includes(q)}})}})</script></body></html>''',encoding='utf-8')
