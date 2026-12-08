#!/usr/bin/env python3
"""Сбор и сборка выпусков «Тренды HR» без ИИ.

  python scripts/trends.py collect [--dry-run]        # раз в день: RSS + Telegram -> data/pool/YYYY-MM.json
  python scripts/trends.py build [--period YYYY-MM-N]  # раз в 2 недели -> data/YYYY-MM-N.json

Выпуски выходят раз в две недели (решение Макса 2026-12-04): YYYY-MM-1 — с 1 по 15 число
(выходит 17-го), YYYY-MM-2 — с 16 до конца месяца (выходит 2-го числа следующего месяца).

Только стандартная библиотека Python. Источники и ключевые слова — в scripts/sources.json.
"""
import argparse, datetime as dt, email.utils, hashlib, html, json, os, re, sys, time
import urllib.parse, urllib.request, urllib.error
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
POOL = os.path.join(DATA, 'pool')
IMG = os.path.join(ROOT, 'images')
CFG = json.load(open(os.path.join(ROOT, 'scripts', 'sources.json'), encoding='utf-8'))
UA = 'Mozilla/5.0 (compatible; trends-hr-bot/1.0; +https://xop1tt.github.io/hr-trend-watching/)'
MSK = dt.timezone(dt.timedelta(hours=3))
MONTHS_GEN = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа',
              'сентября', 'октября', 'ноября', 'декабря']
MONTHS_NOM = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август',
              'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь']


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def fetch(url, binary=False, timeout=25, data=None, headers=None):
    h = {'User-Agent': UA, 'Accept-Language': 'ru,en;q=0.8'}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(6_000_000)
        if binary:
            return data, r.headers.get('Content-Type', '')
        cs = r.headers.get_content_charset() or 'utf-8'
        m = re.search(rb'encoding=["\']([\w-]+)', data[:200])
        if m:
            cs = m.group(1).decode()
        return data.decode(cs, 'replace')


def clean(s):
    s = html.unescape(re.sub(r'<br\s*/?>', '\n', s or '', flags=re.I))
    s = re.sub(r'<[^>]+>', ' ', s)
    s = html.unescape(s)
    return re.sub(r'[ \t\xa0]+', ' ', re.sub(r'\s*\n\s*', '\n', s)).strip()


def first_paragraph(s, limit=700):
    s = clean(s)
    para = next((p.strip() for p in s.split('\n') if len(p.strip()) > 40), s.strip())
    if len(para) > limit:
        cut = para[:limit]
        para = cut[:max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? ')) + 1] or cut.rstrip() + '…'
    return para


# Длина текстов карточки, чтобы блоки на сайте стояли вровень (решение Макса 2026-12-02)
LIMITS = {'title': 70, 'digest': 120, 'summary': 120}


def trim(s, limit):
    """Обрезает по границе слова и ставит многоточие, если текст длиннее лимита."""
    s = (s or '').strip()
    if len(s) <= limit:
        return s
    cut = s[:limit - 1].rsplit(' ', 1)[0].rstrip(' ,;:—-–')
    return cut + '…'


def first_sentence(s, limit=260):
    s = first_paragraph(s, 2000)
    m = re.match(r'(.{30,}?[.!?…])(\s|$)', s)
    out = m.group(1) if m else s
    return out if len(out) <= limit else out[:limit - 1].rsplit(' ', 1)[0] + '…'


def parse_date(s):
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except Exception:
        try:
            d = dt.datetime.fromisoformat(s.strip().replace('Z', '+00:00'))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=MSK)
    return d.astimezone(MSK)


def local(tag):
    return tag.rsplit('}', 1)[-1]


# ---------- отбор по ключевым словам ----------
def score(title, text):
    t, x = title.lower(), (title + ' ' + text).lower()
    if any(re.search(p, x) for p in CFG['exclude']):
        return 0
    sc = 0
    for p, w in CFG['hr_keywords'].items():
        if re.search(p, t):
            sc += 2 * w
        elif re.search(p, x):
            sc += w
    if sc and re.search(r'москв', x):
        sc += 1
    return sc


def ad_score(title, text):
    """Рынок труда в рекламной индустрии: нужна и отрасль, и тема труда."""
    al = CFG.get('adlabor')
    if not al:
        return 0
    x = (title + ' ' + text).lower()
    if any(re.search(p, x) for p in CFG['exclude']):
        return 0
    if not any(re.search(p, x) for p in al['industry']):
        return 0
    t = title.lower()
    if not any(re.search(p, t) for p in al['labor']):
        return 0  # тема труда должна быть в заголовке
    sc = 0
    for p, w in al['labor'].items():
        if re.search(p, t):
            sc += 2 * w
        elif re.search(p, x):
            sc += w
    if sc and any(re.search(p, t) for p in al['industry']):
        sc += 2
    return sc


def categorize(title, text):
    x = (title + ' ' + text).lower()
    hits = []
    for cat, pats in CFG['categories'].items():
        n = sum(1 for p in pats if re.search(p, x))
        if n:
            hits.append((n, cat))
    hits.sort(key=lambda h: -h[0])
    cats = [c for _, c in hits[:2]]
    return cats or ['Рынок труда и подбор']


def tags_for(title, text):
    x = (title + ' ' + text).lower()
    t = ['ru']
    if any(re.search(p, x) for p in CFG['categories']['ИИ и технологии']):
        t.append('ai')
    return t


# ---------- источники ----------
def lenient_rss(xml):
    """Last resort for broken XML: rebuild <item> elements with regexes."""
    root = ET.Element('rss')
    for block in re.findall(r'<item\b.*?</item>', xml, re.S):
        it = ET.SubElement(root, 'item')
        for tag in ('title', 'link', 'description', 'pubDate'):
            m = re.search(r'<%s[^>]*>(.*?)</%s>' % (tag, tag), block, re.S)
            if m:
                v = m.group(1).strip()
                v = re.sub(r'^<!\[CDATA\[(.*)\]\]>$', r'\1', v, flags=re.S)
                ET.SubElement(it, tag).text = html.unescape(v) if tag != 'description' else v
        m = re.search(r'<enclosure[^>]+url=["\']([^"\']+)', block)
        if m:
            ET.SubElement(it, 'enclosure', url=m.group(1), type='image/jpeg')
    return root


def read_rss(src):
    xml = fetch(src['url'])
    try:
        root = ET.fromstring(xml.encode('utf-8', 'replace'))
    except ET.ParseError:
        # some feeds have stray '&' or control characters: repair and retry once
        xml = re.sub(r'&(?!(?:[a-zA-Z]+|#\d+|#x[0-9a-fA-F]+);)', '&amp;', xml)
        xml = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', xml)
        try:
            root = ET.fromstring(xml.encode('utf-8', 'replace'))
        except ET.ParseError:
            root = lenient_rss(xml)
    out = []
    for it in root.iter():
        if local(it.tag) not in ('item', 'entry'):
            continue
        f = {}
        img = None
        for ch in it:
            n = local(ch.tag)
            if n == 'link':
                f['link'] = ch.attrib.get('href') or (ch.text or '').strip()
            elif n in ('title', 'description', 'summary', 'pubDate', 'published', 'updated', 'date', 'encoded', 'content') and ch.text:
                f.setdefault(n, ch.text)
            elif n == 'source' and ch.text:
                f['source'] = ch.text.strip()
            elif n == 'enclosure' and 'image' in ch.attrib.get('type', 'image'):
                img = img or ch.attrib.get('url')
            elif n in ('content', 'thumbnail') and ch.attrib.get('url') and ch.attrib.get('medium', 'image') == 'image':
                img = img or ch.attrib.get('url')
        title = clean(f.get('title', ''))
        link = (f.get('link') or '').strip()
        if not title or not link:
            continue
        body = f.get('encoded') or f.get('content') or f.get('description') or f.get('summary') or ''
        if not img:
            m = re.search(r'<img[^>]+src=["\']([^"\']+)', body)
            img = m.group(1) if m else None
        d = parse_date(f.get('pubDate') or f.get('published') or f.get('updated') or f.get('date'))
        it = {'title': title, 'url': link, 'text': clean(body), 'date': d.isoformat() if d else None,
              'image': img, 'source': src['name']}
        if src.get('google'):
            # Google Новости: «Заголовок - Издание», текста нет, ссылка через news.google.com
            outlet = f.get('source') or ''
            if outlet and title.endswith(' - ' + outlet):
                it['title'] = title[:-len(outlet) - 3].strip()
            it.update(text='', image=None, source=outlet or 'Google Новости', google=True)
            g = CFG['google_news']
            if re.search(g['foreign_source'], outlet, re.I) or re.search(g['foreign_title'], it['title'].lower()):
                continue  # только российские СМИ и российский рынок
        out.append(it)
    return out


def google_sources():
    g = CFG.get('google_news') or {}
    for q in g.get('queries', []):
        url = 'https://news.google.com/rss/search?' + urllib.parse.urlencode(
            {'q': f"{q} when:{g.get('when', '2d')}", 'hl': 'ru', 'gl': 'RU', 'ceid': 'RU:ru'})
        yield {'name': 'Google Новости: ' + q, 'url': url, 'google': True}


def google_resolve(url):
    """Ссылка news.google.com/rss/articles/<id> -> адрес статьи в издании (или None)."""
    m = re.search(r'/articles/([^/?#]+)', url)
    if not m:
        return None
    gid = m.group(1)
    try:
        page = fetch('https://news.google.com/articles/' + gid, timeout=15)
        sg = re.search(r'data-n-a-sg="([^"]+)"', page).group(1)
        ts = re.search(r'data-n-a-ts="([^"]+)"', page).group(1)
        inner = json.dumps(['garturlreq', [['X', 'X', ['X', 'X'], None, None, 1, 1, 'US:en', None, 1, None, None, None, None, None, 0, 1],
                                           'X', 'X', 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0], gid, int(ts), sg])
        body = urllib.parse.urlencode({'f.req': json.dumps([[['Fbv4je', inner, None, 'generic']]])}).encode()
        resp = fetch('https://news.google.com/_/DotsSplashUi/data/batchexecute', timeout=15, data=body,
                     headers={'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8'})
        arr = json.loads(resp.split('\n\n', 1)[1])
        return json.loads(arr[0][2])[1]
    except Exception as e:
        log(f'  google resolve failed: {type(e).__name__}: {e}')
        return None


def meta(page, *names):
    alt = '|'.join(re.escape(n) for n in names)
    m = re.search(r'<meta[^>]+(?:property|name)=["\'](?:%s)["\'][^>]+content=["\']([^"\']+)' % alt, page) or \
        re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:%s)["\']' % alt, page)
    return clean(html.unescape(m.group(1))) if m else None


def enrich(it):
    """Для новостей из Google Новостей: настоящая ссылка, описание и фото со страницы издания."""
    if not it.get('google'):
        return it
    real = google_resolve(it['url'])
    if not real:
        return it
    it['url'] = real
    if it.get('all_sources'):
        it['all_sources'][0] = (it['all_sources'][0][0], real)
    try:
        page = fetch(real, timeout=15)
    except Exception:
        return it
    desc = meta(page, 'og:description', 'description', 'twitter:description')
    if desc and len(desc) > 40:
        it['text'] = desc
    it['image'] = meta(page, 'og:image', 'twitter:image')
    return it


def read_telegram(channel, pages=1):
    out, before = [], None
    for _ in range(pages):
        page = fetch(f'https://t.me/s/{channel}' + (f'?before={before}' if before else ''))
        blocks = re.split(r'(?=<div class="tgme_widget_message_wrap)', page)
        ids = []
        for b in blocks:
            m = re.search(r'data-post="%s/(\d+)"' % re.escape(channel), b)
            if not m:
                continue
            pid = int(m.group(1)); ids.append(pid)
            tm = re.search(r'<div class="tgme_widget_message_text[^>]*>(.*?)</div>', b, re.S)
            text = clean(tm.group(1)) if tm else ''
            if len(text) < 40:
                continue
            dm = re.search(r'<time[^>]+datetime="([^"]+)"', b)
            im = re.search(r"tgme_widget_message_photo_wrap[^>]+background-image:url\('([^']+)'\)", b) or \
                re.search(r"tgme_widget_message_video_thumb[^>]+background-image:url\('([^']+)'\)", b)
            d = parse_date(dm.group(1)) if dm else None
            out.append({'title': text.split('\n')[0][:160], 'url': f'https://t.me/{channel}/{pid}', 'text': text,
                        'date': d.isoformat() if d else None, 'image': im.group(1) if im else None,
                        'source': 'Telegram: ' + channel, 'telegram_id': pid})
        if not ids:
            break
        before = min(ids)
    return out


def month_of(item):
    return item['date'][:7] if item.get('date') else None


def load_pool(month):
    p = os.path.join(POOL, month + '.json')
    pool = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    for k in ('news', 'company', 'adlabor'):
        pool.setdefault(k, {})
    return pool


def save_json(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')


def collect(dry=False):
    pools, stats = {}, []
    def add(kind, it):
        m = month_of(it)
        if not m:
            return
        pool = pools.setdefault(m, load_pool(m))
        key = hashlib.sha1(it['url'].encode()).hexdigest()[:12]
        if key not in pool[kind]:
            it['found'] = dt.datetime.now(MSK).isoformat(timespec='seconds')
            pool[kind][key] = it
            return True
    for src in list(CFG['rss']) + list(google_sources()):
        if src.get('google'):
            time.sleep(3)  # Google отвечает 429 на частые запросы
        try:
            items = read_rss(src)
        except Exception as e:
            stats.append(f"FAIL {src['name']}: {type(e).__name__}: {e}"); continue
        kept = 0
        ad = 0
        for it in items:
            it['score'] = score(it['title'], it['text']) - (1 if it.get('google') else 0)
            if it['score'] >= CFG['min_score'] and add('news', it):
                kept += 1
            s_ad = ad_score(it['title'], it['text'])
            if s_ad >= CFG.get('adlabor', {}).get('min_score', 99) and add('adlabor', dict(it, score=s_ad)):
                ad += 1
        stats.append(f"ok   {src['name']}: {len(items)} items, {kept} new HR, {ad} new ad-labor")
    co = CFG['company']
    try:
        posts = read_telegram(co['telegram'], pages=co.get('pages', 2))
        kept = 0
        for it in posts:
            x = it['text'].lower()
            it['score'] = sum(1 for p in co['keywords'] if re.search(p, x))
            if it['score'] and add('company', it):
                kept += 1
        stats.append(f"ok   Telegram {co['telegram']}: {len(posts)} posts, {kept} new relevant")
    except Exception as e:
        stats.append(f"FAIL Telegram {co['telegram']}: {type(e).__name__}: {e}")
    for s in stats:
        log(s)
    if dry:
        g = next((it for pool in pools.values() for it in pool['news'].values() if it.get('google')), None)
        if g:
            e = enrich(dict(g))
            log(f"google check: {g['title'][:80]} -> {e['url'][:100]} | text {len(e['text'])} chars | image {bool(e.get('image'))}")
        for m, pool in pools.items():
            log(f'--- {m}: {len(pool["news"])} news, {len(pool["adlabor"])} ad-labor, {len(pool["company"])} company')
            for it in sorted(pool['news'].values(), key=lambda i: -i['score'])[:15]:
                log(f"  [{it['score']}] {it['source']}: {it['title'][:110]}")
            for it in sorted(pool['adlabor'].values(), key=lambda i: -i['score'])[:10]:
                log(f"  [AD {it['score']}] {it['source']}: {it['title'][:110]}")
            for it in list(pool['company'].values())[:8]:
                log(f"  [RR {it['score']}] {it['title'][:110]}")
        return
    for m, pool in pools.items():
        save_json(os.path.join(POOL, m + '.json'), pool)


# ---------- сборка выпуска ----------
def words(s):
    return {w for w in re.findall(r'[а-яёa-z0-9]{4,}', s.lower())}


def og_image(url):
    try:
        page = fetch(url, timeout=15)
    except Exception:
        return None
    m = re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)', page) or \
        re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\']', page)
    return html.unescape(m.group(1)) if m else None


def store_image(url, month, key):
    """Скачивает фото в images/YYYY-MM/, чтобы ссылки не протухали (особенно Telegram)."""
    if not url:
        return None
    if url.startswith('//'):
        url = 'https:' + url
    try:
        data, ctype = fetch(url, binary=True, timeout=20)
    except Exception:
        return url
    ext = {'image/png': '.png', 'image/webp': '.webp', 'image/gif': '.gif'}.get(ctype.split(';')[0], '.jpg')
    if not ctype.startswith('image/') or len(data) > 3_000_000 or len(data) < 2000:
        return None
    rel = f'images/{month}/{key}{ext}'
    os.makedirs(os.path.join(IMG, month), exist_ok=True)
    open(os.path.join(ROOT, rel), 'wb').write(data)
    return rel


def human_date(iso):
    d = dt.datetime.fromisoformat(iso)
    return f'{d.day} {MONTHS_GEN[d.month - 1]} {d.year}'


def card(it, month, key, with_geo=True):
    cats = categorize(it['title'], it['text'])
    x = (it['title'] + ' ' + it['text']).lower()
    img = it.get('image') or (None if re.match(r'https://(t\.me|news\.google\.com)/', it['url']) else og_image(it['url']))
    c = {
        'title': trim(it['title'], LIMITS['title']),
        'area': ', '.join(cats),
        'date': human_date(it['date']),
        'sources': [{'title': s, 'url': u} for s, u in it.get('all_sources', [(it['source'], it['url'])])],
        'fact': first_paragraph(it['text']) or it['title'],
        'digest': first_sentence(it['text'], LIMITS['digest']) if len(it['text']) > 60 else '',
        'cats': cats,
    }
    if with_geo:
        c['geo'] = 'Россия, Москва' if 'москв' in x else 'Россия'
        c['tags'] = tags_for(it['title'], it['text'])
        c['section'] = cats[0]
    im = store_image(img, month, key)
    if im:
        c['image'] = im
    return c


def default_period(today=None):
    """17-го и позже — первая половина текущего месяца, иначе — вторая половина прошлого."""
    today = today or dt.datetime.now(MSK).date()
    if today.day >= 16:
        return today.strftime('%Y-%m') + '-1'
    prev = today.replace(day=1) - dt.timedelta(days=1)
    return prev.strftime('%Y-%m') + '-2'


def period_info(pid):
    """'2026-12-1' -> месяц, первый и последний день, подпись. 'YYYY-MM' — весь месяц (старые выпуски)."""
    parts = pid.split('-')
    y, m = int(parts[0]), int(parts[1])
    last = ((dt.date(y, m, 28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)).day
    half = parts[2] if len(parts) > 2 else None
    lo, hi = {'1': (1, 15), '2': (16, last)}.get(half, (1, last))
    label = f'{MONTHS_NOM[m - 1]} {y}' if not half else f'{lo}–{hi} {MONTHS_GEN[m - 1]} {y}'
    return f'{y:04d}-{m:02d}', dt.date(y, m, lo), dt.date(y, m, hi), label


def in_period(item, start, end):
    if not item.get('date'):
        return False
    d = dt.datetime.fromisoformat(item['date']).astimezone(MSK).date()
    return start <= d <= end


def dedupe(items):
    picked = []
    for n in items:
        w = words(n['title'])
        dup = next((p for p in picked if len(w & words(p['title'])) / max(1, len(w | words(p['title']))) > 0.45), None)
        if dup:
            dup.setdefault('all_sources', [(dup['source'], dup['url'])]).append((n['source'], n['url']))
            continue
        picked.append(dict(n))
    return picked


def build(period=None, force=False):
    period = period or default_period()
    month, start, end, label = period_info(period)
    idx_p = os.path.join(DATA, 'index.json')
    idx = json.load(open(idx_p, encoding='utf-8'))
    if period in idx['issues'] and not force:
        log(f'{period} уже опубликован, пропускаю'); return
    if month in idx['issues'] and period != month and not force:
        log(f'{month} уже вышел месячным выпуском, пропускаю {period}'); return
    pool = load_pool(month)
    news = [n for n in pool['news'].values() if in_period(n, start, end)]
    news.sort(key=lambda n: (-n['score'], n['date']))
    picked = dedupe(news)
    # не больше 3 новостей одной темы, итого до max_signals
    final, per_cat = [], {}
    for n in picked:
        c = categorize(n['title'], n['text'])[0]
        if per_cat.get(c, 0) >= 3:
            continue
        per_cat[c] = per_cat.get(c, 0) + 1
        final.append(n)
        if len(final) >= CFG['max_signals']:
            break
    if len(final) < CFG['min_signals']:
        log(f'Недостаточно новостей за {period}: {len(final)} < {CFG["min_signals"]}, выпуск не публикуется')
        sys.exit(2)
    final = [enrich(n) for n in final]
    summary = [trim(n['title'], LIMITS['summary']) for n in final[:3]]
    final.sort(key=lambda n: (categorize(n['title'], n['text'])[0], n['date']))
    signals = [card(n, period, f's{i + 1}') for i, n in enumerate(final)]
    issue = {
        'id': period, 'month': label,
        'period': {'from': start.isoformat(), 'to': end.isoformat()},
        'published': dt.datetime.now(MSK).date().isoformat(),
        'auto': True,
        'summary': summary,
        'signals': signals, 'vacancies': [],
    }
    # Рынок труда в рекламной индустрии (отдельная категория, Макс 2026-12-04)
    al = CFG.get('adlabor')
    ads = []
    if al:
        used = {n['url'] for n in final}
        cand = [a for a in pool['adlabor'].values() if in_period(a, start, end) and a['url'] not in used]
        cand.sort(key=lambda a: (-a['score'], a['date']))
        ads = [enrich(a) for a in dedupe(cand)[:al['max_items']]]
        if ads:
            ads.sort(key=lambda a: a['date'])
            issue['adlabor'] = {'title': al['title'], 'about': al['about'],
                                'items': [card(a, period, f'a{i + 1}') for i, a in enumerate(ads)]}
    co_cfg = CFG['company']
    cos = sorted((c for c in pool['company'].values() if in_period(c, start, end)), key=lambda c: (-c['score'], c['date']))[:co_cfg['max_items']]
    if cos:
        cos.sort(key=lambda c: c['date'])
        issue['company'] = {'title': co_cfg['title'], 'about': co_cfg['about'],
                            'channel': 'https://t.me/' + co_cfg['telegram'], 'site': co_cfg['site'],
                            'items': [card(c, period, f'c{i + 1}', with_geo=False) for i, c in enumerate(cos)]}
    save_json(os.path.join(DATA, period + '.json'), issue)
    if period not in idx['issues']:
        idx['issues'].append(period); idx['issues'].sort()
        save_json(idx_p, idx)
    log(f'Выпуск {period}: {len(signals)} новостей, {len(ads)} о рынке труда в рекламе, {len(cos)} в блоке компании')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['collect', 'build'])
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--period', help='YYYY-MM-1 (1–15 число) или YYYY-MM-2 (16 – конец месяца)')
    ap.add_argument('--month', help='устаревшее имя для --period')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    collect(a.dry_run) if a.cmd == 'collect' else build(a.period or a.month, a.force)
