#!/usr/bin/env python3
"""Синхронизация Пульса CRM с Google Таблицей «CRM Digital Legacy».
Читает CRM, Касания, Календарь событий, База поиска и отправляет данные на сервер Пульса.
  --push URL --secret S   отправить на сервер (можно повторять --push)
  --out FILE              сохранить JSON в файл
Код выхода: 0 — успех, 1 — ошибка."""
import json, subprocess, sys, datetime, urllib.request, os, re
SID = '1Usiqv4Q-xEUiUqF4RA0agPm6x8sur4voeOXpqQQdvL0'
STAGES = ['Найден','Написали','Ответил','Интерес','Эскиз отправлен','Согласие','Регистрация','Первая выдача','Повторный поток']

def get(rng):
    p = json.dumps({'spreadsheetId': SID, 'range': rng, 'valueRenderOption': 'FORMATTED_VALUE'})
    for _ in range(2):
        r = subprocess.run(['gws','sheets','spreadsheets','values','get','--params',p], capture_output=True, text=True, timeout=180)
        if r.returncode == 0: return json.loads(r.stdout).get('values', [])
    raise SystemExit('gws error: ' + r.stderr[-300:])

def dt(s):
    try: return datetime.datetime.strptime(s.strip()[:10], '%d.%m.%Y').date()
    except Exception: return None

def pad(r, n): return r + [''] * (n - len(r))

def build():
    crm = get('CRM!A1:AM'); kas = get('Касания!A1:G'); cal = get('Календарь событий!A1:J'); base = get('База поиска!A1:Q')
    rows = [pad(r, 39) for r in crm[1:] if r and r[0].strip()]
    now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3); today = now.date()
    st = {}; out = {}; seg = {}
    for r in rows:
        st[r[15]] = st.get(r[15], 0) + 1; out[r[17]] = out.get(r[17], 0) + 1; seg[r[3]] = seg.get(r[3], 0) + 1
    byid = {r[0]: r for r in rows}
    if not crm or crm[0][:2] != ['ID', 'Имя / организация'] or not rows or len(byid) != len(rows):
        raise ValueError('Пустой лист CRM, неверные заголовки или повтор ID')
    if any(r[0].startswith('#') or r[15].startswith('#') or r[17].startswith('#') for r in rows):
        raise ValueError('Ошибка в ID, этапе или исходе CRM')
    work = [r for r in rows if r[17] == 'В работе' and r[25] != 'да']
    due = []
    for r in work:
        d = dt(r[19])
        if d and d <= today + datetime.timedelta(days=7):
            due.append({'id': r[0], 'n': r[1], 'seg': r[3], 'acc': r[8], 'stage': r[15], 'next': r[18], 'due': r[19],
                        'late': d < today, 'today': d == today, 'url': r[5], 'k': d.isoformat()})
    due.sort(key=lambda x: x['k'])
    hot = [{'id': r[0], 'n': r[1], 'seg': r[3], 'stage': r[15], 'next': r[18], 'due': r[19], 'url': r[5]}
           for r in work if r[15] in STAGES[3:]]
    hot.sort(key=lambda x: -STAGES.index(x['stage']))
    K = [pad(r, 7) for r in kas[1:] if r and r[0].strip()]
    kk = lambda r: dt(r[0]) or datetime.date(2000, 1, 1)
    K2 = sorted(enumerate(K), key=lambda t: (kk(t[1]), t[0]))[-60:][::-1]
    touches = [{'d': r[0], 'id': r[1], 'n': r[2], 'acc': r[3], 'dir': r[4], 'what': r[5], 'url': r[6]} for _, r in K2]
    activity = [dict(zip(('d','id','n','acc','dir','what','url'), row)) for row in K]
    measures = get('Метрики соцсетей!A1:K')
    wk = today - datetime.timedelta(days=6)
    week = sum(1 for r in K if kk(r) >= wk); inc = sum(1 for r in K if kk(r) >= wk and '←' in r[4])
    C = [pad(r, 10) for r in cal[1:] if r and r[0].strip()]
    events = sorted([{'date': r[0], 'org': r[1], 'id': r[2], 'ev': r[3], 'where': r[4], 'why': r[5], 'todo': r[6], 'act': r[7], 'src': r[8], 'status': r[9],
                      'k': (dt(r[0]) or datetime.date(2100, 1, 1)).isoformat()} for r in C], key=lambda e: e['k'])
    W2 = {}
    try: W2 = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'drafts_w2.json')))
    except Exception: pass
    W2D = datetime.date(2026, 11, 6)
    def draft(r):
        ac = (r[28] or '').strip()
        if len(ac) > 80 and not re.match(r'(?i)черновик|вставлен|см\.|нет', ac): return ac, 'CRM, колонка «Черновик»'
        w = W2.get(r[0]); lt = dt(r[11])
        if w and (not lt or lt <= W2D) and r[15] in ('Найден', 'Написали'): return w['text'], 'очередь волны 2 (06.11) — сверить с перепиской'
        return '', ''
    tl = []
    for r in work:
        d = dt(r[19]); lt = dt(r[11]); sil = (today - lt).days if lt else None
        ours = r[12].strip().lower() in ('они', 'автор', '← нам', 'нам')
        hotst = r[15] in STAGES[2:]
        if not ((d and d <= today) or (hotst and (ours or not d))): continue
        why = 'просрочено' if d and d < today else 'срок сегодня' if d == today else 'ответ за нами' if ours else 'нет срока'
        tx, src = draft(r)
        tl.append({'id': r[0], 'n': r[1], 'seg': r[3], 'city': r[6], 'acc': r[8], 'stage': r[15], 'next': r[18], 'due': r[19], 'why': why,
                   'late': bool(d and d < today), 'sil': sil, 'who': r[12], 'url': r[5], 'clink': r[27] if r[27].startswith('http') else '',
                   'dr': tx, 'drs': src, 'note': r[32][:400],
                   'k': (0 if why == 'просрочено' else 1 if why == 'срок сегодня' else 2 if why == 'ответ за нами' else 3, -STAGES.index(r[15]) if r[15] in STAGES else 0, -(sil or 0))})
    tl.sort(key=lambda x: x['k'])
    for x in tl: del x['k']
    def audience(value):
        m = re.fullmatch(r'(\d+(?:[.,]\d+)?)([kк]|тыс\.?)?', ''.join(value.lower().split()))
        if m:
            v = float(m[1].replace(',','.'))*(1000 if m[2] else 1)
            if v > 0 and v.is_integer(): return int(v)
    if crm[0][7]!='Аудитория':
        raise ValueError('CRM: проверьте колонку H')
    allc = []
    extra = {b[0]: pad(b, 17) for b in base[1:] if b and b[0] in byid}
    latest = {}
    links = {}
    for entry in K:
        latest[entry[1]] = entry
        if entry[6].startswith(('http://', 'https://')):
            links[entry[1]] = entry[6]
    for r in rows:
        b = extra.get(r[0], [''] * 17)
        last = latest.get(r[0], [''] * 7)
        tx, src = draft(r)
        allc.append({'id': r[0], 'audience':audience(r[7]), 'n': r[1], 'type': r[2], 'city': r[6], 'url': r[5],
                     'email': b[5], 'phone': b[6], 'tg': b[7], 'inst': b[8],
                     'first': r[10], 'lt': r[11], 'cnt': r[13], 'stage': r[15], 'out': r[17],
                     'last': b[14] or ' '.join(v for v in (last[0], last[4], last[5]) if v),
                     'net': b[15], 'clink': b[16] or links.get(r[0], ''),
                     'acc': r[8], 'seg': r[3], 'next': r[18], 'due': r[19], 'stop': r[25],
                     'note': (r[27] + ' ' + r[32]).strip(), 'rsn': r[36], 'ch': r[37], 'ver': r[38],
                     'dr': tx, 'drs': src})
    return {'activity': activity, 'postMeasures': [pad(r, 11) for r in measures[1:] if r and r[0]], 'searchCoverage': len(extra), 'asof': now.strftime('%d.%m.%Y %H:%M') + ' МСК', 'total': len(rows), 'work': len(work), 'stages': [[s, st.get(s, 0)] for s in STAGES],
            'outcomes': out, 'segments': seg, 'late': sum(1 for x in due if x['late']), 'today': sum(1 for x in due if x['today']),
            'due': due, 'hot': hot, 'touches': touches, 'week': week, 'week_in': inc, 'events': events, 'kas_total': len(K), 'all': allc, 'tday': tl}

def main():
    a = sys.argv; d = build(); data = json.dumps(d, ensure_ascii=False).encode()
    if '--out' in a: open(a[a.index('--out') + 1], 'wb').write(data)
    sec = a[a.index('--secret') + 1] if '--secret' in a else ''
    urls = [a[i + 1] for i, x in enumerate(a) if x == '--push']
    for u in urls:
        req = urllib.request.Request(u, data=data, method='POST', headers={'Content-Type': 'application/json', 'X-Sync-Secret': sec, 'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) Chrome/124 Safari/537.36'})
        with urllib.request.urlopen(req, timeout=60) as r: print('PUSH', u.split('/')[2], r.status, r.read()[:200].decode())
    print('OK', d['asof'], 'contacts', len(d['all']), 'touches', d['kas_total'], 'events', len(d['events']))
    return 0

if __name__ == '__main__':
    sys.exit(main())
