#!/usr/bin/env python3
"""Dev-time generator for the static SEO pages (counties, blog, data).
Reads the county data embedded in index.html and writes plain HTML files.
No build step on Vercel: run this locally, commit the output.
Usage: python3 tools/build_pages.py
"""
import json, re, os, html, csv, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://www.kenyaconnectivitymap.co.ke'
TODAY = datetime.date.today().isoformat()
src = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read().split('\n')

def var_json(name):
    for l in src:
        m = re.match(r'\s*var\s+' + name + r'\s*=\s*', l)
        if m:
            return json.loads(l[m.end():].strip().rstrip(';').split(';//')[0].split('; //')[0])
    raise SystemExit('missing ' + name)

geo = var_json('KENYA_GEOJSON')
counts = var_json('SCHOOLS_COUNTS')
dlp = var_json('DLP_DATA')
emp = var_json('EMPLOYMENT_DATA')
out = var_json('KPLC_OUTAGES')  # written by tools/kplc_outages.py
OUTM = out.pop('_meta')
def norm(s): return re.sub(r'[^a-z]', '', s.lower())
def disp(n): return n.replace('-', ' ')
P = sorted([f['properties'] for f in geo['features']], key=lambda p: -p['composite'])
for i, p in enumerate(P): p['rank'] = i + 1
def slug(n): return re.sub(r'[^a-z0-9]+', '-', n.lower().replace("'", '')).strip('-')
for p in P: p['slug'] = slug(p['county'])
def _by(d):
    m = {norm(k): v for k, v in d.items()}
    out = {p['county']: m[norm(p['county'])] for p in P}
    assert len(out) == 47, 'lookup mismatch'
    return out
DLP, EMP = _by(dlp), _by(emp)
OUT = _by(out)
_MN = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
def longdate(d): y, m, dd = d.split('-'); return f"{int(dd)} {_MN[int(m) - 1]} {y}"
OUT_PERIOD = f"{longdate(OUTM['start'])} and {longdate(OUTM['end'])}"

# Latest KPLC notice (rows from tools/kplc_outages.py) for the weekly list.
_ROWS_CSV = os.path.join(ROOT, 'data-raw', 'kplc_planned_outages.csv')
_ROWS = list(csv.DictReader(open(_ROWS_CSV, encoding='utf-8'))) if os.path.exists(_ROWS_CSV) else []
_N0 = json.load(open(os.path.join(ROOT, 'data-raw', 'kplc-notices', 'index.json'), encoding='utf-8'))['notices'][0]
_nd = re.search(r'(\d{2})\.(\d{2})\.(\d{4})', _N0['title'])
NOTICE_DATE = f"{_nd.group(3)}-{_nd.group(2)}-{_nd.group(1)}" if _nd else ''
WEEK = sorted([r for r in _ROWS if _N0['id'] in r['source_pdf'] and r['outage_date'] >= TODAY],
              key=lambda r: (r['outage_date'], r['county'] or 'zz', r['start']))
_DOW = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
def dayname(d): dd = datetime.date.fromisoformat(d); return f"{_DOW[dd.weekday()]} {dd.day} {_MN[dd.month - 1]}"
def t12(t):
    if not t: return ''
    h, m = map(int, t.split(':')); return f"{h % 12 or 12}{':%02d' % m if m else ''}{'am' if h < 12 else 'pm'}"
def tcase(x):
    x = re.sub(r"\s+", ' ', x.title()).strip()
    return re.sub(r"\b(Of|And|The|To|At)\b", lambda m: m.group(1).lower(), re.sub(r"(?<=\w)['’]S\b", "'s", x))
def win_txt(r): return f"{t12(r['start'])} to {t12(r['end'])}" if r['start'] and r['end'] else 'time not stated'
WK_JS = """<script>(function(){var t=new Date(),d=t.getFullYear()+'-'+('0'+(t.getMonth()+1)).slice(-2)+'-'+('0'+t.getDate()).slice(-2);
document.querySelectorAll('[data-day]').forEach(function(e){if(e.getAttribute('data-day')<d)e.remove()});
document.querySelectorAll('[data-wk]').forEach(function(s){if(!s.querySelector('[data-day]')){var n=s.querySelector('.wk-none');if(n)n.hidden=false;var l=s.querySelector('.wk-live');if(l)l.remove()}});
var q=document.getElementById('wkq');if(q)q.addEventListener('input',function(){var v=q.value.toLowerCase().trim();document.querySelectorAll('.wk li').forEach(function(li){li.hidden=!!v&&li.textContent.toLowerCase().indexOf(v)<0});
document.querySelectorAll('.wkday').forEach(function(s){s.hidden=!s.querySelector('li:not([hidden])')})})})();</script>"""
def rank_by(key, skip_flag=False):
    xs = [p for p in P if not (skip_flag and p['speed_flag'])]
    xs.sort(key=lambda p: -p[key])
    return {p['county']: i + 1 for i, p in enumerate(xs)}
R_INT, R_ELEC, R_TOW, R_SPD = rank_by('internet_ind'), rank_by('elec_pct'), rank_by('towers_density'), rank_by('speed_dl', True)
NAT_INT, NAT_ELEC = 35.0, 38.7
TIER_TXT = {'High': 'High', 'Medium': 'Medium', 'Low': 'Low', 'Critical': 'lowest'}
esc = html.escape
def ordinal(n): return '%d%s' % (n, 'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th'))

CSS = """:root{--bg:#080d18;--surface:#0e1525;--surface2:#151f35;--border:rgba(255,255,255,.1);--text:#dce8f5;--dim:#9db0c5;--accent:#00c8f0}
*{box-sizing:border-box;margin:0;padding:0}body{background:var(--bg);color:var(--text);font:17px/1.65 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}
a{color:var(--accent)}header.site{display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center;padding:14px 16px;border-bottom:1px solid var(--border);background:var(--surface)}
header.site a.brand{color:var(--text);font-weight:700;text-decoration:none;margin-right:auto}header.site a.brand span{color:var(--accent)}
header.site nav a{color:var(--dim);text-decoration:none;margin-left:16px;font-size:15px}header.site nav a:hover{color:var(--text)}
main{max-width:760px;margin:0 auto;padding:28px 16px 56px}h1{font-size:clamp(26px,5vw,36px);line-height:1.2;margin-bottom:12px}
h2{font-size:22px;margin:32px 0 10px}p{margin:0 0 16px}.lede{color:var(--dim);font-size:18px}.crumbs{font-size:14px;color:var(--dim);margin-bottom:14px}
.cta{display:inline-block;background:var(--accent);color:#04202a;font-weight:700;padding:10px 18px;border-radius:8px;text-decoration:none;margin:6px 0 18px}
table{width:100%;border-collapse:collapse;margin:12px 0 20px;font-size:15px}th,td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--border)}th{color:var(--dim);font-weight:600}
.wrap{overflow-x:auto}.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin:14px 0 22px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px}.card b{display:block;font-size:24px;color:var(--accent)}.card small{color:var(--dim)}
ul.plain{list-style:none;columns:2;gap:20px}ul.plain li{margin-bottom:6px}.pn{display:flex;justify-content:space-between;gap:12px;margin-top:28px;font-size:15px}
footer.site{border-top:1px solid var(--border);padding:22px 16px;text-align:center;color:var(--dim);font-size:14px}footer.site a{margin:0 8px}
.src{font-size:14px;color:var(--dim)}.post-meta{color:var(--dim);font-size:14px;margin-bottom:20px}.hero{margin:0 0 22px}.hero img{width:100%;height:auto;aspect-ratio:1200/630;object-fit:cover;border-radius:10px;display:block;background:var(--surface2)}
.hero figcaption{font-size:13px;color:var(--dim);margin-top:6px}.toc{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px 18px;margin:0 0 24px;font-size:15px}
.toc b{display:block;margin-bottom:6px}.toc ol{margin-left:20px}.toc li{margin-bottom:3px}h3{font-size:18px;margin:18px 0 6px}
.posts{display:grid;grid-template-columns:repeat(3,1fr);gap:22px;margin-top:22px}.pc{display:flex;flex-direction:column;background:var(--surface);border:1px solid var(--border);border-radius:12px;overflow:hidden}
.pc>a{display:block}.pc img{width:100%;height:auto;aspect-ratio:1200/630;object-fit:cover;display:block;background:var(--surface2)}.pc .pb{padding:14px 16px 16px}
.pc h2{margin:0 0 4px;font-size:18px;line-height:1.3}.pc h2 a{text-decoration:none}.pc p{margin:0;font-size:15px}.pc .post-meta{margin:2px 0 8px}main.wide{max-width:1080px}.related{margin-top:34px}.related ul{margin-left:20px}
.hb{margin:16px 0 6px}.hb .r{display:grid;grid-template-columns:112px 1fr 48px;align-items:center;gap:8px;font-size:14px;margin:4px 0}
.hb .t{height:13px;background:var(--surface2);border-radius:3px;position:relative}.hb .f{height:100%;background:#fb923c;border-radius:3px}.hb .r.me .f{background:var(--accent)}.hb .r.me{font-weight:700}
.hb .n{text-align:right;color:var(--dim);font-variant-numeric:tabular-nums}.hb .avg{position:absolute;top:-4px;bottom:-4px;border-left:2px dashed var(--text);opacity:.55}
.key{font-size:13px;color:var(--dim);margin:0 0 14px}.key i{display:inline-block;width:14px;border-top:2px dashed var(--text);opacity:.6;vertical-align:middle;margin:0 4px 0 0}
.vc{display:flex;align-items:flex-end;gap:2px;height:190px;border-bottom:1px solid var(--border);margin-top:16px}.vc div{flex:1;background:#fb923c;border-radius:2px 2px 0 0;min-width:3px}.vc div.hi{background:var(--accent)}
.vl{position:relative;height:22px;font-size:12px;color:var(--dim)}.vl span{position:absolute;top:3px;white-space:nowrap}
details.more{margin:6px 0 18px}details.more summary{cursor:pointer;color:var(--accent);font-size:15px}
.wkday h3{margin-top:22px}.wk{list-style:none}.wk li{padding:9px 0;border-bottom:1px solid var(--border);font-size:15px}.wk li b{color:var(--accent)}.wk details{font-size:14px;color:var(--dim);margin-top:4px}.wk summary{cursor:pointer}
.wkq{width:100%;padding:10px 12px;border-radius:8px;border:1px solid var(--border);background:var(--surface);color:var(--text);font:inherit;margin:6px 0 4px}
@media(max-width:900px){.posts{grid-template-columns:repeat(2,1fr)}}@media(max-width:560px){ul.plain{columns:1}.posts{grid-template-columns:1fr}}"""

GA_TAG = "<!-- Google tag (gtag.js) -->\n<script async src=\"https://www.googletagmanager.com/gtag/js?id=G-PGGQ0DJ427\"></script>\n<script>\nwindow.dataLayer = window.dataLayer || [];\nfunction gtag(){dataLayer.push(arguments);}\ngtag('js', new Date());\ngtag('config', 'G-PGGQ0DJ427');\n</script>\n"

def page(path, title, desc, body, jsonld=None, og_type='website', img=None, extra_head='', wide=False):
    SUF = ' | Kenya Connectivity Map'
    t0 = title[:-len(SUF)] if title.endswith(SUF) else title
    title = t0 + SUF if len(t0 + SUF) <= 65 else t0
    url = SITE + '/' + path.strip('/') + ('/' if path.strip('/') else '')
    img = img or SITE + '/social-preview.png'
    ld = ''.join('<script type="application/ld+json">%s</script>\n' % json.dumps(j, ensure_ascii=False) for j in (jsonld or []))
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
{GA_TAG}<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="author" content="Paul Wamocha">
<link rel="canonical" href="{url}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:site_name" content="Kenya Connectivity Map">
<meta property="og:locale" content="en_KE">
<meta property="og:image" content="{img}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{img}">
<meta name="theme-color" content="#080d18">
{extra_head}
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
{ld}<style>{CSS}</style>
</head>
<body>
<header class="site"><a class="brand" href="/">Kenya <span>Connectivity</span> Map</a>
<nav><a href="/">Map</a><a href="/counties/">Counties</a><a href="/power-outages/">Outages</a><a href="/blog/">Blog</a><a href="/data/">Data</a></nav></header>
<main{' class="wide"' if wide else ''}>
{body}
</main>
<footer class="site"><a href="/">Interactive map</a><a href="/counties/">All 47 counties</a><a href="/power-outages/">Planned power outages</a><a href="/blog/">Blog</a><a href="/data/">Data and sources</a><p style="margin-top:10px">Built by <a href="https://paulwamocha.work">Paul Wamocha</a></p></footer>
</body>
</html>
"""
    d = os.path.join(ROOT, path.strip('/'))
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'index.html'), 'w', encoding='utf-8', newline='\n').write(doc)
    return url

def crumbs(items):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(items)]}

urls = []  # (url, lastmod, priority)

# ---------- county pages ----------
def county_page(i, p):
    c = disp(p['county']); s = p['slug']; ck = p['county']
    sc = counts.get(ck, [0, 0, 0]); tot_sch = sum(sc)
    d = DLP[ck]; e = EMP[ck]; o = OUT[ck]
    para1 = (f"{c} ranks {ordinal(p['rank'])} of 47 counties on my composite connectivity score, at {p['composite']:.1f} out of 100. "
             f"That puts it in the {TIER_TXT[p['tier']]} tier.")
    cmp_i = 'above' if p['internet_ind'] >= NAT_INT else 'below'
    para2 = (f"{p['internet_ind']:.1f}% of people in {c} use the internet. The national figure on this map is {NAT_INT:.0f}%, so the county sits {cmp_i} it, "
             f"in {ordinal(R_INT[ck])} place nationally. Electricity access is {p['elec_pct']:.1f}% against a national {NAT_ELEC}%, which ranks {ordinal(R_ELEC[ck])}.")
    if p['speed_flag']:
        spd = (f"I flag the speed figure for {c}. A handful of Starlink users can pull a county average up, so I leave {c} out of the speed ranking and read its tower density instead.")
    else:
        spd = (f"Average mobile download speed is {p['speed_dl']:.1f} Mbps, {ordinal(R_SPD[ck])} of the 46 counties with an unflagged speed figure. "
               f"Tower density is {p['towers_density']:,.1f} per 100 km², which ranks {ordinal(R_TOW[ck])}.")
    rows = [("Composite score", f"{p['composite']:.1f} / 100", f"{ordinal(p['rank'])} of 47", "Weighted blend of the four layers below"),
            ("Internet usage", f"{p['internet_ind']:.1f}%", f"{ordinal(R_INT[ck])} of 47", "KNBS / 2022 KDHS"),
            ("Electricity access", f"{p['elec_pct']:.1f}%", f"{ordinal(R_ELEC[ck])} of 47", "2019 Population and Housing Census"),
            ("Cell towers per 100 km²", f"{p['towers_density']:,.1f}", f"{ordinal(R_TOW[ck])} of 47", "OpenCelliD, Mar 2026"),
            ("Average download speed", "Flagged" if p['speed_flag'] else f"{p['speed_dl']:.1f} Mbps", "n/a" if p['speed_flag'] else f"{ordinal(R_SPD[ck])} of 46", "Ookla Speedtest Intelligence, Q1 2026"),
            ("Planned outage hours, 12 months", f"{o['h']:,.0f} h", f"{ordinal(o['rh'])} most of 47", "KPLC weekly maintenance notices")]
    trs = ''.join(f"<tr><td>{esc(a)}</td><td><strong>{esc(b)}</strong></td><td>{esc(r)}</td><td class='src'>{esc(sr)}</td></tr>" for a, b, r, sr in rows)
    extra = ''
    if tot_sch:
        extra += f"<h2>Schools</h2><p>The Giga school location data lists {tot_sch:,} schools in {c}: {sc[0]:,} primary, {sc[1]:,} secondary and {sc[2]:,} other.</p>"
        if d:
            extra += f"<p>The ICT Authority DigiSchool dashboard shows {d['installed']:,} of {d['total']:,} schools with Digital Literacy Programme devices installed ({d['pct']:.1f}%).</p>"
    if e:
        extra += f"<h2>Employment</h2><p>The census lists a labour force participation rate of {e['lfpr']:.1f}% and an unemployment rate of {e['rate']:.1f}% in {c}.</p>"
    if o['w']:
        extra += (f"<h2>Planned power outages</h2><p>Kenya Power announced {o['w']} planned maintenance window{'s' if o['w'] != 1 else ''} in {esc(c)} between {OUT_PERIOD}, "
                  f"{o['h']:,.0f} hours in total across {o['d']} day{'s' if o['d'] != 1 else ''}. Per 100,000 connected households that is {o['p']:,.0f} hours, "
                  f"the {ordinal(o['rp'])} highest of 47 counties. The national figure is {OUTM['nat_per100k']:,.0f}.</p>"
                  f"<p>I count only the daytime windows KPLC lists in its weekly maintenance notices. Unplanned faults are not in this number, and it does not feed the composite score.</p>")
    else:
        extra += (f"<h2>Planned power outages</h2><p>I found no planned maintenance windows for {esc(c)} in Kenya Power's weekly notices between {OUT_PERIOD}. "
                  f"That does not mean supply never fails there. Unplanned faults are not in these notices"
                  + (f", and only {p['elec_pct']:.1f}% of households had electricity at the 2019 census" if p['elec_pct'] < 30 else '') + ".</p>")
    cw = [r for r in WEEK if r['county'] == ck]
    if cw:
        lis = ''.join(f"<li data-day='{r['outage_date']}'>{dayname(r['outage_date'])}: {esc(tcase(r['area']))}, {win_txt(r)}</li>" for r in cw)
        extra += (f"<div data-wk><div class='wk-live'><h3>Coming planned outages in {esc(c)}</h3><p>Kenya Power's latest weekly notice lists these windows:</p><ul>{lis}</ul>"
                  f"<p>The full list for all counties, with every place affected, is on the <a href='/power-outages/'>planned power outages page</a>.</p></div>"
                  f"<p class='wk-none' hidden>See the <a href='/power-outages/'>planned power outages page</a> for the latest Kenya Power notice.</p></div>")
    else:
        extra += f"<p>I list every area in Kenya Power's latest weekly notice on the <a href='/power-outages/'>planned power outages page</a>.</p>"
    rel = []
    if o['rp'] <= 10 or not o['w']: rel.append(('planned-power-outages-by-county-in-kenya', 'Planned power outages by county in Kenya'))
    if ck == 'Lamu': rel.append(('lamu-county-connectivity-and-the-lamu-refinery', 'What the data says about Lamu as the refinery breaks ground'))
    if ck in ('Kilifi', 'Kwale'): rel.append(('kilifi-and-kwale-substations-and-electricity-access', 'Two new Coast substations and electricity access in Kilifi and Kwale'))
    if p['towers_density'] < 2: rel.append(('satellite-to-phone-service-and-kenyas-sparse-counties', 'Satellite to phone service and the counties towers miss'))
    if p['tier'] == 'Critical': rel.append(('kenya-fibre-tender-and-the-least-connected-counties', 'The fibre tender and the least connected counties'))
    rel += [('internet-usage-in-kenya-by-county', 'Internet use in Kenya by county'), ('electricity-access-by-county-in-kenya', 'Electricity access by county in Kenya'), ('counties-with-power-but-little-internet', 'Counties with power but little internet')]
    extra += '<h2>Related reading</h2><ul>' + ''.join(f'<li><a href="/blog/{sl}/">{esc(tt)}</a></li>' for sl, tt in rel[:4]) + '</ul>'
    prev_p = P[i - 1] if i else None; next_p = P[i + 1] if i < 46 else None
    pn = '<div class="pn"><span>' + (f'<a href="/counties/{prev_p["slug"]}/">&larr; {esc(disp(prev_p["county"]))}</a>' if prev_p else '') + '</span><span>' + (f'<a href="/counties/{next_p["slug"]}/">{esc(disp(next_p["county"]))} &rarr;</a>' if next_p else '') + '</span></div>'
    body = f"""<p class="crumbs"><a href="/">Map</a> / <a href="/counties/">Counties</a> / {esc(c)}</p>
<h1>{esc(c)} County internet and electricity coverage</h1>
<p class="lede">{esc(para1)}</p>
<a class="cta" href="/#county={s}">Open {esc(c)} on the map</a>
<div class="cards"><div class="card"><b>{p['composite']:.0f}</b><small>Composite score</small></div><div class="card"><b>{p['internet_ind']:.1f}%</b><small>Use the internet</small></div><div class="card"><b>{p['elec_pct']:.1f}%</b><small>Electricity access</small></div><div class="card"><b>{ordinal(p['rank'])}</b><small>Of 47 counties</small></div></div>
<p>{esc(para2)}</p>
<p>{esc(spd)}</p>
<h2>{esc(c)} data at a glance</h2>
<div class="wrap"><table><tr><th>Measure</th><th>Value</th><th>Rank</th><th>Source</th></tr>{trs}</table></div>
{extra}
<p class="src">All figures come from the datasets listed on the <a href="/data/">data and sources page</a>. The composite score formula is explained in <a href="/blog/how-i-built-the-kenya-connectivity-map/">how I built the map</a>.</p>
{pn}{WK_JS if cw else ''}"""
    title = f"{c} County Internet and Electricity Access | Kenya Connectivity Map"
    desc = f"{c} County ranks {ordinal(p['rank'])} of 47 on connectivity: {p['internet_ind']:.1f}% internet usage, {p['elec_pct']:.1f}% electricity access and {p['towers_density']:,.1f} cell towers per 100 km²."
    u = page(f"counties/{s}", title, desc, body, [crumbs([("Map", SITE + "/"), ("Counties", SITE + "/counties/"), (c, f"{SITE}/counties/{s}/")])])
    urls.append((u, TODAY, '0.7'))

alpha = sorted(P, key=lambda p: p['county'])
for i, p in enumerate(P): county_page(i, p)

# counties index
rows = ''.join(f"<tr><td><a href='/counties/{p['slug']}/'>{esc(disp(p['county']))}</a></td><td>{p['composite']:.1f}</td><td>{p['tier']}</td><td>{p['internet_ind']:.1f}%</td><td>{p['elec_pct']:.1f}%</td></tr>" for p in P)
body = f"""<p class="crumbs"><a href="/">Map</a> / Counties</p>
<h1>Internet and electricity coverage in all 47 Kenyan counties</h1>
<p class="lede">Here is the full county ranking behind the map, sorted by composite score. Click a county for its page, or open the interactive map to compare layers.</p>
<a class="cta" href="/">Open the interactive map</a>
<div class="wrap"><table><tr><th>County</th><th>Composite</th><th>Tier</th><th>Internet use</th><th>Electricity</th></tr>{rows}</table></div>
<p class="src">Sources: KNBS / 2022 KDHS, 2019 Census, OpenCelliD (Mar 2026), Ookla Speedtest Intelligence (Q1 2026). Full list on the <a href="/data/">data page</a>.</p>"""
urls.append((page('counties', 'Kenya Counties Ranked by Internet & Electricity Coverage', 'All 47 Kenyan counties ranked by a composite of internet usage, cell tower density, mobile speed and electricity access.', body,
    [crumbs([("Map", SITE + "/"), ("Counties", SITE + "/counties/")])]), TODAY, '0.8'))

# ---------- data page + csv ----------
os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
with open(os.path.join(ROOT, 'data', 'kenya_county_connectivity.csv'), 'w', encoding='utf-8', newline='') as fh:
    w = csv.writer(fh)
    w.writerow(['county', 'composite_score', 'tier', 'internet_usage_pct', 'electricity_access_pct', 'cell_towers_per_100km2', 'avg_download_mbps', 'speed_flagged', 'area_sqkm'])
    for p in alpha:
        w.writerow([p['county'], p['composite'], p['tier'], p['internet_ind'], p['elec_pct'], p['towers_density'], '' if p['speed_flag'] else p['speed_dl'], int(bool(p['speed_flag'])), round(p['area_sqkm'], 1)])
dataset = {"@context": "https://schema.org", "@type": "Dataset", "name": "Kenya county connectivity indicators",
    "description": "County-level internet usage, electricity access, cell tower density, mobile download speed and a composite connectivity score for all 47 Kenyan counties.",
    "url": SITE + "/data/", "creator": {"@type": "Person", "name": "Paul Wamocha", "url": "https://paulwamocha.work"},
    "spatialCoverage": {"@type": "Place", "name": "Kenya"}, "isAccessibleForFree": True, "keywords": ["Kenya", "internet access", "electricity access", "digital divide", "county data"],
    "variableMeasured": ["Internet usage (%)", "Electricity access (%)", "Cell towers per 100 km2", "Average mobile download speed (Mbps)", "Composite connectivity score"],
    "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": SITE + "/data/kenya_county_connectivity.csv"}],
    "isBasedOn": ["KNBS / 2022 KDHS", "2019 Kenya Population and Housing Census", "OpenCelliD", "Ookla Speedtest Intelligence"]}
SOURCES = [("Internet usage", "KNBS / 2022 Kenya Demographic and Health Survey", "2022"), ("Tower density", "OpenCelliD", "Mar 2026"),
           ("Mobile speed", "Ookla Speedtest Intelligence", "Q1 2026"), ("Electricity access", "2019 Kenya Population and Housing Census", "2019"),
           ("Grid and mini-grids", "ENERGYDATA.INFO Kenya Power Grid and Mini-Grid Registry", "2023"), ("School locations", "Giga (UNICEF/ITU) School Location API", "2026"),
           ("School devices", "ICT Authority DigiSchool dashboard", "2026"), ("Sub-county boundaries", "UN OCHA COD-AB, admin level 2", "2019 vintage"),
           ("Planned power outages", "Kenya Power weekly Power Maintenance Notices", f"{longdate(OUTM['start'])} to {longdate(OUTM['end'])}"),
           ("Households (outage rate)", "2019 Kenya Population and Housing Census, Volume I, Table 2.3", "2019")]
srows = ''.join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in SOURCES)
body = f"""<p class="crumbs"><a href="/">Map</a> / Data</p>
<h1>Kenya county connectivity data and sources</h1>
<p class="lede">I built the map from public datasets and I list every one of them here. You can download the county table as a CSV.</p>
<a class="cta" href="/data/kenya_county_connectivity.csv" download>Download county CSV (47 rows)</a>
<p>Planned power outages have their own page: <a href="/power-outages/">planned outages by county</a>, with every area in Kenya Power's latest weekly notice and charts of the last 12 months.</p>
<h2>What is in the file</h2>
<p>One row per county: composite score and tier, internet usage, electricity access, cell towers per 100 km², average mobile download speed and area. Samburu's speed value is blank because I flag it as distorted by a small number of Starlink users.</p>
<h2>Sources</h2>
<div class="wrap"><table><tr><th>Layer</th><th>Source</th><th>Year</th></tr>{srows}</table></div>
<p>Tower density is crowd-sourced and can undercount towers in low-population areas. Speed tests skew toward urban users. Read both with that in mind. The composite formula is in <a href="/blog/how-i-built-the-kenya-connectivity-map/">how I built the map</a>.</p>
<p>Need county analysis for a programme, a network plan or a grant bid? Get in touch through <a href="https://paulwamocha.work">paulwamocha.work</a>.</p>"""
urls.append((page('data', 'Kenya County Connectivity Data & Sources (CSV)', 'Download county-level internet, electricity, tower density and speed data for all 47 Kenyan counties, with a full list of sources.', body,
    [dataset, crumbs([("Map", SITE + "/"), ("Data", SITE + "/data/")])]), TODAY, '0.8'))

# ---------- planned power outages page ----------
def outage_page():
    # Ranking chart: hours per 100k connected households, 12 months
    ranked = sorted(P, key=lambda p: OUT[p['county']]['rp'])
    mx = max(OUT[p['county']]['p'] for p in P) or 1
    nat = OUTM['nat_per100k']
    def bar(p):
        o = OUT[p['county']]; me = ' me' if p['county'] == 'Nairobi' else ''
        return (f"<div class='r{me}'><a href='/counties/{p['slug']}/'>{esc(disp(p['county']))}</a><div class='t'><div class='f' style='width:{o['p'] / mx * 100:.1f}%'></div>"
                f"<span class='avg' style='left:{nat / mx * 100:.1f}%'></span></div><span class='n'>{o['p']:,.0f}</span></div>")
    top, rest = ranked[:15], [p for p in ranked[15:]]
    nb = [p for p in rest if p['county'] == 'Nairobi']
    hb = ("<div class='hb' role='img' aria-label='Planned outage hours per 100,000 connected households, top 15 counties and Nairobi'>" + ''.join(bar(p) for p in top)
          + (f"<div class='r' style='margin:2px 0'><span></span><span class='src'>&hellip; {ordinal(OUT['Nairobi']['rp'])} of 47</span><span></span></div>" + bar(nb[0]) if nb else '') + "</div>")
    rest2 = [p for p in rest if p['county'] != 'Nairobi']
    hb_rest = f"<details class='more'><summary>Show the other {len(rest2)} counties</summary><div class='hb'>" + ''.join(bar(p) for p in rest2) + "</div></details>"
    zero = [disp(p['county']) for p in P if OUT[p['county']]['w'] == 0]
    o1 = OUT[ranked[0]['county']]; onb = OUT['Nairobi']
    # Monthly chart: full coverage months only
    mh = {}
    for r in _ROWS:
        if r['hours'] and r['outage_date']:
            k = r['outage_date'][:7]; mh[k] = mh.get(k, 0) + float(r['hours']) / int(r['shared_counties'] or 1)
    months = [k for k in sorted(mh) if '2024-09' <= k <= OUTM['end'][:7]]
    mmx = max(mh[k] for k in months)
    def mlabel(k): y, m = k.split('-'); return f"{_MN[int(m) - 1][:3]} {y}"
    peak = max(months, key=lambda k: mh[k]); low = min(months, key=lambda k: mh[k])
    cols = ''.join(f"<div{' class=hi' if k == months[-1] else ''} style='height:{mh[k] / mmx * 100:.1f}%' title='{mlabel(k)}: {mh[k]:,.0f} hours'></div>" for k in months)
    labs = ''.join(f"<span style='left:{i / len(months) * 100:.1f}%'>{k[:4]}</span>" for i, k in enumerate(months) if k.endswith('-01') or i == 0)
    vc = f"<div class='vc' role='img' aria-label='Planned outage hours per month, {mlabel(months[0])} to {mlabel(months[-1])}'>{cols}</div><div class='vl'>{labs}</div>"
    # Weekly list
    if WEEK:
        days = {}
        for r in WEEK: days.setdefault(r['outage_date'], []).append(r)
        blocks = ''
        for d, rs in days.items():
            lis = ''
            for r in rs:
                cty = disp(r['county']) if r['county'] else 'County not stated'
                loc = r['locations'].strip()
                lis += (f"<li><b>{esc(cty)}</b> &middot; {esc(tcase(r['area']))} &middot; {win_txt(r)}"
                        + (f"<details><summary>Places affected</summary>{esc(loc)}</details>" if loc else '') + "</li>")
            blocks += f"<div class='wkday' data-day='{d}'><h3>{dayname(d)}</h3><ul class='wk'>{lis}</ul></div>"
        ncty = len({r['county'] for r in WEEK if r['county']})
        wk = (f"<div data-wk><div class='wk-live'><p>Kenya Power's notice of {longdate(NOTICE_DATE)} lists {len(WEEK)} windows in {ncty} counties from {dayname(WEEK[0]['outage_date'])}. "
              f"Search for your estate, town or county.</p><label class='src' for='wkq'>Find your area</label><input id='wkq' class='wkq' type='search' placeholder='Ruaka, Kitengela, Nyeri' autocomplete='off'>"
              f"<!--wk-->{blocks}<!--/wk--><p class='src'>Source: <a href='{_N0['url']}'>Kenya Power maintenance notice, {longdate(NOTICE_DATE)}</a> (PDF). KPLC can change a window at short notice, so the notice itself is the final word.</p></div>"
              f"<p class='wk-none' hidden>The windows in Kenya Power's notice of {longdate(NOTICE_DATE)} have passed. I add each new notice when KPLC publishes it, usually on a Thursday or Friday.</p></div>")
    else:
        wk = f"<p>The windows in Kenya Power's notice of {longdate(NOTICE_DATE)} have passed. I add each new notice when KPLC publishes it, usually on a Thursday or Friday.</p>"
    body = f"""<p class="crumbs"><a href="/">Map</a> / Power outages</p>
<h1>Planned power outages in Kenya by county</h1>
<p class="lede">Kenya Power publishes a maintenance notice every week. It lists the areas that will lose power, the day and the hours. I read each one, sort it by county and keep the record here.</p>
<h2>Coming planned outages</h2>
{wk}
<h2>Which counties lose the most hours</h2>
<p>Between {OUT_PERIOD}, Kenya Power announced {OUTM['windows']:,} planned windows adding up to {OUTM['hours']:,.0f} hours. Big counties get more notices simply because they have more lines, so I divide each county's hours by its connected households.</p>
<p>{esc(disp(ranked[0]['county']))} had {o1['p']:,.0f} hours per 100,000 connected homes, the most of any county. Nairobi had {onb['p']:,.0f}. {' and '.join(zero) if zero else 'No county'} had no planned windows at all.</p>
{hb}
<p class="key"><i></i>National rate, {nat:,.0f} hours per 100,000 connected homes. Nairobi in blue.</p>
{hb_rest}
<h2>Planned outage hours by month</h2>
<p>The busiest month was {_MN[int(peak[5:]) - 1]} {peak[:4]} with {mh[peak]:,.0f} hours. The quietest was {_MN[int(low[5:]) - 1]} {low[:4]} with {mh[low]:,.0f}. {_MN[int(months[-1][5:]) - 1]} {months[-1][:4]}, the latest full month, is in blue.</p>
{vc}
<p class="src">My record is complete from September 2024. One notice, for the week of 23 February 2026, is missing from KPLC's archive, so February and March 2026 read a little low.</p>
<h2>How I count</h2>
<p>I count only the daytime maintenance windows in KPLC's weekly notices. Unplanned faults, load shedding and evening shortfalls are not in these numbers, and none of this feeds the composite score on the map. When one window covers two counties, I split its hours between them. The full method is in <a href="/blog/planned-power-outages-by-county-in-kenya/">Nyeri had more planned power cuts per home than any other county</a>.</p>
<p>Need the full record for a county, with every area, date and time since September 2024? Get in touch through <a href="https://paulwamocha.work">paulwamocha.work</a>.</p>
{WK_JS}"""
    desc = (f"Every planned Kenya Power outage in the latest weekly notice, by day and county, plus {OUTM['hours']:,.0f} hours of outages over 12 months ranked for all 47 counties.")
    return page('power-outages', 'KPLC Planned Power Outages This Week, by County', desc, body,
                [crumbs([("Map", SITE + "/"), ("Power outages", SITE + "/power-outages/")])])
urls.append((outage_page(), TODAY, '0.9'))

# ---------- blog ----------
import blog_posts  # noqa: E402  (tools/blog_posts.py)
posts = blog_posts.build(dict(P=P, ordinal=ordinal, disp=disp, D=DLP, E=EMP, R_INT=R_INT, R_ELEC=R_ELEC, counts=counts, O=OUT, OM=OUTM, longdate=longdate))
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
def nice(d): y, m, dd = d.split('-'); return f"{int(dd)} {MONTHS[int(m) - 1]} {y}"
def photo(po, w, h):
    return f"https://images.unsplash.com/photo-{blog_posts.IMAGES[po['img']]['id']}?auto=format&fit=crop&w={w}&h={h}&q=70"
FALLBACK = 'nairobi_day'
for po in posts:
    if not po['img']: po['img'] = FALLBACK
RSS_LINK = f'<link rel="alternate" type="application/rss+xml" title="Kenya Connectivity Map blog" href="{SITE}/blog/feed.xml">'
brows = ''
for n, po in enumerate(posts):
    im = blog_posts.IMAGES[po['img']]
    words = len(re.sub(r'<[^>]+>', ' ', po['html']).split())
    mins = max(2, round(words / 220))
    html_ = po['html']
    heads = re.findall(r'<h2>(.*?)</h2>', html_)
    for h in heads:
        html_ = html_.replace(f'<h2>{h}</h2>', f'<h2 id="{slug(re.sub(r"<[^>]+>", "", h))}">{h}</h2>', 1)
    toc_items = [(slug(re.sub(r'<[^>]+>', '', h)), re.sub(r'<[^>]+>', '', h)) for h in heads] + [('faq', 'Frequently asked questions')]
    toc = '<nav class="toc" aria-label="Contents"><b>In this post</b><ol>' + ''.join(f'<li><a href="#{a}">{esc(b)}</a></li>' for a, b in toc_items) + '</ol></nav>' if len(heads) >= 4 else ''
    faq_html = '<h2 id="faq">Frequently asked questions</h2>' + ''.join(f'<h3>{esc(q)}</h3><p>{esc(a)}</p>' for q, a in po['faq'])
    rel = [posts[(n + k) % len(posts)] for k in (1, 2, 3)]
    rel_html = '<div class="related"><h2>Keep reading</h2><ul>' + ''.join(f"<li><a href='/blog/{r['slug']}/'>{esc(r['title'])}</a></li>" for r in rel) + '</ul></div>'
    hero = f"""<figure class="hero"><img src="{photo(po, 1200, 630)}" width="1200" height="630" alt="{esc(im['alt'])}" fetchpriority="high" decoding="async"></figure>"""
    body = f"""<p class="crumbs"><a href="/">Map</a> / <a href="/blog/">Blog</a></p>
<h1>{esc(po['title'])}</h1>
<p class="post-meta">By <a href="https://paulwamocha.work">Paul Wamocha</a> · {nice(po['date'])} · {mins} min read</p>
{hero}
{toc}
{html_}
{faq_html}
<h2>Explore the data</h2>
<p><a class="cta" href="/">Open the interactive map</a> or browse <a href="/counties/">all 47 counties</a>. County data is on the <a href="/data/">data page</a>.</p>
{rel_html}"""
    art = {"@context": "https://schema.org", "@type": "Article", "headline": po['title'], "description": po['desc'], "datePublished": po['date'], "dateModified": po['date'],
           "author": {"@type": "Person", "name": "Paul Wamocha", "url": "https://paulwamocha.work"}, "image": [photo(po, 1200, 630)],
           "wordCount": words, "mainEntityOfPage": f"{SITE}/blog/{po['slug']}/", "publisher": {"@type": "Person", "name": "Paul Wamocha"}}
    faq_ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in po['faq']]}
    u = page(f"blog/{po['slug']}", po.get('stitle', po['title']) + ' | Kenya Connectivity Map', po['desc'], body,
             [art, faq_ld, crumbs([("Map", SITE + "/"), ("Blog", SITE + "/blog/"), (po['title'], f"{SITE}/blog/{po['slug']}/")])], 'article', photo(po, 1200, 630), RSS_LINK)
    urls.append((u, po['date'], '0.8'))
    brows += f"""<article class="pc"><a href="/blog/{po['slug']}/"><img src="{photo(po, 600, 315)}" width="600" height="315" alt="{esc(im['alt'])}" loading="lazy" decoding="async"></a><div class="pb"><h2><a href="/blog/{po['slug']}/">{esc(po['title'])}</a></h2><p class="post-meta">{nice(po['date'])} · {mins} min read</p><p>{esc(po['desc'])}</p></div></article>"""
urls.append((page('blog', 'Kenya Connectivity Blog | Data Notes on Internet & Electricity', "Data notes on internet, electricity, towers, speed and schools across Kenya's 47 counties, from the builder of the Kenya Connectivity Map.",
    f"<h1>Kenya connectivity blog</h1><p class='lede'>Notes on what the county data says about internet and electricity access in Kenya. <a href='/blog/feed.xml'>RSS feed</a>.</p><div class='posts'>{brows}</div>",
    [crumbs([("Map", SITE + "/"), ("Blog", SITE + "/blog/")])], extra_head=RSS_LINK, wide=True), TODAY, '0.7'))

# RSS feed
import email.utils
def rfc(d): return email.utils.format_datetime(datetime.datetime.strptime(d, '%Y-%m-%d').replace(hour=8, tzinfo=datetime.timezone.utc))
items = ''.join(f"<item><title>{esc(po['title'])}</title><link>{SITE}/blog/{po['slug']}/</link><guid>{SITE}/blog/{po['slug']}/</guid><pubDate>{rfc(po['date'])}</pubDate><description>{esc(po['desc'])}</description></item>" for po in posts)
open(os.path.join(ROOT, 'blog', 'feed.xml'), 'w', encoding='utf-8', newline='\n').write(
    f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Kenya Connectivity Map blog</title><link>{SITE}/blog/</link>'
    f'<description>Data notes on internet and electricity access across Kenya\'s 47 counties.</description><language>en-KE</language>{items}</channel></rss>\n')

# ---------- lint: no dashes, no banned words ----------
BANNED = ['delve', 'pivotal', 'nuanced', 'robust', 'leverage', 'unlock', 'crucial', 'critical', 'transformative', 'ecosystem', 'synergy', 'seamless', 'groundbreaking',
          'underscore', 'tapestry', 'bolster', 'garner', 'foster', 'vibrant', 'meticulous', 'enduring', 'showcase', 'highlight', 'interplay', 'intricate', 'landscape', 'testament', 'align',
          'genuinely', 'honestly', 'straightforward']
bad = []
for root_, _, fs in [*os.walk(os.path.join(ROOT, 'blog')), (os.path.join(ROOT, 'power-outages'), [], ['index.html'])]:
    for fn in fs:
        if not fn.endswith('.html'): continue
        raw = re.sub(r'<!--wk-->.*?<!--/wk-->', '', open(os.path.join(root_, fn), encoding='utf-8').read(), flags=re.S)
        ld_txt = ' '.join(re.findall(r'<script type="application/ld\+json">(.*?)</script>', raw, re.S))
        ld_txt = re.sub(r'https?://[^"\s]+', '', ld_txt)
        t = re.sub(r'<(script|style)[^>]*>.*?</\1>', '', raw, flags=re.S)
        t = re.sub(r'<[^>]+>', ' ', t)
        t = html.unescape(t) + ' ' + re.sub(r'\d{4}-\d{2}-\d{2}', '', ld_txt)
        t = re.sub(r'https?://\S+', '', t)
        for m in re.finditer(r'[—–‒―]|(?<=\w)-(?=\w)|\s-\s', t):
            bad.append((fn, root_[-40:], 'dash', t[max(0, m.start() - 25):m.end() + 25].replace('\n', ' ')))
        for w in BANNED:
            for m in re.finditer(r'\b' + w, t, re.I):
                bad.append((fn, root_[-40:], 'banned ' + w, t[max(0, m.start() - 25):m.end() + 25].replace('\n', ' ')))
        h1 = re.search(r'<h1>(.*?)</h1>', raw)
        if h1 and ':' in h1.group(1): bad.append((fn, root_[-40:], 'colon h1', h1.group(1)))
for b in bad: print('LINT', b)
print('lint issues:', len(bad))


# ---------- sitemap ----------
sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
      f'  <url><loc>{SITE}/</loc><lastmod>{TODAY}</lastmod><changefreq>monthly</changefreq><priority>1.0</priority></url>']
for u, lm, pr in urls:
    sm.append(f'  <url><loc>{u}</loc><lastmod>{lm}</lastmod><priority>{pr}</priority></url>')
sm.append('</urlset>')
open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8', newline='\n').write('\n'.join(sm) + '\n')
print('pages:', len(urls) + 1)
