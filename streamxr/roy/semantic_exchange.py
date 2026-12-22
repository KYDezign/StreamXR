"""Offline exchange of a project-scoped Entity / Metric JSON-LD projection.

This is a fixed compact profile, not a general JSON-LD processor. Contexts are
compared, never dereferenced. The caller must pass an authorised pair of documents.
Only counts and revision digests leave the validator. It does not certify data.
"""
from collections import Counter
import hashlib
import json
import math
import re
from urllib.parse import quote


_LIMIT = 100_000
_SCOPE = ("project", "projectId", "project_id", "projectKey", "project_key")
_QUALITIES = ("demo", "scenario")


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _text(row, name):
    value = row.get(name)
    _require(type(value) is str and 0 < len(value) <= 8192 and value.strip(),
             "Нет обязательного поля " + name)
    return value


def _scope(row, project):
    _require(type(row) is dict and all(row.get(k, project) == project for k in _SCOPE),
             "Запись вне проекта.")


def _rows(project, document):
    _scope(document, project)
    graph = document.get("@graph")
    _require(type(graph) is list and len(graph) <= _LIMIT, "Неверный размер графа.")
    context = document.get("@context", {})
    _require(type(context) is dict and not {"@import", "@base"}.intersection(context)
             and not any(type(v) is dict and "@context" in v for v in context.values()),
             "Допустим только локальный контекст.")
    return graph


def _digest(document):
    try:
        raw = json.dumps(document, sort_keys=True, ensure_ascii=False, allow_nan=False,
                         separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        raise ValueError("Некорректный формат снимка.") from None
    h = hashlib.sha256(raw)
    h.update(b"\n")
    return h.hexdigest()


def _record(project, row, kind, revision):
    _scope(row, project)
    _require(row.get("@type") == kind and "@context" not in row, "Неверный тип записи.")
    iri = _text(row, "@id")
    _require(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9+.-]*:[^\s<>]+", iri), "Неверный идентификатор.")
    for key in ("id", "title", "source", "revision"):
        _text(row, key)
    _require(revision is None or row["revision"] == revision, "Несогласованные ревизии.")
    return iri


def _tree(parents):
    """Linear walk, including very deep trees and cycles without roots."""
    seen = set()
    for start in parents:
        path = set()
        node = start
        while node is not None and node not in seen:
            _require(node in parents and node not in path, "Неизвестный родитель или цикл.")
            path.add(node)
            node = parents[node]
        seen.update(path)
    roots = sum(p is None for p in parents.values())
    _require(roots == 1, "Нужен один корень иерархии.")
    return roots


def _period(value, quality):
    calendar = re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])", value)
    offset = quality == "scenario" and re.fullmatch(r"[TТ]\+[0-9]{1,12} [сs]", value)
    _require(calendar or offset, "Неизвестный период или смещение вне сценария.")


def load_domain(project: str, entities: dict, metrics: dict) -> dict:
    """Validate a complete snapshot before exposing any aggregate."""
    _require(type(project) is str and re.fullmatch(r"[\w.-]{1,128}", project)
             and project not in (".", ".."), "Нужен идентификатор проекта.")
    objects, facts = _rows(project, entities), _rows(project, metrics)
    _require(entities.get("@context") == metrics.get("@context"), "Разные контексты.")
    nodes, keys, parents, functions, managers = {}, set(), {}, {}, {}
    revision = None
    reviews = relations = 0
    for row in objects:
        ident = _record(project, row, "Entity", revision)
        revision = row["revision"]
        key = _text(row, "key")
        _text(row, "type")
        _require(key not in keys and ident not in nodes, "Повтор сущности.")
        if ":entity:" in ident:
            _require(ident.endswith(":entity:" + quote(key, safe="")), "Ключ не соответствует сущности.")
        keys.add(key)
        nodes[ident] = row
        parents[ident] = _text(row, "parent") if "parent" in row else None
        managers[ident] = _text(row, "manager") if "manager" in row else parents[ident]
        if "functionTitle" in row:
            _text(row, "functionTitle")
            functions[ident] = _text(row, "functionParent") if "functionParent" in row else None
        else:
            _require("functionParent" not in row, "Необъявленная функция.")
        if "functionReview" in row:
            _require("function" not in row, "Противоречие статуса функции.")
            _text(row, "functionReview")
            reviews += 1
        if "quality" in row:
            _require(row["quality"] == "nominal", "Недопустимый статус сущности.")
    roots = _tree(parents)
    _tree(managers)
    if functions:
        _tree(functions)
    for row in objects:
        if "location" in row:
            _require(_text(row, "location") in nodes, "Неизвестное расположение.")
        if "function" in row:
            _require(_text(row, "function") in functions, "Неизвестная функция.")
        links = row.get("relation", [])
        _require(type(links) is list and len(links)+relations <= 5*_LIMIT, "Неверный список связей.")
        relations += len(links)
        for link in links:
            _scope(link, project)
            _require(_text(link, "target") in nodes, "Неизвестная цель связи.")
            _text(link, "role")

    periods, count = {}, Counter()
    seen, signatures = set(), set()
    for row in facts:
        ident = _record(project, row, "Metric", revision)
        _require(ident not in seen and ident not in nodes, "Повтор идентификатора.")
        seen.add(ident)
        owner = _text(row, "owner")
        _require(owner in nodes, "Нет владельца показателя.")
        _text(row, "unit")
        quality = _text(row, "quality")
        _require(quality in _QUALITIES, "Разрешены только demo и scenario.")
        period = _text(row, "period")
        _period(period, quality)
        signature = (owner, row["id"], period)
        _require(signature not in signatures, "Повтор измерения.")
        signatures.add(signature)
        if ":metric:" in ident and ":entity:" in owner:
            prefix = owner.split(":entity:", 1)[0]
            encoded = ":".join(quote(v, safe="") for v in (nodes[owner]["key"], row["id"], period))
            _require(ident == prefix + ":metric:" + encoded, "Измерение не связано с владельцем или периодом.")
        for field in ("fact", "plan") if "plan" in row else ("fact",):
            value = row.get(field)
            _require((type(value) is int and value.bit_length() <= 1024) or
                     (type(value) is float and math.isfinite(value)), "Некорректное числовое значение.")
        count[quality] += 1
        periods.setdefault(period, dict.fromkeys(_QUALITIES, 0))[quality] += 1
    hashes = dict(entities=_digest(entities), metrics=_digest(metrics))
    return dict(schema=1, entities=len(nodes), metrics=len(facts), roots=roots,
                relations=relations, functionReview=reviews, sha256=hashes,
                quality={q: count[q] for q in _QUALITIES}, periods=dict(sorted(periods.items())),
                fingerprint=_digest([1, project, hashes]))


def inspect_export(project, folder):
    """Read only the two fixed local files selected by an operator, without fetching contexts."""
    from pathlib import Path

    root = Path(folder).resolve(strict=True)
    _require(root.is_dir(), "Требуется папка выгрузки.")

    def unique(pairs):
        record = dict(pairs)
        _require(len(record) == len(pairs), "Повтор поля JSON.")
        return record

    def finite(value):
        raise ValueError("Недопустимое числовое значение в JSON.")

    documents, files = [], {}
    for key in ("entities", "metrics"):
        path = root / (key + ".jsonld")
        _require(path.is_file() and not path.is_symlink() and path.resolve(strict=True).parent == root,
                 "Нужны обычные файлы в папке выгрузки.")
        limit = 128 * 1024 * 1024
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        _require(len(raw) <= limit, "Файл больше 128 МиБ.")
        files[key] = hashlib.sha256(raw).hexdigest()
        documents.append(json.loads(raw, object_pairs_hook=unique, parse_constant=finite))
    return dict(load_domain(project, *documents), fileSha256=files)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Сверка локальной выгрузки сущностей и показателей.")
    parser.add_argument("project")
    parser.add_argument("folder")
    args = parser.parse_args()
    try:
        evidence = inspect_export(args.project, args.folder)
    except (OSError, ValueError, RecursionError, UnicodeError, TypeError, OverflowError):
        parser.exit(1, "Не прошла проверка файлов entities.jsonld и metrics.jsonld. Проверьте проект и формат выгрузки.\n")
    print(json.dumps(evidence, ensure_ascii=False, indent=2))
