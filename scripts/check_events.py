#!/usr/bin/env python3
"""Check upcoming concert/theatre events: required fields and booking links.
Fails on missing data or links that are clearly dead (404/410/unknown host).
403/429/timeouts are reported as 'unknown' because ticket sites often block bots."""
import json, re, socket, sys, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
today = (datetime.now(timezone.utc) + timedelta(hours=2)).date().isoformat()
links, bad = {}, []
def add(url, name):
    if url and url.startswith('http'): links.setdefault(url, name)
for line in open('www/index.html', encoding='utf-8'):
    d = re.search(r"eventDate:\s*'(\d{4}-\d\d-\d\d)'", line)
    if d and d.group(1) >= today:
        i = re.search(r"\bid:\s*'([^']+)'", line)
        for u in re.findall(r"url:\s*'(https?://[^']+)'", line.split('img:')[0] if 'booking_links' not in line else re.sub(r"img:\s*\{[^}]*\}", '', line)):
            if not re.search(r'\.(jpe?g|png|webp)(\?|$)', u): add(u, i.group(1) if i else '?')
data = json.load(open('www/data/daily-live.json', encoding='utf-8'))
for e in data.get('theatres', []):
    if (e.get('eventDate') or '9999') < today: continue
    name = e.get('id') or '(no id)'
    for k in ('id', 'eventDate', 'url'):
        if not e.get(k): bad.append(f'{name}: missing {k}')
    if not (e.get('title_ar') and e.get('title_en')): bad.append(f'{name}: missing title')
    add(e.get('url'), name)
def check(item):
    url, name = item
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130 Safari/537.36'})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            body = r.read(300000).decode('utf-8', 'ignore')
            t = re.search(r'<title[^>]*>(.*?)</title>', body, re.S | re.I)
            if r.status == 200 and t and re.search(r'\b404\b|not found|page not found', t.group(1), re.I): return 'SOFT404', url, name
            return r.status, url, name
    except urllib.error.HTTPError as e: return e.code, url, name
    except urllib.error.URLError as e:
        return ('DNS' if isinstance(e.reason, socket.gaierror) else 'unknown: ' + str(e.reason)[:80]), url, name
    except Exception as e: return 'unknown: ' + type(e).__name__, url, name
with ThreadPoolExecutor(8) as ex:
    for st, url, name in ex.map(check, links.items()):
        dead = st in (404, 410, 'DNS', 'SOFT404')
        print('DEAD' if dead else 'ok  ' if st == 200 else '??  ', st, name, url)
        if dead: bad.append(f'{name}: dead link ({st}) {url}')
print(f'\n{len(links)} links checked, {len(bad)} problems')
for b in bad: print(' -', b)
sys.exit(1 if bad else 0)
