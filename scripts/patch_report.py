#!/usr/bin/env python3
"""Готовит index.html «Пульса» для публичной статической версии.

Заменяет серверный /api/* на локальное чтение зашифрованных данных
(data/*.enc.json), вставляет shim.js в начало <body> и включает
режим «только чтение» для CRM и очереди заданий.
"""
import sys, pathlib

shim_path = pathlib.Path(__file__).with_name('shim.js')
source, target = map(pathlib.Path, sys.argv[1:3])
html = source.read_text(encoding='utf-8')
shim = shim_path.read_text(encoding='utf-8')

MARK = '<script id="pulse-static-shim">'
if MARK not in html:
    if '<body>' not in html:
        raise SystemExit('В отчёте не найден тег <body>')
    html = html.replace('<body>', '<body>\n' + MARK + '\n' + shim + '\n</script>', 1)
else:
    raise SystemExit('Отчёт уже содержит статическую вставку')

old_crm = 'const localCRM = location.origin === "http://127.0.0.1:8766";'
new_crm = 'const localCRM = location.origin === "http://127.0.0.1:8766" || !!window.__PULSE_STATIC__;'
old_tasks = 'const local = location.origin === "http://127.0.0.1:8766";'
new_tasks = 'const local = location.origin === "http://127.0.0.1:8766" || !!window.__PULSE_STATIC__;'

for old, new in ((old_crm, new_crm), (old_tasks, new_tasks)):
    if html.count(old) != 1:
        raise SystemExit('Ожидалась ровно одна вставка: ' + old)
    html = html.replace(old, new)

target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(html, encoding='utf-8')
print('OK', target, len(html))
