"""Reduce a small layout language to calls on the trusted A–D Blender libraries.

No project files, imports from generated text, Python execution or Blender dependency.
Only explicitly bound values reach the output. The original source is never copied.
"""
import ast
from hashlib import sha256
from io import StringIO
import json
import math
import operator
import re
import tokenize


MATERIALS = (
    "silver steel bright blue dark ochre red white concrete asphalt black teal "
    "steel_blue steel_dark grate rail_yellow pipe_silver pipe_blue pipe_red "
    "insul vessel flange glass light"
).split()
_KINDS = ("vacuum", "atmos", "reform", "stripper", "reactor")

# Public functions of A_geometry, B_towers, C_frames and D_modules. Neither
# scene setup nor flushing buffers belongs to a generated layout.
_SIGNATURES = {
    "group": ("name", ()),
    "box": ("center size mat", ()),
    "cyl": ("start end radius mat n", (16,)),
    "ball": ("center scale mat n", (16,)),
    "beam": ("start end width depth mat", ()),
    "pipe": ("points radius mat bend n", (0.5, 12)),
    "ring": ("center R r mat n", (48,)),
    "tower": ("name x y H D kind", ()),
    "rack": ("name x y L W levels axis", ("X",)),
    "frame": ("name x y L W levels", ()),
    "aircool": ("name x y z L count", ()),
    "heater": ("name x y", ()),
    "pumps": ("name x y count", ()),
    "vessels": ("name x y count", ()),
}
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")
_NUMERIC = (int, float)
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
_MAX_CHARS = 48_000
_MAX_CALLS = 512
_MAX_VERTICES = 300_000


def _signature(name, spec):
    fields, defaults = spec
    names = fields.split()
    for i, value in enumerate(defaults, len(names)-len(defaults)):
        names[i] += "=" + repr(value)
    return name + "(" + ",".join(names) + ")"


API_GUIDE = (
    "Только одна def layout(): без параметров. В теле присваивания простым именам, "
    "числа, + - * / // %, кортежи и списки, for i in range(...) от 1 до 64 шагов. "
    "Без импортов, атрибутов, индексации, других функций, форматирования строк и return. "
    "До 512 вызовов после раскрытия. Группы name — строки из латинских букв, цифр и _, "
    "начинать с буквы, до 40 знаков. Метры. Габариты X ±160, Y ±120, Z 0..140. "
    "Точки, size и scale — тройки чисел. У box center — центр, size — полные размеры, "
    "у ball scale — радиусы. Разные концы осей. points от 2 до 32 точек. "
    "n целое 6..64. R>r>0. "
    + ", ".join(_signature(k,v) for k,v in _SIGNATURES.items())
    + ". kind — строка из " + " ".join(_KINDS)
    + ". H 23..135, D 1..16. Ось 'X' или 'Y', levels 1..8, count 1..16. "
    "rack L 2..180 W 1..18, frame L 7..90 W 5..60, aircool z 3..40 L от 4*count до 120. "
    "mat — строка из " + " ".join(MATERIALS) + "."
)


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _number(value, low=-100_000, high=100_000, *, integer=False):
    _require(type(value) in _NUMERIC and (not integer or type(value) is int)
             and low <= value <= high, f"нужно {'целое ' if integer else ''}число {low}..{high}")
    return value


def _xyz(value, low=-320, high=320):
    _require(type(value) is tuple and len(value) == 3, "нужна тройка чисел")
    return tuple(_number(v,low,high) for v in value)


class EnvelopeError(ValueError):
    """Stable replay reason plus the numerical violation for the author."""
    def __init__(self, detail):
        super().__init__("проверь границы X ±160, Y ±120, Z 0..140 с учётом размеров")
        self.detail = detail


def _fit(point, rx=0, ry=0, rz=0):
    for axis,center,radius,lo,hi in zip("XYZ",_xyz(point),(rx,ry,rz),(-160,-120,0),(160,120,140)):
        if center < lo+radius or center > hi-radius:
            raise EnvelopeError(f"{axis} от {center-radius:.6g} до {center+radius:.6g}, допустимо от {lo} до {hi}")


def _axis(a,b,r):
    delta = tuple(v-u for u,v in zip(_xyz(a),_xyz(b)))
    length = math.hypot(*delta)
    _require(length >= .001, "нулевая или слишком короткая ось")
    direction = tuple(v/length for v in delta)
    # A vertical cylinder may start on the ground. Only its transverse
    # dimensions contribute to the envelope at either end.
    extents = tuple(r * math.sqrt(max(0,1-v*v)) for v in direction)
    _fit(a,*extents)
    _fit(b,*extents)
    return direction


def _primitive(name, p):
    """Validate A calls and bound the vertices including duplicated end caps."""
    _require(p["mat"] in MATERIALS, "неизвестный материал")
    n = _number(p.get("n",16),6,64,integer=True)
    if name == "box":
        _fit(p["center"],*(v/2 for v in _xyz(p["size"],.001,320)))
        return 8
    if name == "ball":
        _fit(p["center"],*_xyz(p["scale"],.001,70))
        return 2 + n*(n//2-1)
    if name == "ring":
        major = _number(p["R"],.002,80)
        minor = _number(p["r"],.001,40)
        _require(major-minor >= .001, "нужно R > r")
        _fit(p["center"],major+minor,major+minor,minor)
        return n*12
    if name == "beam":
        r = math.hypot(_number(p["width"],.001,40),_number(p["depth"],.001,40))/2
        _axis(p["start"],p["end"],r)
        return 8
    r = _number(p["radius"],.001,40)
    if name == "cyl":
        _axis(p["start"],p["end"],r)
        return 4*n
    _require(name == "pipe", "неизвестная деталь")
    points = p["points"]
    _require(type(points) is tuple and 2 <= len(points) <= 32, "нужно 2..32 точки")
    _number(p["bend"],.001,40)
    previous = None
    for a,b in zip(points,points[1:]):
        direction = _axis(a,b,r)
        if previous:
            _require(sum(u*v for u,v in zip(previous,direction)) > -.9995, "обратный ход трубы")
            _fit(a,r,r,r)
        previous = direction
    return n*(4+7*(len(points)-2))


def _assembly(name,p):
    """Envelopes and conservative mesh budgets for the fixed B/C/D generators.

    These expand internally. Count their levels, bays, lanes and repeating
    features even if the source contains just one call.
    """
    x,y = _number(p["x"],-160,160), _number(p["y"],-120,120)
    if name == "tower":
        _require(p["kind"] in _KINDS, "неизвестный kind")
        h = _number(p["H"],23,135)
        radius = _number(p["D"],1,16)/2 + 3
        _fit((x,y,0),radius,radius)
        return 40_000+math.ceil(h)*550
    if name in ("rack","frame"):
        levels = _number(p["levels"],1,8,integer=True)
        if name == "frame":
            length = _number(p["L"],7,90)
            width = _number(p["W"],5,60)
            _fit((x+1.3,y,0), length/2+1.9, width/2+.6)
            return 5000+levels*(12500+150*math.ceil(length+width))
        length = _number(p["L"],2,180)
        width = _number(p["W"],1,18)
        _require(p["axis"] in ("X","Y"), "ось X или Y")
        span = length/2+.6, width/2+1.2
        _fit((x,y,0),*(span if p["axis"]=="X" else span[::-1]))
        return 5000+120*math.ceil(length)+levels*(1000+650*math.ceil(width/.36))
    if name == "heater":
        _fit((x,y,0),8,6)
        return 15_000
    count = _number(p["count"],1,16,integer=True)
    if name == "aircool":
        _number(p["z"],3,40)
        length = _number(p["L"],4*count,120)
        _fit((x,y,0),length/2+1,4)
        return 3000 + 100*math.ceil(length) + 1500*count
    if name == "pumps":
        _fit((x,y,0),count*1.6+2,2)
        return 1000+1300*count
    _require(name == "vessels", "неизвестный узел")
    _fit((x,y,0),count*2.1,5)
    return 1000+2400*count


def _parse(source):
    _require(type(source) is str and 0 < len(source) <= _MAX_CHARS, "размер программы")
    # Bound chains of operators and parser nesting before building the AST.
    line_tokens = depth = 0
    for token in tokenize.generate_tokens(StringIO(source).readline):
        if token.type == tokenize.NEWLINE:
            line_tokens = 0
        if token.type == tokenize.OP:
            depth += int(token.string in "([{") - int(token.string in ")]}")
        line_tokens += 1
        _require(line_tokens <= 768 and depth <= 32 and len(token.string) <= 512,
                 "слишком сложная строка")
    tree = ast.parse(source)
    _require(len(tree.body)==1 and isinstance(tree.body[0],ast.FunctionDef), "нужна одна def layout():")
    layout = tree.body[0]
    _require(layout.name == "layout" and not layout.decorator_list and not layout.returns
             and not getattr(layout,"type_params",()) and not any(ast.iter_child_nodes(layout.args)),
             "нужна def layout(): без параметров и декораторов")
    return layout.body


class _Layout:
    def __init__(self):
        self.locals = {}
        self.lines = ["def layout():"]
        self.size = len(self.lines[0])+1
        self.groups = set()
        self.geometry = []
        self.remaining = 35_000
        self.vertices = 0

    def spend(self):
        self.remaining -= 1
        _require(self.remaining >= 0, "превышен лимит вычислений")

    def value(self,node,depth=0):
        self.spend()
        _require(depth <= 24,"слишком глубокое выражение")
        if isinstance(node,ast.Constant):
            if type(node.value) is str:
                _require(_NAME.fullmatch(node.value), "допустимы только короткие имена")
                return node.value
            return _number(node.value)
        if isinstance(node,ast.Name):
            _require(node.id in self.locals,"неизвестная локальная переменная")
            return self.locals[node.id]
        if isinstance(node,(ast.Tuple,ast.List)):
            _require(1 <= len(node.elts) <= 32, "слишком длинная или пустая последовательность")
            items = tuple(self.value(e,depth+1) for e in node.elts)
            # Prevent exponentially nested references, including through locals.
            if not all(type(v) in _NUMERIC for v in items):
                for v in items:
                    _xyz(v)
            return items
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
            value = _number(self.value(node.operand,depth+1))
            return -value if isinstance(node.op,ast.USub) else value
        if isinstance(node,ast.BinOp) and type(node.op) in _OPS:
            a = _number(self.value(node.left,depth+1))
            b = _number(self.value(node.right,depth+1))
            return _number(_OPS[type(node.op)](a,b))
        raise ValueError("разрешены только числа, имена, точки и простая арифметика")

    def emit(self,call):
        _require(isinstance(call.func,ast.Name) and call.func.id in _SIGNATURES,
                 "вызов вне списка примитивов")
        name = call.func.id
        fields, defaults = _SIGNATURES[name]
        fields = fields.split()
        _require(len(call.args)+len(call.keywords) <= len(fields), "лишние аргументы")
        values = {k:self.value(v) for k,v in zip(fields,call.args)}
        for keyword in call.keywords:
            _require(keyword.arg in fields and keyword.arg not in values, "неизвестный или повторный аргумент")
            values[keyword.arg] = self.value(keyword.value)
        for k,v in zip(reversed(fields),reversed(defaults)):
            values.setdefault(k,v)
        _require(len(values)==len(fields),"не хватает аргументов " + name)
        if "name" in values:
            group = values["name"]
            _require(type(group) is str and _NAME.fullmatch(group),"некорректное имя группы")
            self.groups.add(group)
            _require(len(self.groups) <= 64,"слишком много групп")
            if name != "group":
                self.vertices += _assembly(name,values)
        else:
            self.vertices += _primitive(name,values)
        _require(self.vertices <= _MAX_VERTICES, "превышен бюджет геометрии")
        if name != "group":
            self.geometry.append((name,values))
        line = "    " + name + "(" + ", ".join(repr(values[k]) for k in fields) + ")"
        self.size += len(line)+1
        _require(len(self.lines) <= _MAX_CALLS and self.size <= _MAX_CHARS,"слишком много вызовов")
        self.lines.append(line)

    def bind(self,target,value):
        _require(isinstance(target,ast.Name) and _NAME.fullmatch(target.id)
                 and target.id not in _SIGNATURES and target.id not in ("range","layout"),
                 "нужно простое имя локальной переменной")
        self.locals[target.id] = value
        _require(len(self.locals) <= 96,"слишком много переменных")

    def block(self,body,depth=0):
        for stmt in body:
            self.spend()
            if isinstance(stmt,ast.Assign) and len(stmt.targets)==1:
                self.bind(stmt.targets[0],self.value(stmt.value))
            elif isinstance(stmt,ast.Expr) and isinstance(stmt.value,ast.Call):
                try:
                    self.emit(stmt.value)
                except ValueError as exc:
                    # Only allowlisted primitive names and numerical locations leave the compiler.
                    fn = stmt.value.func
                    head = fn.id+" " if isinstance(fn,ast.Name) and fn.id in _SIGNATURES else ""
                    detail = getattr(exc,"detail","")
                    exc.detail = f"строка {stmt.lineno}, вызов {len(self.lines)} после раскрытия повторов, {head}{detail}".strip()
                    raise
            elif isinstance(stmt,ast.For):
                it = stmt.iter
                _require(depth < 3 and not stmt.orelse and isinstance(it,ast.Call)
                         and isinstance(it.func,ast.Name) and it.func.id=="range"
                         and 1 <= len(it.args) <= 3 and not it.keywords, "нужен простой for по range")
                sequence = range(*(_number(self.value(v),-4096,4096,integer=True) for v in it.args))
                _require(1 <= len(sequence) <= 64, "range должен содержать 1..64 шага")
                for i in sequence:
                    self.bind(stmt.target,i)
                    self.block(stmt.body,depth+1)
            else:
                raise ValueError("нужны присваивание, for по range или вызов примитива")


def _compile(source):
    layout = _Layout()
    try:
        layout.block(_parse(source))
    except (SyntaxError,tokenize.TokenError,ArithmeticError,RecursionError,UnicodeError) as error:
        raise ValueError("проверь синтаксис layout и арифметику") from error
    _require(layout.vertices > 0,"нет геометрии")
    return layout


def compile_module(source: str) -> str:
    """Return canonical direct literal calls, or raise ValueError without partial output."""
    layout = _compile(source)
    return "\n".join(layout.lines)+"\n"


def _shape(name,p):
    """Separate metric values from categories, segment counts and other discrete choices."""
    if "center" in p:
        points = (p["center"],)
    elif "start" in p:
        points = (p["start"],p["end"])
    elif name == "pipe":
        points = p["points"]
    else:
        points = ((p["x"],p["y"],p.get("z",0)),)
    # The same straight member can be specified from either end.
    if len(points)>1:
        points = min(points,points[::-1])
    sizes = p.get("size",p.get("scale",()))
    sizes += tuple(p[k] for k in ("radius","width","depth","R","r","H","D","L","W") if k in p)
    if name == "pipe" and len(points)>2:
        # A bend is a length in the library. It has no effect on a straight two-point pipe.
        sizes += (p["bend"],)
    discrete = tuple(p[k] for k in ("kind","axis","levels","count","n") if k in p)
    return name,discrete,points,sizes


def structure(normalized: str) -> str:
    """Fingerprint one validated layout, including multiplicity but ignoring command order."""
    return model_structure({"layout":normalized})


def model_structure(sources: dict[str,str]) -> str:
    """Use one origin and scale for the entire design, independent of module boundaries.

    Compare parameterized geometry, not rendered pixels. Z remains relative to ground.
    Discretization removes floating-point noise from moving or scaling the layout.
    """
    _require(type(sources) is dict and 1 <= len(sources) <= 32, "нужно 1..32 модуля")
    shapes = [_shape(k,p) for source in sources.values() for k,p in _compile(source).geometry]
    points = [pt for _,_,pts,_ in shapes for pt in pts]
    ox = min(pt[0] for pt in points)
    oy = min(pt[1] for pt in points)
    span = max(max(x-ox,y-oy,z) for x,y,z in points)
    dimension = max((v for _,_,_,sizes in shapes for v in sizes),default=0)
    scale = max(span,dimension) or 1

    def quantize(value):
        return round(value/scale * 1_000_000_000)

    rows = []
    for kind,flags,pts,sizes in shapes:
        coords = tuple((quantize(x-ox),quantize(y-oy),quantize(z)) for x,y,z in pts)
        rows.append((kind,flags,coords,tuple(map(quantize,sizes))))
    encoded = json.dumps(sorted(rows),separators=(",",":")).encode("ascii")
    return sha256(encoded).hexdigest()
