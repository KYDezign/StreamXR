# -*- coding: utf-8 -*-
"""model_loader.py — загрузка моделей Ollama с прогрессом.
  model_loader.py status              — список загруженных моделей
  model_loader.py pull <model>        — загрузить модель (выводит прогресс в stdout)
  model_loader.py pull_all            — загрузить все рекомендуемые модели
"""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RECOMMENDED = ['qwen3:14b', 'qwen2.5-coder:14b', 'qwen3-vl:8b', 'qwen3.5:9b']


def which(name):
    w = subprocess.run(['where', name], capture_output=True, text=True, errors='replace')
    return w.stdout.splitlines()[0].strip() if w.returncode == 0 and w.stdout.strip() else None


def status():
    ollama = which('ollama')
    if not ollama:
        print(json.dumps({'error': 'Ollama не найдена в PATH'}))
        return 1
    try:
        r = subprocess.run([ollama, 'list'], capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            print(json.dumps({'error': r.stderr.strip()}))
            return 1
        lines = r.stdout.strip().splitlines()
        models = []
        for line in lines[1:]:
            parts = line.split()
            if parts:
                models.append({'name': parts[0], 'size': parts[1] if len(parts) > 1 else ''})
        print(json.dumps({'models': models, 'recommended': RECOMMENDED}))
        return 0
    except Exception as e:
        print(json.dumps({'error': str(e)}))
        return 1


def pull(model):
    ollama = which('ollama')
    if not ollama:
        print(json.dumps({'error': 'Ollama не найдена'}))
        return 1
    print(f'Загрузка {model}...')
    try:
        p = subprocess.Popen([ollama, 'pull', model], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding='utf-8', errors='replace')
        for line in p.stdout:
            line = line.strip()
            if line:
                print(line)
        p.wait()
        if p.returncode == 0:
            print(f'Модель {model} загружена.')
        else:
            print(f'Ошибка загрузки {model}')
        return p.returncode
    except Exception as e:
        print(f'Ошибка: {e}')
        return 1


def pull_all():
    for m in RECOMMENDED:
        pull(m)
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if cmd == 'status': return status()
    if cmd == 'pull' and len(sys.argv) > 2: return pull(sys.argv[2])
    if cmd == 'pull_all': return pull_all()
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
