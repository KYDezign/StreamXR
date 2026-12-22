"""Conservative semantic drafts over one already authorised project snapshot.

Names and aggregate evidence only. No database handles, arbitrary queries, raw
values, model calls, filesystem or approval authority. Callers must partition
untagged rows first. A covered reference is a candidate, not a certified fact.
"""
from collections import Counter, defaultdict
import hashlib
import json
import re
import unicodedata


_MAX_TABLES, _MAX_ROWS, _MAX_CELLS = 64, 20_000, 250_000
_MAX_COLUMNS = 1024
_SCOPE = {"project", "projectid", "projectkey"}
_KEYS = ("id", "key", "code", "uuid")
_TYPES = {type(None): "null", str: "text", int: "integer", float: "number",
          bool: "boolean", list: "array", dict: "object"}


def _name(raw):
    """Normalise naming conventions only. Never normalise a value before a join."""
    if type(raw) is not str or not re.fullmatch(r"@?[\w][\w -]{0,62}", raw):
        raise ValueError("Недопустимое имя элемента каталога.")
    text = unicodedata.normalize("NFKC", raw).lstrip("@")
    text = re.sub(r"(?<=[a-zа-яё0-9])(?=[A-ZА-ЯЁ])", "_", text)
    name = re.sub(r"[ _-]+", "_", text).strip("_").casefold()
    if not name or not re.fullmatch(r"\w+", name):
        raise ValueError("Пустое имя элемента каталога.")
    return name


def _terms(name):
    """Limited English inflection avoids guessing arbitrary domain synonyms."""
    if name.endswith("ies") and len(name) > 4:
        return (name, name[:-3] + "y")
    if name.endswith("s") and not name.endswith(("ss", "us", "is")) and len(name) > 3:
        return (name, name[:-1])
    return (name,)


def _identity(value):
    if type(value) is int and value.bit_length() <= 64:
        return value
    if type(value) is str and 0 < len(value) <= 256 and value.strip():
        return value
    return None


def _profile(project, rows, available):
    columns, labels, tags = defaultdict(list), {}, Counter()
    cells = 0
    for row in rows:
        if type(row) is not dict:
            raise ValueError("Ожидалась строка таблицы.")
        cells += len(row)
        if cells > available:
            raise ValueError("Превышен размер снимка.")
        for raw, value in row.items():
            col = _name(raw)
            if col.replace("_", "") in _SCOPE:
                if type(value) is not str or value != project:
                    raise ValueError("Строка вне области проекта.")
                tags[raw] += 1
                continue
            if labels.setdefault(col, raw) != raw or len(labels) > 128:
                raise ValueError("Неоднозначная или слишком широкая таблица.")
            if type(value) not in _TYPES:
                raise ValueError("Значение вне схемы.")
            columns[col].append(value)
    if any(n != len(rows) for n in tags.values()):
        raise ValueError("Часть строк без привязки к проекту.")
    return columns, labels, cells


def _key(terms, columns, total):
    # A bad id must not silently fall back to an accidentally unique description.
    for family in _KEYS:
        names = [name for name in (family, *(term + "_" + family for term in terms))
                 if name in columns]
        if not names:
            continue
        if len(names) != 1:
            return None, None, set(), "ambiguous_key"
        col = names[0]
        values = columns[col]
        if (len(values) != total or any(_identity(v) is None for v in values)
                or len({type(v) for v in values}) != 1):
            return None, None, set(), "invalid_key"
        unique = set(values)
        if len(unique) != total:
            return None, None, set(), "duplicate_key"
        return col, family, unique, "unique"
    return None, None, set(), "no_key"


def _draft(identifier, label, aliases, source, **attributes):
    return dict(id=identifier, label=label, aliases=sorted(set(aliases) - {label}),
                source=source, status="draft", **attributes)


def _link(result, source, name, candidates, profiles):
    """A name match alone never establishes a reference, even on an empty sample."""
    _, columns, labels, total = profiles[source]
    field = labels[name]
    values = columns[name]
    checked = sum(v is not None for v in values)
    group = dict(id="link:" + source + "." + field, source="table:" + source,
                 sourceColumn=field, target=None, targetColumn=None, status="unresolved")
    evidence = dict(checked=checked, matched=0, missing=total-checked, candidates=len(candidates))
    if len(candidates) != 1:
        reason = "ambiguous_target" if candidates else "no_target"
    else:
        target, expected = candidates[0]
        concept, _, _, _ = profiles[target]
        key, family, unique, state = concept
        group["target"] = "table:" + target
        if not key:
            reason = state
        elif expected and expected != family:
            reason = "key_mismatch"
        else:
            group["targetColumn"] = profiles[target][2][key]
            matched = sum(_identity(v) in unique for v in values)
            evidence["matched"] = matched
            reason = ("no_values" if not checked else "unmatched" if matched != checked
                      else "incomplete" if checked != total else "covered")
    group["evidence"] = dict(**evidence, reason=reason)
    if reason == "covered":
        group["status"] = "draft"
        result["relationships"].append(group)
    else:
        result["unresolved"].append(group)


def compile_catalog(project: str, tables: dict[str, list[dict]]) -> dict:
    """Compile project-local concepts, metrics and links, without mutating input.

    Fingerprint covers scope, vocabulary, measured shape and reference coverage.
    It is intentionally not a row checksum or permission to query a data source.
    """
    if (type(project) is not str or not re.fullmatch(r"[\w.-]{1,128}", project)
            or project in (".", "..") or type(tables) is not dict or len(tables) > _MAX_TABLES):
        raise ValueError("Проверьте проект и таблицы снимка.")
    names = {key: _name(key) for key in tables}
    if len(set(names.values())) != len(names):
        raise ValueError("Имена таблиц неоднозначны.")
    terms = {key: _terms(name) for key,name in names.items()}
    refs = defaultdict(list)
    for table, aliases in terms.items():
        for alias in aliases:
            refs[alias].append((table, None))
            for family in _KEYS:
                refs[alias+"_"+family].append((table, family))
    result = dict(schema=1, concepts=[], relationships=[], metrics=[], unresolved=[])
    profiles = {}
    row_count = cell_count = column_count = 0
    for table in sorted(names):
        rows = tables[table]
        if type(rows) is not list or row_count + len(rows) > _MAX_ROWS:
            raise ValueError("Превышено число строк или неизвестен формат таблицы.")
        columns, labels, size = _profile(project, rows, _MAX_CELLS-cell_count)
        cell_count += size
        row_count += len(rows)
        column_count += len(labels)
        if column_count > _MAX_COLUMNS:
            raise ValueError("Слишком много полей.")
        identity = _key(terms[table], columns, len(rows))
        profiles[table] = identity, columns, labels, len(rows)
        key = labels.get(identity[0])
        fields = []
        for col in sorted(columns):
            values = columns[col]
            types = sorted({_TYPES[type(v)] for v in values if v is not None})
            fields.append(dict(name=labels[col], types=types, missing=len(rows)-sum(v is not None for v in values)))
        label = names[table].replace("_", " ")
        aliases = [table, *(s for s in terms[table] if len(refs[s]) == 1)]
        result["concepts"].append(_draft("table:"+table, label, aliases, table, key=key,
                                        columns=fields, evidence=dict(rows=len(rows), reason=identity[3])))
        result["metrics"].append(_draft("rows:"+table, "Число строк · "+label, ["строки "+label], table,
                                        rule="count_rows", unit="строка", concept="table:"+table))
        if key:
            result["metrics"].append(_draft("distinct:"+table, "Уникальные объекты · "+label,
                                            ["объекты "+label], table+"."+key,
                                            rule="count_distinct", unit="объект", concept="table:"+table))
    for table, (_, columns, _, _) in profiles.items():
        own = {alias+"_"+kind for alias in terms[table] for kind in _KEYS}
        for col in sorted(columns):
            if col in _KEYS or col in own:
                continue
            candidates = [pair for pair in refs.get(col, ()) if pair[0] != table]
            if candidates or col.endswith(tuple("_"+kind for kind in _KEYS)):
                _link(result, table, col, candidates, profiles)
    raw = json.dumps([project, result], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    result["fingerprint"] = hashlib.sha256(raw.encode()).hexdigest()
    return result
