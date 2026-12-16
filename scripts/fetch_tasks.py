#!/usr/bin/env python3
"""Читает очередь заданий агента из Google Таблицы «CRM Digital Legacy».

Тот же источник, что у локальной службы «Пульса»:
«Задания агента!A1:N» и «Материалы для отправки!B5».
Требует авторизованный gws с правом чтения таблицы.
"""
import json, subprocess, sys, datetime
from zoneinfo import ZoneInfo

SID = '1Usiqv4Q-xEUiUqF4RA0agPm6x8sur4voeOXpqQQdvL0'


def gws_batch(ranges):
    params = json.dumps({
        'spreadsheetId': SID,
        'ranges': ranges,
        'valueRenderOption': 'FORMATTED_VALUE'
    }, ensure_ascii=False)
    last = None
    for _ in range(2):
        result = subprocess.run(
            ['gws', 'sheets', 'spreadsheets', 'values', 'batchGet', '--params', params],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode == 0:
            return json.loads(result.stdout).get('valueRanges', [])
        last = result
    raise SystemExit('gws error: ' + (last.stderr or '')[-300:])


def main():
    ranges = ["'Задания агента'!A1:N", "'Материалы для отправки'!B5"]
    queue, proposal = gws_batch(ranges)
    rows = queue.get('values', [])
    header = rows[0] if rows else []
    if len(header) < 2 or header[0] != 'ID задания' or header[1] != 'Статус':
        raise SystemExit('Неожиданные заголовки очереди заданий')
    proposal_url = ''
    try:
        proposal_url = (proposal.get('values') or [['']])[0][0] or ''
    except Exception:
        pass

    def cell(row, index):
        return row[index] if index < len(row) else ''

    items = []
    for row in rows[1:]:
        if not row or not cell(row, 0):
            continue
        item = {
            'id': cell(row, 0), 'status': cell(row, 1), 'priority': cell(row, 2),
            'type': cell(row, 3), 'channel': cell(row, 4), 'crmId': cell(row, 5),
            'title': cell(row, 6), 'source': cell(row, 7), 'request': cell(row, 8),
            'result': cell(row, 11), 'resultLink': cell(row, 12), 'checkedAt': cell(row, 13),
        }
        if item['type'] == 'Черновик письма' and item['status'] == 'Готово' and item['result']:
            item['draftReadyAt'] = item['checkedAt']
        items.append(item)

    now = datetime.datetime.now(ZoneInfo('Europe/Moscow'))
    data = {
        'fetchedAt': now.strftime('%d.%m.%Y, %H:%M') + ' МСК',
        'items': items,
        'proposalURL': proposal_url,
    }
    out = sys.argv[sys.argv.index('--out') + 1]
    with open(out, 'w', encoding='utf-8') as handle:
        json.dump(data, handle, ensure_ascii=False)
    print('OK', data['fetchedAt'], 'tasks', len(items))


if __name__ == '__main__':
    main()
