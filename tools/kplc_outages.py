#!/usr/bin/env python3
"""KPLC planned maintenance outages: fetch, parse, tally by county.

Kenya Power posts a weekly "Power Maintenance Notice" PDF at
https://www.kplc.co.ke/customer-support#powerschedule . Each notice lists
region -> county -> area, with a date and a time window per area.

This script turns those PDFs into two CSVs:
  data-raw/kplc_planned_outages.csv  one row per area-window (private, not deployed)
  data-raw/kplc_outages_by_county.csv  47 rows, 12-month and since-Sep-2024 tallies (private; charts on /power-outages/)

Usage:
  python tools/kplc_outages.py            # fetch new notices, then parse
  python tools/kplc_outages.py fetch      # only download new notice PDFs
  python tools/kplc_outages.py parse      # only re-parse the PDFs on disk

Needs: pip install pdfplumber
PDFs and index live in data-raw/kplc-notices/ (kept out of git).

What this measures: scheduled maintenance windows that KPLC announced in
advance. It says nothing about unplanned faults, and an "area" in a notice
can be one road or a whole town, so the unit is the area-window, not the
customer.
"""
import csv, datetime as dt, difflib, json, os, re, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, 'data-raw', 'kplc-notices')
INDEX = os.path.join(RAW, 'index.json')
HH_CSV = os.path.join(ROOT, 'data-raw', 'census2019_households.csv')
# Row-level file stays in data-raw/ (tracked in git, excluded from the Vercel
# deploy): it is the asset for paid reports. Only the county tally is public.
OUT_ROWS = os.path.join(ROOT, 'data-raw', 'kplc_planned_outages.csv')
OUT_COUNTY = os.path.join(ROOT, 'data-raw', 'kplc_outages_by_county.csv')
LISTING = 'https://www.kplc.co.ke/customer-support'
UA = {'User-Agent': 'Mozilla/5.0 (kenyaconnectivitymap.co.ke data refresh)'}

COUNTIES = ['Baringo', 'Bomet', 'Bungoma', 'Busia', 'Elgeyo-Marakwet', 'Embu', 'Garissa', 'Homa Bay',
            'Isiolo', 'Kajiado', 'Kakamega', 'Kericho', 'Kiambu', 'Kilifi', 'Kirinyaga', 'Kisii', 'Kisumu',
            'Kitui', 'Kwale', 'Laikipia', 'Lamu', 'Machakos', 'Makueni', 'Mandera', 'Marsabit', 'Meru',
            'Migori', 'Mombasa', "Murang'a", 'Nairobi', 'Nakuru', 'Nandi', 'Narok', 'Nyamira', 'Nyandarua',
            'Nyeri', 'Samburu', 'Siaya', 'Taita Taveta', 'Tana River', 'Tharaka-Nithi', 'Trans Nzoia',
            'Turkana', 'Uasin Gishu', 'Vihiga', 'Wajir', 'West Pokot']
def key(s): return re.sub(r'[^a-z]', '', s.lower())
CKEY = {key(c): c for c in COUNTIES}
CKEY.update({key('Nairobi City'): 'Nairobi', key('Homabay'): 'Homa Bay', key('Muranga'): "Murang'a",
             key('Taita'): 'Taita Taveta', key('Elgeyo'): 'Elgeyo-Marakwet', key('Tharaka'): 'Tharaka-Nithi',
             key('Kitale'): 'Trans Nzoia'})

def match_county(raw):
    """Return list of canonical counties named in a header like 'BOMET/NAROK'."""
    out = []
    for part in re.split(r'\s*(?:/|&|,|\bAND\b)\s*', raw.upper()):
        part = re.sub(r'\bCOUNT(Y|IES)\b', '', part)
        k = key(part)
        if not k:
            continue
        if k in CKEY:
            out.append(CKEY[k]); continue
        m = difflib.get_close_matches(k, CKEY.keys(), n=1, cutoff=0.8)
        if m:
            out.append(CKEY[m[0]]); continue
        # typo like 'LAIKIPIA NITHI': take the first word that is a county
        for w in part.split():
            if key(w) in CKEY:
                out.append(CKEY[key(w)]); break
    # 'TAITA/TAVETA' and 'ELGEYO/MARAKWET' split into two halves of one county
    return list(dict.fromkeys(out))

# Some notices give no county header (the 'North Eastern' region around Nairobi,
# and 2025 PDFs whose headers are images). For those areas only, a hand-checked
# place -> county list. Places that are ambiguous or that I could not place with
# confidence (e.g. Tiret, Sego, Keroka) are left without a county on purpose.
PLACE_COUNTY = [
    ('ruaka', 'Kiambu'), ('kiambaa', 'Kiambu'), ('kerwa', 'Kiambu'), ('limuru', 'Kiambu'),
    ('lusigetti', 'Kiambu'), ('gikambura', 'Kiambu'), ('ruiruprisons', 'Kiambu'), ('githurai45', 'Kiambu'),
    ('komothai', 'Kiambu'), ('oldkiambu', 'Kiambu'), ('ndumberi', 'Kiambu'), ('ikinu', 'Kiambu'),
    ('kiandutu', 'Kiambu'), ('kamkis', 'Kiambu'), ('maimahiu', 'Nakuru'),
    ('southc', 'Nairobi'), ('riversidedrive', 'Nairobi'), ('kangemi', 'Nairobi'), ('kilimani', 'Nairobi'),
    ('mamlaka', 'Nairobi'), ('karen', 'Nairobi'), ('mwiki', 'Nairobi'),
    ('kerarapon', 'Kajiado'), ('ngongvet', 'Kajiado'), ('sultan', 'Makueni'),
    ('maralal', 'Samburu'), ('kosirai', 'Nandi'), ('kapsasur', 'Nandi'), ('tindiret', 'Nandi'),
    ('kapkangani', 'Nandi'), ('kimwarer', 'Elgeyo-Marakwet'), ('kachibora', 'Trans Nzoia'),
    ('kaplamai', 'Trans Nzoia'), ('kisumutown', 'Kisumu'), ('muhoroni', 'Kisumu'), ('aherotown', 'Kisumu'),
    ('bandani', 'Kisumu'), ('uranga', 'Siaya'), ('elukho', 'Kakamega'), ('kakamegatown', 'Kakamega'),
    ('kabiruini', 'Nyeri'), ('mweiga', 'Nyeri'), ('karatina', 'Nyeri'), ('mukurweini', 'Nyeri'),
    ('nyahururu', 'Laikipia'), ('naibor', 'Laikipia'), ('doldol', 'Laikipia'), ('hurumaestate', 'Uasin Gishu'),
    ('kenyenya', 'Kisii'), ('gacharage', "Murang'a"), ('kandara', "Murang'a"), ('muruka', "Murang'a"),
    ('makenji', "Murang'a"), ('thumaita', 'Kirinyaga'), ('kutus', 'Kirinyaga'), ('ndagani', 'Tharaka-Nithi'),
    ('kaithe', 'Meru'), ('laare', 'Meru'), ('ruirukimbo', 'Kiambu'), ('murera', 'Kiambu'),
]

def county_from_place(area):
    k = re.sub(r'[^a-z0-9]', '', area.lower())  # keep digits: Githurai 45 (Kiambu) vs 44 (Nairobi)
    for p, c in PLACE_COUNTY:
        if p in k:
            return [c]
    return []

# ---------------------------------------------------------------- fetch
def fetch():
    os.makedirs(RAW, exist_ok=True)
    idx = json.load(open(INDEX)) if os.path.exists(INDEX) else {'notices': []}
    have = {n['id'] for n in idx['notices']}
    html = urllib.request.urlopen(urllib.request.Request(LISTING, headers=UA), timeout=60).read().decode('utf-8', 'replace')
    # The first page of the schedule is server-rendered. Each notice is an <a> to /storage/<ULID>.pdf
    found = []
    for m in re.finditer(r'<a[^>]+href="(https?://(?:www\.)?kplc\.co\.ke/storage/([0-9A-Z]{26})\.pdf)"[^>]*>(.*?)</a>', html, re.S):
        title = re.sub(r'<[^>]+>|\s+', ' ', m.group(3)).strip()
        if re.search(r'interrupt|maintenance|imaintenance', title, re.I) and m.group(2) not in have:
            found.append({'title': title, 'id': m.group(2), 'url': m.group(1)})
    found = list({f['id']: f for f in found}.values())
    for f in found:
        data = urllib.request.urlopen(urllib.request.Request(f['url'], headers=UA), timeout=120).read()
        open(os.path.join(RAW, f['id'] + '.pdf'), 'wb').write(data)
        print('downloaded', f['title'], len(data), 'bytes')
    idx['notices'] = found + idx['notices']
    idx['fetched_at'] = dt.datetime.utcnow().isoformat(timespec='seconds') + 'Z'
    json.dump(idx, open(INDEX, 'w'), indent=1)
    print(len(found), 'new notice(s)')

# ---------------------------------------------------------------- parse
def page_lines(page):
    """Notices are laid out in two columns. Read left column, then right."""
    w = page.width
    words = page.extract_words()
    crossing = sum(1 for wd in words if wd['x0'] < w / 2 - 2 < wd['x1'])
    halves = [(0, w / 2), (w / 2, w)] if crossing <= 2 else [(0, w)]
    lines = []
    for a, b in halves:
        t = page.crop((a, 0, b, page.height)).extract_text() or ''
        lines += [l.strip() for l in t.split('\n')]
    return lines

TIME_RE = re.compile(r'(\d{1,2})(?:[.:](\d{2}))?\.?\s*([AP])\.?\s*0?M', re.I)
DATE_RE = re.compile(r'DATE\w?\s*[:.;]?\s*(?:[A-Za-z][A-Za-z ]*[,.:]?\s*)?(\d{1,2})\s*[./-]\s*(\d{1,2})(?:\s*[./ -]\s*(\d{4}|\d{2}))?(?!\d)', re.I)
REGION_RE = re.compile(r'^(?:PARTS?\s*OF\s*)?([A-Z][A-Z .\'’/&-]+?)\s*REGION\b', re.I)
COUNTY_RE = re.compile(r'^(?:PARTS?|PART|WHOLE)\s*OF\s*(.+?)\s*COUN[A-Z]*\.?\s*$', re.I)
AREA_RE = re.compile(r'^AREA\s*[:;.]?\s*(.*)$', re.I)
FOOTER_RE = re.compile(r'^(For further information|the nearest Kenya Power|Interruption notices may|www\.kplc|Power Maintenance Notice|Notice is hereby|That the electricity|\(It is necessary|maintenance and upgrade|customers or to replace|Interruption of|Electricity Supply|Special Power)', re.I)
REGION_DEFAULT = {'NAIROBI': 'Nairobi'}

def to_minutes(h, m, ap):
    h = int(h) % 12 + (12 if ap.upper() == 'P' else 0)
    return h * 60 + int(m or 0)

def parse_time(s):
    """Return (start_min, end_min, corrected). Fixes obvious AM/PM slips such as
    '9.00 P.M. - 3.00 P.M.' or '9.00 A.M. - 5.00 A.M.' (maintenance is daytime work)."""
    s = re.sub(r'NOON|MIDDAY|MID-DAY', '12.00 P.M.', s, flags=re.I)
    t = TIME_RE.findall(s)
    if len(t) < 2:
        return None
    a, b = to_minutes(*t[0]), to_minutes(*t[1])
    if b > a:
        return a, b, False
    (h1, m1, ap1), (h2, m2, ap2) = t[0], t[1]
    if ap1.upper() == 'P' and int(h1) % 12 >= 6:          # '9.00 P.M.' start
        a = to_minutes(h1, m1, 'A')
    elif ap2.upper() == 'A' and 1 <= int(h2) % 12 <= 7:   # '5.00 A.M.' end
        b = to_minutes(h2, m2, 'P')
    return (a, b, True) if b > a else None

def fmt(m): return '%02d:%02d' % divmod(m, 60)

def parse_notice(path):
    import pdfplumber
    lines = []
    with pdfplumber.open(path) as pdf:
        for p in pdf.pages:
            lines += page_lines(p)
    rows, problems = [], []
    region = county_raw = last_year = None
    counties = []
    area = None
    cur = None  # list of open rows for the current area, awaiting location text
    for ln in lines:
        if not ln or FOOTER_RE.match(ln):
            continue
        m = REGION_RE.match(ln)
        if m and not ln.upper().startswith(('AREA', 'DATE')) and len(ln) < 45:
            region = m.group(1).strip().upper()
            county_raw = None
            counties = [REGION_DEFAULT[region]] if region in REGION_DEFAULT else []
            area, cur = None, None
            continue
        m = COUNTY_RE.match(ln)
        if m:
            county_raw = m.group(1).strip()
            counties = match_county(county_raw)
            if not counties:
                problems.append('unknown county: ' + ln)
            area, cur = None, None
            continue
        m = AREA_RE.match(ln)
        if m:
            area, cur = m.group(1).strip(), None
            continue
        if re.match(r'^DATE\w?\s*[:;.]?\s*[A-Za-z ]*[,.:]?\s*\d', ln, re.I):
            d = DATE_RE.search(ln)
            if not d:
                problems.append('bad date: ' + ln); continue
            dd, mm = int(d.group(1)), int(d.group(2))
            yy = int(d.group(3)) if d.group(3) else None
            if yy is not None and yy < 100:
                yy += 2000
            if yy is None:  # '15.10.' : take the year from the notice's other dates
                yy = last_year
            try:
                day = dt.date(yy, mm, dd)
            except (TypeError, ValueError):
                problems.append('bad date: ' + ln); continue
            last_year = yy
            rest = ln[d.end():]
            tm = re.search(r'T?IME\s*[:;.]?\s*(.*)$', rest, re.I)
            win = parse_time(tm.group(1) if tm else rest)
            if not win:
                problems.append('bad time: ' + ln)
            cs, src = counties[:], 'notice header'
            if not cs:
                cs = match_county(area) if re.search(r'COUNT(Y|IES)', area or '', re.I) else []
                cs = cs or county_from_place(area or '')
                src = 'place lookup' if cs else ''
            if not cs:
                problems.append('no county for %s / %s' % (region, area))
            if cur is None or cur and cur[0].get('_has_loc'):
                cur = []
            row = {'outage_date': day.isoformat(), 'region': (region or '').title(),
                   'county_raw': county_raw or '', 'area': area or '',
                   'start': fmt(win[0]) if win else '', 'end': fmt(win[1]) if win else '',
                   'hours': round((win[1] - win[0]) / 60, 2) if win else '',
                   'time_corrected': bool(win and win[2]), 'county_source': src,
                   'counties': cs, 'locations': ''}
            rows.append(row); cur.append(row)
            continue
        # anything else: continuation of the AREA heading, or location text
        if cur:
            for r in cur:
                r['locations'] = (r['locations'] + ' ' + ln).strip()
                r['_has_loc'] = True
        elif area is not None and ln.isupper():
            area = (area + ' ' + ln).strip()
    return rows, problems, len(lines)

def load_households():
    hh = {}
    for r in csv.DictReader(open(HH_CSV, encoding='utf-8')):
        hh[r['county']] = int(r['households_2019'])
    return hh

PARSER_VERSION = 2
# The KPLC archive is complete week by week from September 2024 (June to August
# 2024 is patchy). Multi-year totals start here so years compare fairly.
FULL_COVERAGE_START = '2024-09-01'

def fix_dates(rows, problems):
    """A notice covers about one week. KPLC sometimes types the wrong year
    (2025 for 2026) or month (05 for 08). Pull such dates back into the
    notice's week when swapping the year or month does it; drop the rest."""
    if not rows:
        return
    ds = sorted(dt.date.fromisoformat(r['outage_date']) for r in rows)
    mid = ds[len(ds) // 2]
    keep = []
    for r in rows:
        d = dt.date.fromisoformat(r['outage_date'])
        r['date_corrected'] = 0
        if abs((d - mid).days) > 21:
            fixed = None
            for cand in ((mid.year, d.month, d.day), (d.year, mid.month, d.day), (mid.year, mid.month, d.day)):
                try:
                    c = dt.date(*cand)
                except ValueError:
                    continue
                if abs((c - mid).days) <= 14:
                    fixed = c; break
            if not fixed:
                problems.append('dropped out-of-range date %s in a notice centred on %s' % (d, mid))
                continue
            r['outage_date'], r['date_corrected'] = fixed.isoformat(), 1
        keep.append(r)
    rows[:] = keep

def parse_cached(n):
    """Parsing a PDF is slow; cache each notice's result next to it."""
    path = os.path.join(RAW, n['id'] + '.pdf')
    cache = os.path.join(RAW, n['id'] + '.parsed.json')
    if os.path.exists(cache):
        c = json.load(open(cache, encoding='utf-8'))
        if c.get('v') == PARSER_VERSION:
            return c['rows'], c['problems'], c['lines']
    rows, problems, nlines = parse_notice(path)
    for r in rows:
        r.pop('_has_loc', None)
    json.dump({'v': PARSER_VERSION, 'rows': rows, 'problems': problems, 'lines': nlines},
              open(cache, 'w', encoding='utf-8'))
    return rows, problems, nlines

def parse(budget=None):
    import time
    t0 = time.time()
    idx = json.load(open(INDEX))
    def fresh(n):
        c = os.path.join(RAW, n['id'] + '.parsed.json')
        return os.path.exists(c) and json.load(open(c, encoding='utf-8')).get('v') == PARSER_VERSION
    if budget:  # warm the cache within a time budget, then stop
        for n in [n for n in idx['notices'] if not fresh(n)]:
            if time.time() - t0 > budget:
                break
            parse_cached(n)
        left = sum(not fresh(n) for n in idx['notices'])
        if left:
            print('cache warm-up: %d notice(s) still to parse, run again' % left)
            return
    out, seen, report = [], set(), []
    for n in idx['notices']:  # newest first, so a later correction wins
        rows, problems, nlines = parse_cached(n)
        report.append((n['title'], len(rows), nlines, problems))
        fix_dates(rows, problems)
        for r in rows:
            if not r['counties']:  # place list may have grown since this notice was cached
                r['counties'] = county_from_place(r['area'])
                r['county_source'] = 'place lookup' if r['counties'] else ''
            for c in r['counties'] or ['']:
                k = (r['outage_date'], c, key(r['area']), r['start'], r['end'])
                if k in seen:
                    continue
                seen.add(k)
                out.append({'outage_date': r['outage_date'], 'county': c, 'region': r['region'],
                            'county_as_written': r['county_raw'], 'area': r['area'],
                            'start': r['start'], 'end': r['end'], 'hours': r['hours'],
                            'time_corrected': int(r['time_corrected']),
                            'date_corrected': r['date_corrected'],
                            'county_source': r['county_source'],
                            'shared_counties': len(r['counties']) or 1,
                            'locations': r['locations'], 'notice_title': n['title'], 'source_pdf': n['url']})
    out.sort(key=lambda r: (r['outage_date'], r['county'], r['start']))
    os.makedirs(os.path.dirname(OUT_ROWS), exist_ok=True)
    with open(OUT_ROWS, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader(); w.writerows(out)
    tally(out)
    bad = [x for x in report if x[3] or x[1] == 0]
    print('notices: %d, rows: %d, notices with warnings: %d' % (len(report), len(out), len(bad)))
    for t, n, nl, p in bad:
        print(' - %s: %d rows, %d text lines%s' % (t, n, nl, ('; ' + ' | '.join(p[:4])) if p else ' (no text: scanned image?)'))

def tally(rows):
    hh = load_households()
    elec = {}
    conn = os.path.join(ROOT, 'data', 'kenya_county_connectivity.csv')
    for r in csv.DictReader(open(conn, encoding='utf-8')):
        elec[key(r['county'])] = float(r['electricity_access_pct'])
    good = [r for r in rows if r['county'] and r['hours'] != '']
    # 12 full calendar months ending the month before the newest notice's last date
    last = dt.date.fromisoformat(max(r['outage_date'] for r in good))
    end = last.replace(day=1) - dt.timedelta(days=1)
    start = end.replace(year=end.year - 1) + dt.timedelta(days=1)
    s12, e12 = start.isoformat(), end.isoformat()
    sall = FULL_COVERAGE_START
    res = []
    for c in COUNTIES:
        mine = [r for r in good if r['county'] == c and sall <= r['outage_date'] <= e12]
        yr = [r for r in mine if r['outage_date'] >= s12]
        h12 = sum(float(r['hours']) / int(r['shared_counties']) for r in yr)
        hall = sum(float(r['hours']) / int(r['shared_counties']) for r in mine)
        connected = hh[c] * elec[key(c)] / 100
        res.append({'county': c, 'windows_12m': len(yr), 'hours_12m': round(h12, 1),
                    'days_with_outage_12m': len({r['outage_date'] for r in yr}),
                    'connected_hh_est': round(connected),
                    'hours_12m_per_100k_connected_hh': round(h12 / connected * 1e5, 1) if connected else '',
                    'windows_since_sep2024': len(mine), 'hours_since_sep2024': round(hall, 1),
                    'period_12m': '%s to %s' % (s12, e12), 'period_since_sep2024': '%s to %s' % (sall, e12)})
    for col, rk in (('hours_12m', 'rank_hours_12m'), ('hours_12m_per_100k_connected_hh', 'rank_per_100k_12m')):
        for i, r in enumerate(sorted(res, key=lambda r: -float(r[col] or 0))):
            r[rk] = i + 1
    with open(OUT_COUNTY, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(res[0].keys()))
        w.writeheader(); w.writerows(res)
    tot_h = sum(r['hours_12m'] for r in res)
    tot_c = sum(r['connected_hh_est'] for r in res)
    meta = {'start': s12, 'end': e12, 'hours': round(tot_h), 'windows': sum(r['windows_12m'] for r in res),
            'nat_per100k': round(tot_h / tot_c * 1e5, 1), 'notices': len({r['source_pdf'] for r in good}),
            'missing_weeks': MISSING_WEEKS_12M}
    embed(res, meta)

# Weeks inside the current 12-month window with no notice in KPLC's archive.
# Update by hand if the archive is patched.
MISSING_WEEKS_12M = ['2026-02-23 to 2026-03-01']

def embed(res, meta):
    """Write the county tally into index.html as one JS line (single-file map)."""
    path = os.path.join(ROOT, 'index.html')
    src = open(path, encoding='utf-8', newline='').read()
    m = re.search(r'^var KENYA_GEOJSON\s*=\s*(.*?);?\s*$', src, re.M)
    names = [f['properties']['county'] for f in json.loads(m.group(1).rstrip(';'))['features']]
    bykey = {key(n): n for n in names}
    data = {'_meta': meta}
    for r in res:
        # whole hours, rounded half up so the map, county pages and blog show the same figure
        data[bykey[key(r['county'])]] = {'h': int(r['hours_12m'] + 0.5), 'w': r['windows_12m'], 'd': r['days_with_outage_12m'],
                                         'p': r['hours_12m_per_100k_connected_hh'], 'rp': r['rank_per_100k_12m'],
                                         'rh': r['rank_hours_12m']}
    line = 'var KPLC_OUTAGES=' + json.dumps(data, separators=(',', ':'), ensure_ascii=False) + ';'
    nl = '\r\n' if '\r\n' in src else '\n'
    if re.search(r'^var KPLC_OUTAGES=.*$', src, re.M):
        src = re.sub(r'^var KPLC_OUTAGES=.*$', lambda _: line, src, count=1, flags=re.M)
    else:
        anchor = re.search(r'^function employmentFor\(name\).*$', src, re.M)
        ins = (nl + '// Planned maintenance outages from KPLC weekly notices. Written by tools/kplc_outages.py' + nl
               + line + nl + 'function outagesFor(name){ return _byCounty(KPLC_OUTAGES, name); }')
        src = src[:anchor.end()] + ins + src[anchor.end():]
    open(path, 'w', encoding='utf-8', newline='').write(src)
    print('index.html: KPLC_OUTAGES updated (%s to %s)' % (meta['start'], meta['end']))

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if cmd in ('fetch', 'all'):
        fetch()
    if cmd in ('parse', 'all'):
        budget = float(sys.argv[2]) if len(sys.argv) > 2 and cmd == 'parse' else None
        parse(budget)
