"""Read a pinned Blender workshop as data. Never import or execute a workshop file.

Only the bytes named in the final manifest are anchored by that first pin.
The separate history digest binds the previous manifests, operation journal and
patch evidence for subsequent use. Static call links do not prove execution.
"""
import ast
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import stat


_PATCHES = ("C_fix", "D_fix", "O_fix", "W_compat", "Zb_qa")
_SHA = re.compile("[0-9a-f]{64}")
_MAX = 262_144


def _check(ok):
    if not ok:
        raise ValueError("Нарушена целостность истории обучения.")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _digest(obj):
    return _sha(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",",":")).encode())


def _unique(items):
    result = dict(items)
    _check(len(items) == len(result))
    return result


def _read(root, *components):
    path = root
    for part in components:
        path = path / part
        info = path.lstat()
        _check(not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400)
    _check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= _MAX)
    _check(path.resolve(strict=True) == path)
    with path.open("rb") as f:
        raw = f.read(_MAX + 1)
    _check(len(raw) == info.st_size)
    return _sha(raw), raw.decode("utf-8-sig")


def _json(text):
    obj = json.loads(text, object_pairs_hook=_unique)
    _check(type(obj) is dict)
    return obj


def _pin(pins, key, digest):
    _check(type(pins[key]) is str and digest == pins[key].lower())


def _manifests(root, pins):
    previous, revisions = {}, []
    for i in range(1,12):
        sha, text = _read(root, "Проверка", f"v{i:02d}-inputs.json")
        if i == 11:
            _pin(pins, "manifest", sha)
        current = _json(text)
        _check(0 < len(current) <= 96 and list(current.items())[:len(previous)] == list(previous.items()))
        for name, value in current.items():
            _check(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", name) and _SHA.fullmatch(value))
        _check(len({key.casefold() for key in current}) == len(current))
        revisions.append(dict(revision=i, sha256=sha, modules=len(current), added=len(current)-len(previous)))
        previous = current
    return previous, revisions


def _operations(root, pins, required):
    sha, log = _read(root, "Рой", "операции.jsonl")
    active, completed, counts = set(), set(), Counter()
    profile, previous = None, 0
    for line in log.splitlines():
        if not line.strip():
            continue
        row = _json(line)
        name, state, stamp = row["label"], row["state"], row["t"]
        _check(type(stamp) in (float,int) and math.isfinite(stamp) and stamp >= previous)
        previous = stamp
        signature = tuple(row[k] for k in ("provider","model","effort","route"))
        _check(type(name) is str and name and all(type(x) is str and x for x in signature))
        _check(signature[-1] == "streamxr.roy.brain_mcp.roy_infer")
        _check(profile is None or signature == profile)
        profile = signature
        for key in ("provider","model","effort"):
            _check(key not in pins or pins[key] == row[key])
        counts[state] += 1
        if state == "started":
            _check(name not in active)
            active.add(name)
        else:
            _check(state in {"received","unconfirmed"} and name in active)
            active.remove(name)
            if state == "received":
                completed.add(name)
    _check(not active and required <= completed)
    return dict(sha256=sha, started=counts["started"], received=counts["received"],
                unconfirmed=counts["unconfirmed"])


def _tree(text):
    tree = ast.parse(text)
    _check(sum(1 for _ in ast.walk(tree)) <= 25_000)
    return tree


def _graph(manifest, sources):
    """Top-level definitions, alias captures and syntactic calls, in manifest order."""
    sequence, links, definitions = [], [], {}
    nodes = []
    for i, name in enumerate(manifest, 1):
        module = f"m{i:02d}"
        sequence.append(module)
        aliases = {}
        for node in _tree(sources[name]).body:
            if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Name)
                    and node.value.id in definitions and len(node.targets)==1
                    and isinstance(node.targets[0],ast.Name)):
                aliases[node.targets[0].id] = definitions[node.value.id]
            if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                continue
            _check(len(nodes) < 2048)
            fid = f"f{len(nodes)+1:04d}"
            nodes.append(dict(id=fid, module=module))
            if node.name in definitions:
                links.append(dict(source=fid,target=definitions[node.name],kind="redefines"))
            definitions[node.name] = fid
            calls = Counter(n.func.id for n in ast.walk(node) if isinstance(n,ast.Call)
                            and isinstance(n.func,ast.Name))
            for symbol, count in sorted(calls.items()):
                target = aliases.get(symbol, definitions.get(symbol))
                if target and target != fid:
                    links.append(dict(source=fid,target=target,count=count,
                                      kind="calls_previous" if symbol in aliases else "calls"))
            _check(len(links) <= 8192)
    return sequence, nodes, links


def _count(tree, cls):
    return sum(isinstance(n, cls) for n in ast.walk(tree))


def _lesson(tag, original, patch, final):
    # A specific intervention must be present in the pinned result. Reconstruct
    # the complete edit, not just an isolated word match or a model's explanation.
    if tag != "Zb_qa":
        old, new = patch["old"], patch["new"]
        _check(type(old) is str and type(new) is str and old and new and old != new)
        matches = original.count(old)
        _check(matches > 0)
        head, _, tail = original.rpartition(old)
        _check((head+new+tail).strip() == final.strip())
    else:
        _check(patch["code"].strip() == final.strip() and original.strip() != final.strip())
        matches = 1
    after = _tree(final)
    if tag in ("C_fix","D_fix"):
        _check(original.endswith(old) and new.startswith(old) and len(new) > len(old))
        try:
            _tree(original)
        except SyntaxError:
            pass
        else:
            raise ValueError("Не подтверждён разрыв исходного текста.")
        if tag == "C_fix":
            _check(matches == 1)
            return ("incomplete", "До сборки проверь синтаксис всего модуля и завершённость последней операции. "
                    "При обрыве восстанови недостающий фрагмент и проверь модуль заново.")
        _check(matches > 1)
        return ("ambiguous", "Когда фрагмент повторяется, найди место правки по окружающему контексту. "
                "После исправления сверь неизменность остальных совпадений и целостность модуля.")
    before = _tree(original)
    if tag == "O_fix":
        _check(_count(after,ast.Continue) > _count(before,ast.Continue)
               and _count(after,ast.If) > _count(before,ast.If))
        return ("selective", "Перед общей правкой материалов выдели исключения и группы по назначению. "
                "Сравни контрольные кадры до и после при одинаковом освещении.")
    if tag == "W_compat":
        def guards(tree):
            return sum(isinstance(n,ast.Call) and isinstance(n.func,ast.Name)
                       and n.func.id == "getattr" and len(n.args) == 3 for n in ast.walk(tree))
        _check(guards(after) >= guards(before)+2)
        return ("compatibility", "Сначала проверь доступность свойств в текущей версии редактора. "
                "Если необязательное свойство отсутствует, пропусти зависимую операцию и отметь ограничение.")
    def bounds(tree):
        return any(isinstance(n, ast.Attribute) and n.attr == "bound_box" for n in ast.walk(tree))
    _check(bounds(before) and not bounds(after))
    return ("local_bounds", "Сверяй привязку деталей по локальным границам каждой части. "
            "Проверь стыки в плане и сбоку. Не переноси общую рамку группы и размеры прежнего объекта.")


def _learn(root, pins):
    _check(isinstance(root, Path) and root.is_absolute() and root.resolve(strict=True) == root)
    _check(type(pins) is dict)
    manifest, revisions = _manifests(root,pins)
    operations = _operations(root,pins,set(manifest).union(_PATCHES))
    sources = {}
    for name, expected in manifest.items():
        sha, text = _read(root,"Исходники","Код",name+".py")
        _check(expected == sha)
        sources[name] = text.replace("\r\n","\n")
    sequence, nodes, links = _graph(manifest,sources)
    evidence, lessons = [], []
    for label in _PATCHES:
        prefix = label.split("_",1)[0] + "_"
        name, = (key for key in manifest if key.startswith(prefix))
        initial, draft = _read(root,"Рой",name+".json")
        patch_sha, patch = _read(root,"Рой",label+".json")
        original = _json(draft)["code"]
        kind, lesson = _lesson(label, original, _json(patch), sources[name])
        lessons.append(lesson)
        evidence.append(dict(kind=kind, module=sequence[list(manifest).index(name)], sha256=patch_sha,
                             original=initial, result=manifest[name], lesson=len(lessons)))
    history = _digest([revisions,operations["sha256"],evidence])
    if "history" in pins:
        _pin(pins,"history",history)
    if operations["unconfirmed"]:
        lessons.append("Если получение ответа не подтверждено, проверь сохранённый результат и журнал "
                       "перед повтором. Не засчитывай попытку как выполненное действие.")
    if any(link["kind"] == "calls_previous" for link in links):
        lessons.append("При расширении предыдущей версии явно проверь вызовы прежних функций. "
                       "После изменения проверь как новый результат, так и сохранность прежних возможностей.")
    report = dict(schema=1, manifest=revisions[-1]["sha256"], history=history, historyPinned="history" in pins,
                  revisions=revisions, modules=len(sequence), sequence=sequence, functions=len(nodes),
                  nodes=nodes, links=links, operations=operations, evidence=evidence, lessons=lessons)
    report["fingerprint"] = _digest(report)
    return report


def learn(root: Path, pins: dict) -> dict:
    """Return bounded neutral lessons only. No path, source excerpt or model output."""
    try:
        return _learn(root,pins)
    except (OSError,ValueError,TypeError,SyntaxError,KeyError,AttributeError,RecursionError,OverflowError):
        # Raise outside the handler so a log cannot include the path or source text.
        pass
    raise ValueError("Не удалось подтвердить материалы обучения.")
