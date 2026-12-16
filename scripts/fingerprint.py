#!/usr/bin/env python3
"""Отпечаток содержимого CRM и очереди без отметок времени проверки.

Позволяет не плодить коммиты, когда Google Таблица не изменилась.
День в отпечатке сохраняет ежедневное обновление расчётных сроков.
"""
import json, sys, hashlib

crm_path, tasks_path = sys.argv[1:3]
crm = json.load(open(crm_path, encoding='utf-8'))
tasks = json.load(open(tasks_path, encoding='utf-8'))
day = (crm.get('asof') or '')[:10]
crm.pop('asof', None)
tasks.pop('fetchedAt', None)
payload = {'day': day, 'crm': crm, 'tasks': tasks}
raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
print(hashlib.sha256(raw).hexdigest())
