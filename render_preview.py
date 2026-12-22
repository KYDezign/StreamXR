# -*- coding: utf-8 -*-
"""render_preview.py — диспетчер превью редакторов.
  render_preview.py status            — что доступно на этом компьютере
  render_preview.py figma             — PNG через figma_bridge.figma_shot
  render_preview.py blender <file>    — GLB через blender -b
  render_preview.py unreal            — через MCP UE (если запущен)
"""
import json, os, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get('APPDATA', str(Path.home()))) / 'com.streamxr.desktop' / 'previews'


def uniq(seq):
    out = []
    for x in seq:
        if x and x not in out:
            out.append(x)
    return out


def which(name):
    w = subprocess.run(['where', name], capture_output=True, text=True, errors='replace')
    return uniq([l.strip() for l in (w.stdout or '').splitlines() if l.strip()]) if w.returncode == 0 else []


def running(image):
    r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ' + image], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return image.lower() in (r.stdout or '').lower()


def port_open(port):
    import socket
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=1.0):
            return True
    except Exception:
        return False


def status():
    print('=== Доступность редакторов ===')
    bl = which('blender')
    print('Blender: ' + (bl[0] if bl else 'НЕ найден (winget install Blender.Blender)'))
    print('Unreal MCP: ' + ('отвечает на :8000' if port_open(8000) else 'не отвечает — откройте проект и включите плагин'))
    print('Figma мост: ' + ('отвечает на :8765' if port_open(8765) else 'не отвечает — запустите StreamXR Bridge в Figma'))
    return 0


def figma_shot():
    import urllib.request
    try:
        with urllib.request.urlopen('http://127.0.0.1:8765/poll', timeout=5) as r:
            j = json.loads(r.read().decode('utf-8'))
        if not j.get('id'):
            print('Мост Figma не отвечает. Запустите плагин StreamXR Bridge в Figma.')
            return 1
        body = json.dumps({'id': j['id'], 'ok': False, 'data': 'StreamXR должен вызвать figma_shot через MCP-мост, этот скрипт только диагностирует связь.'}).encode('utf-8')
        with urllib.request.urlopen('http://127.0.0.1:8765/result', data=body, timeout=5) as r:
            r.read()
        print('Мост на связи. Для снимка попросите Stream: «сними превью текущего фрейма Figma».')
        return 0
    except Exception as e:
        print('Мост недоступен: ' + str(e))
        return 1


def blender_glb(path):
    if not path:
        print('blender: укажите путь к .blend'); return 1
    p = Path(path)
    if not p.exists():
        print('Файл не найден: ' + str(p)); return 1
    bl = which('blender')
    if not bl:
        print('Blender не установлен. winget install Blender.Blender'); return 1
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / (p.stem + '.glb')
    export = ROOT / 'scripts' / 'export_gltf.py'
    if not export.exists():
        print('Не найден ' + str(export)); return 1
    r = subprocess.run([bl[0], '-b', str(p), '--python', str(export), '--', str(out)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    if not out.exists():
        print('Экспорт не прошёл. stdout:\n' + (r.stdout or '')[-600:])
        return 1
    print(str(out))
    return 0


def unreal():
    if not port_open(8000):
        print('MCP UE не отвечает на :8000. Откройте проект в UE 5.8 и включите плагин ModelContextProtocol.')
        return 1
    print('UE MCP на связи. Для превью попросите Stream: «сними превью сцены UE» через коннектор unreal.')
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if cmd == 'status': return status()
    if cmd == 'figma': return figma_shot()
    if cmd == 'blender': return blender_glb(sys.argv[2] if len(sys.argv) > 2 else '')
    if cmd == 'unreal': return unreal()
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
