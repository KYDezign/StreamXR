# -*- coding: utf-8 -*-
"""programs.py — поиск, запуск и проверка редакторов на этом компьютере.
python programs.py scan             найти программы -> programs.json / programs.md
python programs.py status           что запущено, какие MCP-порты отвечают
python programs.py launch blender   запустить по id из programs.json
python programs.py ready unreal     запустить и дождаться MCP-порта
"""
import json, os, socket, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PF = os.environ.get('ProgramFiles', r'C:\Program Files')
PF86 = os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')
LAD = os.environ.get('LOCALAPPDATA', '')
PD = os.environ.get('ProgramData', r'C:\ProgramData')


def uniq(seq):
    out = []
    for x in seq:
        s = str(x)
        if s and s not in out:
            out.append(s)
    return out


def find_unreal():
    out = []
    base = Path(PF) / 'Epic Games'
    if base.exists():
        for d in sorted(base.glob('UE_*')):
            e = d / 'Engine' / 'Binaries' / 'Win64' / 'UnrealEditor.exe'
            if e.exists():
                out.append(e)
    man = Path(PD) / 'Epic' / 'EpicGamesLauncher' / 'Data' / 'Manifests'
    if man.exists():
        for f in man.glob('*.item'):
            try:
                j = json.loads(f.read_text(encoding='utf-8-sig'))
                loc = j.get('InstallLocation') or ''
                if loc:
                    e = Path(loc) / 'Engine' / 'Binaries' / 'Win64' / 'UnrealEditor.exe'
                    if e.exists():
                        out.append(e)
            except Exception:
                pass
    return uniq(out)


def find_blender():
    out = []
    for base in (Path(PF) / 'Blender Foundation', Path(PF86) / 'Blender Foundation'):
        if base.exists():
            for d in sorted(base.glob('Blender*')):
                e = d / 'blender.exe'
                if e.exists():
                    out.append(e)
    return uniq(out + which('blender'))


def find_figma():
    out = []
    base = Path(LAD) / 'Figma'
    if base.exists():
        for d in sorted(base.glob('app-*')):
            e = d / 'Figma.exe'
            if e.exists():
                out.append(e)
        e = base / 'Figma.exe'
        if e.exists():
            out.append(e)
    return uniq(out)


def find_office(exe):
    out = []
    for base in (Path(PF) / 'Microsoft Office', Path(PF86) / 'Microsoft Office'):
        for sub in ('root/Office16', 'root/Office15', 'Office16', 'Office15'):
            e = base / sub / exe
            if e.exists():
                out.append(e)
    return uniq(out)


def find_vscode():
    out = []
    for base in (Path(LAD) / 'Programs' / 'Microsoft VS Code', Path(PF) / 'Microsoft VS Code'):
        e = base / 'Code.exe'
        if e.exists():
            out.append(e)
    return uniq(out)


def which(name):
    w = subprocess.run(['where', name], capture_output=True, text=True, errors='replace')
    return uniq([l.strip() for l in (w.stdout or '').splitlines() if l.strip()]) if w.returncode == 0 else []


def running(image):
    r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ' + image], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return image.lower() in (r.stdout or '').lower()


def port_open(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=1.5):
            return True
    except Exception:
        return False


def scan():
    items = [
        {'id': 'unreal', 'name': 'Unreal Engine', 'image': 'UnrealEditor.exe', 'exe': find_unreal(), 'mcp': 8000,
         'note': 'MCP поднимает встроенный плагин ModelContextProtocol при открытом проекте'},
        {'id': 'blender', 'name': 'Blender', 'image': 'blender.exe', 'exe': find_blender(), 'mcp': None,
         'note': 'нужен аддон BlenderMCP и нажатый Connect; сервер uvx blender-mcp'},
        {'id': 'figma', 'name': 'Figma', 'image': 'Figma.exe', 'exe': find_figma(), 'mcp': 3845,
         'note': 'включить Dev Mode MCP server в настройках десктопного приложения'},
        {'id': 'powerpoint', 'name': 'PowerPoint', 'image': 'POWERPNT.EXE', 'exe': find_office('POWERPNT.EXE'), 'mcp': None,
         'note': 'подключается последним, нужен MCP-сервер Office'},
        {'id': 'word', 'name': 'Word', 'image': 'WINWORD.EXE', 'exe': find_office('WINWORD.EXE'), 'mcp': None, 'note': ''},
        {'id': 'excel', 'name': 'Excel', 'image': 'EXCEL.EXE', 'exe': find_office('EXCEL.EXE'), 'mcp': None, 'note': ''},
        {'id': 'vscode', 'name': 'VS Code', 'image': 'Code.exe', 'exe': find_vscode(), 'mcp': None, 'note': ''},
        {'id': 'uvx', 'name': 'uvx (запуск MCP-серверов)', 'image': 'uvx.exe', 'exe': which('uvx'), 'mcp': None, 'note': 'нужен для blender-mcp'},
        {'id': 'ollama', 'name': 'Ollama', 'image': 'ollama.exe', 'exe': which('ollama'), 'mcp': 11434, 'note': 'локальные модели'},
    ]
    for it in items:
        it['found'] = bool(it['exe'])
        it['running'] = running(it['image']) if it['exe'] else False
        it['mcp_open'] = port_open(it['mcp']) if it['mcp'] else None
    data = {'generated': time.strftime('%Y-%m-%d %H:%M'), 'programs': items}
    (ROOT / 'programs.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    lines = ['# Программы на этом компьютере', 'Обновлено: ' + data['generated'], '']
    for it in items:
        lines.append('- ' + it['id'] + ' (' + it['name'] + '): ' + ('найдено' if it['found'] else 'НЕ найдено')
                     + ('; запущено' if it['running'] else '; не запущено')
                     + ('' if it['mcp_open'] is None else ('; MCP-порт открыт' if it['mcp_open'] else '; MCP-порт закрыт')))
        if it['exe']:
            lines.append('    ' + it['exe'][0])
        if it['note']:
            lines.append('    ' + it['note'])
    (ROOT / 'programs.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    return 0


def load():
    p = ROOT / 'programs.json'
    if not p.exists():
        scan()
    return json.loads(p.read_text(encoding='utf-8-sig'))['programs']


def status():
    for it in load():
        r = running(it['image']) if it['exe'] else False
        m = port_open(it['mcp']) if it['mcp'] else None
        print(it['id'] + ': ' + ('запущено' if r else 'не запущено')
              + ('' if m is None else (', MCP отвечает' if m else ', MCP молчит')))
    return 0


def launch(pid, wait=False):
    it = next((x for x in load() if x['id'] == pid), None)
    if not it:
        print('Неизвестный id: ' + pid)
        return 1
    if not it['exe']:
        print('Программа не найдена: ' + it['name'] + '. Установите её или укажите путь вручную.')
        return 1
    if running(it['image']):
        print(it['name'] + ' уже запущена.')
    else:
        args = [it['exe'][0]] + sys.argv[3:]
        try:
            subprocess.Popen(args, close_fds=True, creationflags=0x00000008 | 0x00000200)
            print('Запуск: ' + args[0])
        except Exception as e:
            print('Не удалось запустить: ' + str(e))
            return 1
    if not it['mcp']:
        print('Для ' + it['name'] + ' порт MCP не задан. ' + (it['note'] or ''))
        return 0
    if not wait:
        print('Проверьте порт ' + str(it['mcp']) + ': python programs.py status')
        return 0
    for _ in range(60):
        if port_open(it['mcp']):
            print('MCP-порт ' + str(it['mcp']) + ' отвечает. Дальше: connectors.connect_connector id=' + pid)
            return 0
        time.sleep(2)
    print('Порт ' + str(it['mcp']) + ' не открылся за 120 с. ' + (it['note'] or ''))
    return 2


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'scan'
    if cmd == 'scan':
        return scan()
    if cmd == 'status':
        return status()
    if cmd == 'launch' and len(sys.argv) > 2:
        return launch(sys.argv[2], wait=False)
    if cmd == 'ready' and len(sys.argv) > 2:
        return launch(sys.argv[2], wait=True)
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
