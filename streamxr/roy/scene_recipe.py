"""Bounded geometry data. Definitions are expanded once, in declaration order."""
import math
import re

from . import scene_plan


_LIMIT = 80
_LINES = 96
_CHARS = 8192
_DEFS = 12
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,2})?")
_ANGLES = (0, 90, 180, 270, -90)

PROMPT = (
    "Верни только данные строками, поля через пробел. Без кода, выражений, путей и комментариев. "
    f"До {_CHARS} знаков, {_LINES} строк, {_DEFS} определений. Итог и каждое определение по 1–{_LIMIT} деталей с повторами. "
    "Снаружи обычная деталь: id kind material x y z w d h yaw [nx ny dx dy]. id строго из задания. "
    "Для повторного использования напиши DEF имя на отдельной строке, внутри строки деталей БЕЗ id, затем END. "
    "Имя [a-z][a-z0-9_]{0,27} уникально. DEF внутри DEF запрещён. Определение само ничего не размещает. "
    "Внутри и снаружи можно размещать ранее завершённые блоки: USE имя x y z yaw [nx ny dx dy]. "
    "USE сначала поворачивает все детали блока вокруг его локального нуля, затем сдвигает их. "
    "Метры, десятичная точка, числа в пределах ±360. x y — центр, z — низ. yaw вокруг Z против часовой стрелки, "
    "0, 90, 180, 270 или -90. w d h от 0.1. Каждый полный габарит с поворотами и повторами в X ±100, Y ±60, Z 0…140. "
    "Квадратные скобки не пиши. Последние 4 поля необязательны, nx ny целые 1…10, шаги dx dy по осям X Y "
    "внешнего блока, при повторе ненулевые. kind: " + " ".join(scene_plan.KINDS) +
    ". material: " + " ".join(scene_plan.PALETTE) +
    ". Пример с двумя копиями:\nDEF pair\nbox blue -1 0 0 1 1 1 0\nsphere light 1 0 0 1 1 1 0\nEND\nUSE pair 0 0 0 90 2 1 4 0"
)


def _fail(line, reason):
    raise ValueError(f"строка {line}: {reason}")


def _number(raw, line):
    if len(raw) > 24 or not _NUMBER.fullmatch(raw):
        _fail(line, "нужно число с десятичной точкой без выражений")
    value = float(raw)
    if not math.isfinite(value) or abs(value) > 360:
        _fail(line, "число вне диапазона ±360")
    return value


def _array(fields, line):
    if not fields:
        return 1, 1, 0., 0.
    if not all(re.fullmatch("[0-9]{1,2}", s) and 1 <= int(s) <= 10 for s in fields[:2]):
        _fail(line, "nx и ny должны быть целыми от 1 до 10")
    nx, ny = map(int, fields[:2])
    dx, dy = (_number(s, line) for s in fields[2:])
    if (nx > 1 and not dx) or (ny > 1 and not dy):
        _fail(line, "для каждого повтора нужен ненулевой шаг")
    return nx, ny, dx, dy


def _append(out, fields, definitions, line):
    use = fields[0] == "USE"
    count = 6 if use else 9
    if len(fields) not in (count, count + 4):
        _fail(line, f"нужны {count} полей или ещё 4 для повторов, без id внутри DEF")
    nx, ny, dx, dy = _array(fields[count:], line)
    x, y, z = (_number(s, line) for s in fields[2:5])
    angle = _number(fields[count-1], line)
    if angle not in _ANGLES:
        _fail(line, "yaw может быть 0, 90, 180, 270 или -90")
    if z < 0:
        _fail(line, "отрицательный уровень основания z")
    if use:
        pieces = definitions.get(fields[1])
        if not pieces:
            _fail(line, "USE требует имени уже завершённого DEF")
    else:
        kind, material = fields[:2]
        if kind not in scene_plan.KINDS or material not in scene_plan.PALETTE:
            _fail(line, "неизвестная форма или материал")
        w, d, h = (_number(s, line) for s in fields[5:8])
        if min(w, d, h) < .1:
            _fail(line, "каждый размер w d h должен быть не меньше 0.1")
        pieces = [dict(kind=kind, material=material, x=0., y=0., z=0., w=w, d=d, h=h, yaw=angle)]
        angle = 0  # A primitive rotates about its own centre.
    if len(out) + nx * ny * len(pieces) > _LIMIT:
        _fail(line, f"с повторами получится больше {_LIMIT} деталей")
    quarter = int(angle // 90) % 4
    for i in range(nx):
        for j in range(ny):
            for item in pieces:
                u, v = item["x"], item["y"]
                rx, ry = ((u, v), (-v, u), (-u, -v), (v, -u))[quarter]
                cx, cy, cz = x + i*dx + rx, y + j*dy + ry, z + item["z"]
                yaw = (item["yaw"] + angle) % 360 if angle else item["yaw"]
                w, d = item["w"], item["d"]
                if yaw % 180:
                    w, d = d, w
                if abs(cx)+w/2 > 100 or abs(cy)+d/2 > 60 or cz+item["h"] > 140:
                    axis = "X" if abs(cx)+w/2 > 100 else "Y" if abs(cy)+d/2 > 60 else "Z"
                    _fail(line, f"габарит вне границы {axis}, проверь поворот и крайний повтор")
                out.append(dict(item, x=cx, y=cy, z=cz, yaw=yaw))


def compile_module(text, zone):
    """Return fresh standard item dictionaries. No code, I/O or recursive calls."""
    ident = zone.get("id") if isinstance(zone, dict) else None
    if not isinstance(ident, str) or not scene_plan.TAG.fullmatch(ident):
        _fail(1, "нужен корректный id участка")
    if not isinstance(text, str):
        _fail(1, "ожидается текст")
    if len(text) > _CHARS:
        _fail(text.count("\n", 0, _CHARS)+1, f"превышено {_CHARS} знаков")
    lines = text.splitlines()
    if len(lines) > _LINES:
        _fail(_LINES+1, f"превышено {_LINES} строк")
    output, definitions = [], {}
    name = None
    for line, raw in enumerate(lines, 1):
        fields = raw.split()
        if not fields:
            continue
        op = fields[0]
        if op == "DEF":
            if name is not None:
                _fail(line, "перед новым DEF нужен END")
            if len(fields) != 2 or not scene_plan.TAG.fullmatch(fields[1]):
                _fail(line, "DEF требует одного имени [a-z][a-z0-9_]{0,27}")
            if fields[1] in definitions:
                _fail(line, "имя DEF уже занято")
            if len(definitions) >= _DEFS:
                _fail(line, f"допустимо до {_DEFS} определений")
            name, parts, opening = fields[1], [], line
        elif op == "END":
            if len(fields) != 1 or name is None:
                _fail(line, "END допустим только после DEF и без аргументов")
            if not parts:
                _fail(line, "пустое определение")
            definitions[name] = parts
            name = None
        else:
            if name is None and op != "USE":
                if op != ident or len(fields) not in (10, 14) or fields[1] == "USE":
                    _fail(line, "нужна строка id kind material x y z w d h yaw или USE без id")
                fields = fields[1:]
            _append(output if name is None else parts, fields, definitions, line)
    if name is not None:
        _fail(opening, "для DEF отсутствует END")
    if not output:
        _fail(len(lines) or 1, "нет размещённых деталей, добавь USE или строку с id")
    return output
