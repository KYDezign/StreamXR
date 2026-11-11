# agent_pack.py: пакет промпта для одной задачи бэклога.
# python agent_pack.py B11 | python agent_pack.py --next | python agent_pack.py B11 --print
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'backlog.json'
AG = ROOT / 'agents'
LOGS = ROOT / 'logs'
ORDER = {'P0': 0, 'P1': 1, 'P2': 2, 'P3': 3, 'P4': 4}


def load():
    if not DB.exists():
        print('Нет backlog.json. Сначала: python backlog.py show')
        sys.exit(1)
    return json.loads(DB.read_text(encoding='utf-8'))


def read_or(path, limit=12000):
    return path.read_text(encoding='utf-8')[:limit] if path.exists() else ''


def ready(d):
    m = {t['id']: t for t in d['tasks']}
    out = []
    for t in d['tasks']:
        if t['status'] not in ('todo', 'doing'):
            continue
        if all(m[x]['status'] == 'done' for x in t['deps'] if x in m):
            out.append(t)
    return sorted(out, key=lambda t: (t['status'] != 'doing', ORDER.get(t['pri'], 9), t['id']))


def build(d, t):
    m = {x['id']: x for x in d['tasks']}
    rs = d.get('resume') or {}
    deps = ['%s %s (%s)' % (x, m[x]['title'], m[x]['status']) for x in t['deps'] if x in m]
    blocked = any(m[x]['status'] != 'done' for x in t['deps'] if x in m)
    L = ['# Пакет задачи %s' % t['id'], '']
    L.append('Задача: %s' % t['title'])
    L.append('Приоритет: %s. Зона и роль: %s. Статус: %s' % (t['pri'], t['zone'], t['status']))
    if deps:
        L.append('Зависимости: ' + '; '.join(deps))
    if blocked:
        L.append('ВНИМАНИЕ: зависимости не закрыты. Начинать нельзя.')
    if t.get('note'):
        L.append('Заметка: ' + t['note'])
    L.append('')
    if rs.get('file'):
        L.append('Точка продолжения: %s:%s' % (rs['file'], rs.get('line') or ''))
        if rs.get('note'):
            L.append('Что дальше: ' + rs['note'])
        L.append('')
    L.append('## Роль (agents/%s.md)' % t['zone'])
    L.append('')
    L.append(read_or(AG / (t['zone'] + '.md')) or '(нет файла роли agents/%s.md)' % t['zone'])
    L.append('')
    L.append('## Канон (agents/PRINCIPLES.md)')
    L.append('')
    L.append(read_or(AG / 'PRINCIPLES.md'))
    L.append('')
    L.append('## Порядок работы')
    L.append('1. Читать только участки файлов из точки, проект целиком не читать.')
    L.append('2. Правка: fs_edit с длинным уникальным якорем, после правки перечитать участок.')
    L.append('3. Проверка: python verify_python.py и python check_project.py.')
    L.append('4. Записать шаг: python agent_log.py add --role %s ...' % t['zone'])
    L.append('5. Перед паузой: python backlog.py at --file ... --line ... --note "..."')
    L.append('6. Закончено: python backlog.py done %s' % t['id'])
    L.append('')
    L.append('## Формат ответа')
    L.append('До 10 строк: что сделано (файл:строка), что осталось, какая проверка, статус, строка коммита.')
    return '\n'.join(L) + '\n'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('task', nargs='?')
    p.add_argument('--next', action='store_true')
    p.add_argument('--print', dest='show', action='store_true')
    g = p.parse_args()
    d = load()
    if g.next:
        r = ready(d)
        if not r:
            print('Готовых задач нет. python backlog.py show')
            return 1
        t = r[0]
    elif g.task:
        t = next((x for x in d['tasks'] if x['id'] == g.task), None)
        if not t:
            print('Нет задачи %s' % g.task)
            return 1
    else:
        print('Укажите номер задачи или --next')
        return 1
    text = build(d, t)
    if g.show:
        print(text)
        return 0
    LOGS.mkdir(exist_ok=True)
    out = LOGS / ('pack_%s.md' % t['id'])
    out.write_text(text, encoding='utf-8', newline='\n')
    print('Пакет: %s (%d символов)' % (out, len(text)))
    print('Задача: [%s] %s, роль %s' % (t['id'], t['title'], t['zone']))
    print('Вставить содержимое файла в чат первым сообщением.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
