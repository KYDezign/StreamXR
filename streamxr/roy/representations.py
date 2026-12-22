"""Сверка цепочки объекта между редакторами. Только данные, без полномочий записи."""
from hashlib import sha256
import json
import re
from .ontology import _identifier, _require, _schema

# Индексируем по устойчивому ключу представления, а не по его отображаемому имени.
_KINDS = ("figma", "blender", "unreal", "card")


def digest(value):
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(",",":"))
    return sha256(raw.encode()).hexdigest()


def _id(value):
    _require(isinstance(value,str))
    return _identifier(value)


def _measurement(row):
    dim=row["dimension"]
    unit=row["unit"]
    _require(isinstance(dim,str) and unit in _schema()["units"].get(dim,()),"Неизвестная единица.")
    value=row["value"]
    _require(type(value) in (int,float) and abs(value)<=1e308,"Некорректное значение.")
    if dim=="count":
        _require(type(value) is int and value>=0)
    return dim,unit,value


def _index(rows, fields):
    _require(isinstance(rows,list) and 0<len(rows)<=4096)
    result={}
    for item in rows:
        _require(isinstance(item,dict) and item.keys()==fields)
        key=_id(item["id"])
        _require(key not in result, "Повтор идентификатора.")
        result[key]=item
    return result


def _facets(item, kind, expected, assets, observed):
    """Fixed typed shape; native links and properties must be read back independently."""
    parent=item["parent"]
    target=assets[parent]["links"][kind] if parent is not None else None
    _require(isinstance(observed,dict) and set(observed)=={"parent","relations","state","appearance"})
    _require(observed["parent"]==target,"Иерархия представления не совпала.")
    expected_links=expected["relations"]
    _require(isinstance(expected_links,dict) and len(expected_links)<=128)
    links={}
    for relation,other in expected_links.items():
        _id(relation)
        _require(_id(other) in assets and other!=item["id"],"Неизвестный объект связи.")
        links[relation]=assets[other]["links"][kind]
    _require(observed["relations"]==links,"Связи не совпали с источником.")
    _require(_id(expected["state"])==observed["state"],"Состояние не совпало.")
    props=expected["appearance"]
    got=observed["appearance"]
    _require(isinstance(props,dict) and isinstance(got,dict) and got.keys()==props.keys()
             and 0<len(props)<=32,"Нет признаков для сверки вида.")
    for key,value in props.items():
        _id(key)
        if isinstance(value,dict):
            actual=got[key]
            _require(isinstance(actual,dict) and actual.keys()==value.keys()=={"dimension","unit","value"})
            _require(_measurement(value)==_measurement(actual),"Размер расходится с источником.")
        else:
            _require(type(value) is bool or (isinstance(value,str) and 0<len(value)<=128 and value.isprintable()))
            _require(type(got[key]) is type(value) and got[key]==value,"Внешний вид не совпал.")


def compare(source, readings, *, project, owner, revision, sessions, since, now):
    """Эталон и активные сессии поступают отдельно от возвращаемых редактором данных.

    Сравнивается один и тот же показатель, включая единицу измерения.
    Макет не измеряет геометрию модели, а показывает значение её показателя.
    """
    _require(type(since) is int and type(now) is int and 0<since<=now)
    _require(isinstance(sessions,dict) and sessions and set(sessions)<=set(_KINDS))
    for session in sessions.values():
        _id(session)
    _require(isinstance(source,dict))
    facets="facets" in source
    _require(source.keys()=={"project","owner","source","assets"} | ({"facets"} if facets else set()))
    _require(source["project"]==_id(project) and source["owner"]==_id(owner))
    origin=_id(source["source"])
    _require(isinstance(revision,str) and digest(source)==revision,"Изменился исходный снимок.")
    assets=_index(source["assets"],{"id","parent","metric","dimension","unit","value","links"})
    if facets:
        _require(isinstance(source["facets"],dict) and source["facets"].keys()==assets.keys())
        for spec in source["facets"].values():
            _require(isinstance(spec,dict) and set(spec)=={"relations","state","appearance"})
    seen=set()
    for key,item in assets.items():
        _id(item["metric"])
        _measurement(item)
        _require(isinstance(item["links"],dict) and set(item["links"])==set(sessions))
        for kind,native in item["links"].items():
            _require(isinstance(native,str) and re.fullmatch(r"[\w.:-]{1,128}",native)
                     and (kind,native) not in seen, "Неоднозначная связь представления.")
            seen.add((kind,native))
        chain=set()
        parent=key
        while parent is not None:
            _require(_id(parent) in assets and parent not in chain,"Цикл или неизвестный родитель.")
            chain.add(parent)
            parent=assets[parent]["parent"]
    _require(isinstance(readings,list) and len(readings)==len(assets)*len(sessions))
    checked={}
    for row in readings:
        _require(isinstance(row,dict) and row.keys()=={"id","project","asset","kind","native","name","session",
                 "time","quality","metric","unit","dimension","value","revision","source"} | ({"facets"} if facets else set()))
        ident=_id(row["id"])
        kind,key=_id(row["kind"]),_id(row["asset"])
        _require(key in assets and kind in sessions and ident not in checked)
        link=(kind,row["native"])
        _require(assets[key]["links"][kind]==row["native"] and link in seen,"Объект не совпал.")
        seen.remove(link)
        _require(row["project"]==project and row["source"]==origin and row["session"]==sessions[kind])
        _require(row["revision"]==revision and row["quality"]=="verified")
        _require(type(row["time"]) is int and since<=row["time"]<=now)
        _require(isinstance(row["name"],str) and 0<len(row["name"])<=160 and row["name"].isprintable())
        _require(assets[key]["metric"]==row["metric"] and _measurement(assets[key])==_measurement(row),
                 "Показатель или измерение расходится с источником.")
        if facets:
            _facets(assets[key],kind,source["facets"][key],assets,row["facets"])
        checked[ident]=digest(row)
    _require(not seen, "Не все представления прочитаны.")
    return {"project":project,"owner":owner,"source":origin,"revision":revision,
            "assets":len(assets),"observations":len(checked),"evidence":digest(checked),"facets":facets,
            "representations":sorted(sessions),"complete":set(sessions)==set(_KINDS)}
