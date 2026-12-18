#!/usr/bin/env python3
"""Full verification: every event link (status, final URL, page title, og:image) and every event image (downloaded for review)."""
import json, os, re, ssl, sys, urllib.request, urllib.error, hashlib
from concurrent.futures import ThreadPoolExecutor
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130 Safari/537.36', 'Accept-Language': 'en,ar'}
events = json.load(open('scripts/verify_input.json', encoding='utf-8'))
os.makedirs('out/img', exist_ok=True); os.makedirs('out/og', exist_ok=True)
def get(url, maxb=2_000_000):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.geturl(), r.headers.get('content-type', ''), r.read(maxb)
    except urllib.error.HTTPError as e: return e.code, url, '', b''
    except Exception as e: return 'ERR ' + type(e).__name__ + ' ' + str(e)[:60], url, '', b''
def ext(ct, url):
    m = {'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/gif': 'gif'}
    return m.get(ct.split(';')[0].strip(), (url.split('?')[0].rsplit('.', 1)[-1] or 'bin')[:4])
def page(url):
    st, final, ct, body = get(url)
    txt = body.decode('utf-8', 'ignore')
    t = re.search(r'<title[^>]*>(.*?)</title>', txt, re.S | re.I)
    og = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', txt, re.I) or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image', txt, re.I)
    return st, final, (t.group(1).strip()[:90] if t else ''), (og.group(1) if og else '')
def work(e):
    rows = []
    for u in e['urls']:
        if not u.startswith('http'): rows.append((e['id'], 'URL', 'NOT-HTTP', u, '', '')); continue
        st, final, title, og = page(u)
        rows.append((e['id'], 'URL', st, u, final if final != u else '', title))
        if og and st == 200:
            s2, f2, ct, b = get(og)
            if s2 == 200 and b:
                fn = f"out/og/{e['id']}_{hashlib.md5(u.encode()).hexdigest()[:5]}.{ext(ct, og)}"
                open(fn, 'wb').write(b); rows.append((e['id'], 'OG', s2, og, fn, ''))
    if e.get('img'):
        s2, f2, ct, b = get(e['img'])
        ok = s2 == 200 and ct.startswith('image') and len(b) > 500
        if ok:
            fn = f"out/img/{e['id']}.{ext(ct, e['img'])}"; open(fn, 'wb').write(b)
        rows.append((e['id'], 'IMG', s2 if ok else f'{s2} {ct}', e['img'], fn if ok else '', ''))
    return e, rows
with ThreadPoolExecutor(8) as ex: res = list(ex.map(work, events))
bad = 0
with open('out/report.txt', 'w', encoding='utf-8') as rep:
    for e, rows in res:
        rep.write(f"\n## {e['id']} | {e['t']} | {e.get('d')} | {e.get('v')}\n")
        for r in rows:
            rep.write('  ' + ' | '.join(str(x) for x in r[1:]) + '\n')
            if r[1] in ('URL', 'IMG') and r[2] != 200: bad += 1
    rep.write(f'\nnon-200: {bad}\n')
print(open('out/report.txt', encoding='utf-8').read())
