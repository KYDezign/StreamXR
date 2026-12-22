"""Опись установки для проверки владельцем. В архив попадают только метаданные."""
from pathlib import Path
import hashlib, datetime as dt, os, json, sqlite3, zipfile, re
from collections import Counter
from . import escalation, peer_review


def build(out, version, revision):
    local = Path(os.environ["LOCALAPPDATA"])
    app = local/"Programs/StreamXR"
    home = local/"StreamXR/Roy"
    core = app/"data/profile/stream-core"
    repo = Path(__file__).resolve().parents[2]
    if Path((app/"data/repo-root.txt").read_text(encoding="utf-8-sig").strip()).resolve()!=repo:
        raise ValueError("Другой каталог исполнения")
    if version != (repo/"VERSION").read_text().strip():
        raise ValueError("Версии различаются")
    rows = {}
    def add(p, group):
        if not p.exists() or p in rows:
            return
        if p.is_dir():
            for child in sorted(p.iterdir()):
                if not child.is_symlink() and not child.is_junction():
                    add(child,group)
            return
        if p.suffix.lower() in (".jsonl",".log") or re.search("backup|before",str(p.relative_to(local if p.is_relative_to(local) else repo)),re.I):
            return
        if (not p.is_file() or p.resolve()!=p.absolute() or
            re.search(r"token|secret|password|credential|\.env\b|\.pem$|\.key$|__pycache__|\.pyc$|\.bak$|\.sqlite3-(wal|shm)$",str(p.relative_to(local if p.is_relative_to(local) else repo)),re.I)):
            return
        for _ in range(5):
            st=p.stat()
            with p.open("rb") as f:
                digest=hashlib.file_digest(f,"sha256").hexdigest()
            if st.st_mtime_ns==p.stat().st_mtime_ns or (st.st_size==p.stat().st_size and digest==hashlib.sha256(p.read_bytes()).hexdigest()):
                break
        else:
            raise RuntimeError("Файл меняется "+p.name)
        rows[p]=dict(group=group,path=str(p).replace(str(local),"%LOCALAPPDATA%"),bytes=st.st_size,
                     utc=dt.datetime.fromtimestamp(st.st_mtime,dt.timezone.utc).isoformat(),sha256=digest)
    add(app/"streamxr.exe","C/exe")
    for folder in (app/"resources").iterdir():
        add(folder,"C/resources/"+folder.name)
    for key in ("skills","knowledge","core","agents","ontology","standards","learning"):
        add(core/key,"C/"+key)
    for p in (core/"agents.json",core/"skills.json",core/"knowledge_manifest.json",core/"models.json",
              core/".seeded",core.parent/"fs_roots.json",app/"data/discovery.json",app/"data/repo-root.txt",
              home/"desktop-start.json",home/"learned/index.json",home/"roy.sqlite3"):
        add(p,"C/Roy" if p.is_relative_to(home) else "C/registry")
    for key in ("skills","ontology","agents","standards","frontend/src-tauri/src/knowledge_seed.tool.json"):
        add(repo/key,"D/"+key.split("/")[0])
    for file in (repo/"streamxr/roy").glob("*.py"):
        add(file,"D/roy")
    add(repo/"streamxr/roy/prompts.json","D/roy")
    with sqlite3.connect((home/"roy.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
        names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    tables=", ".join(sorted(names.intersection("goal_log roy_peer_lessons roy_methods roy_trials roy_review_turns dialogue roy_room_lines".split())))
    counts=Counter(r["group"] for r in rows.values())
    totals=[]
    for label in ("C","D"):
        subset=[r for r in rows.values() if r["group"].startswith(label+"/")]
        digests=Counter(r["sha256"] for r in subset)
        totals.append(f"{label} — {len(subset)} файлов, {sum(r['bytes'] for r in subset)} байт, {len(digests)} разных SHA-256, {sum(n>1 for n in digests.values())} групп совпадений, {sum(not r['bytes'] for r in subset)} пустых.")
    paths="\n".join(f"- {k} — {v}" for k,v in sorted(counts.items()))
    skills="\n".join("- "+str(p.relative_to(core)) for p,r in rows.items() if r["group"]=="C/skills")
    files="conversation attention executor analyst peer_conversation vision planning".split()
    refs=[]
    for name in files:
        src=(repo/"streamxr/roy"/(name+".py")).read_text(encoding="utf-8-sig").splitlines()
        refs.append(name+".py:"+str(next(i for i,l in enumerate(src,1) if "prompts.use(" in l or "_load_prompt(" in l)))
    report=fr"""# СТРИМ {version} · состав на C · WORK-0570-20261222
Два каталога данных на C и отдельное дерево на D. Автономная установка на одном диске не заявлена.
Снимок исходников {revision}. Редакция описи относится к текущим файлам.
{chr(10).join(totals)}
Снято {dt.datetime.now().astimezone().isoformat(timespec="seconds")}. Ответ на №229.
1. Приложение %LOCALAPPDATA%\Programs\StreamXR, профиль data\profile\stream-core внутри него.
Рой %LOCALAPPDATA%\StreamXR\Roy. В data\repo-root.txt указан {repo}.
Исполняемый файл {rows[app/'streamxr.exe']['sha256']}. Ссылки на Python относятся к дереву на D при замере. Версия EXE сама по себе не фиксирует редакцию этих файлов.

2. manifest.json содержит путь, размер в байтах, UTC и SHA-256 каждого учтённого файла. Разделы C и D посчитаны отдельно.
{paths}
Снимок основных компонентов. Фильтр имён backup и before исключает также навык резервирования карты UE. Все журналы .log и .jsonl исключены. Вне описи резервные копии, архивы обновлений, пользовательские проекты, история чатов, ключи, кэш WebView и содержимое журналов профиля. Конфигурация по списку в манифесте. Хеш базы относится к основному файлу на момент чтения, без WAL. Содержимого файлов в архиве нет.

3. В %LOCALAPPDATA%\StreamXR\Roy\roy.sqlite3 обнаружены таблицы {tables}.
goal_log — ход целей, roy_peer_lessons — замечания, roy_methods и roy_trials — приёмы и испытания, dialogue и roy_room_lines — сообщения. Отдельно у СТРИМа data\profile\journal.jsonl и data\profile\stream-core\chats. Индекс обучения Роя learned\index.json.

4. В streamxr/roy инструкции загружаются из prompts.json. Места вызова — {', '.join(refs)}.
Событие подготовки регламента фиксирует идентификаторы и хеш. Ответ и применение навыка проверяются отдельно.
Вопросы эскалации — {len(escalation.QUESTIONS)} штатных и свободный owner_question. Сводка без вердикта не закрывает задачу.

5. Навыки профиля и рабочие инструкции различаются. prompts.py использует SKILL.md из дерева разработки. executor.py читает реестры профиля. semantics.py разрешает связи через ontology/commands.json и knowledge_seed.tool.json.
## Команды сверки и результаты
PowerShell, из корня разработки
    $app = "$env:LOCALAPPDATA\Programs\StreamXR"
    (Get-Item "$app\streamxr.exe").VersionInfo.ProductVersion
    Get-Content "$app\data\repo-root.txt"
    Get-FileHash "$app\streamxr.exe" -Algorithm SHA256
    Get-ChildItem "$app\data\profile\stream-core\skills" -File -Recurse
    Select-String -Path streamxr/roy/*.py -Pattern 'prompts.use\(|def receipt|QUESTIONS =|now-600'
Результаты приведены в пунктах 1, 4 и в перечне ниже. Хеши рассчитаны чтением файлов, без выгрузки содержимого.

## Файлы навыков на C
{skills}
"""
    parts={"REPORT.md":report.encode(),"manifest.json":json.dumps(list(rows.values()),ensure_ascii=False,indent=1).encode()}
    parts["SHA256SUMS"]="".join(hashlib.sha256(v).hexdigest()+"  "+k+"\n" for k,v in parts.items()).encode()
    if any(str(local).lower() in v.decode().lower() for v in parts.values()):
        raise ValueError("Личный путь")
    out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(out/"report.zip","w",zipfile.ZIP_DEFLATED) as z:
        for name,value in parts.items():
            (out/name).write_bytes(value)
            z.writestr(name,value)
    return counts
