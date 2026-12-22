"""Фоновая сборка и независимое чтение сцены Роя в Blender 5.x."""

import json
import math
import re
import sys
from array import array
from collections import defaultdict
from pathlib import Path


COLORS = {
    "steel": (.33, .39, .46), "blue": (.05, .155, .355), "red": (.42, .075, .047),
    "light": (.61, .65, .69), "dark": (.059, .078, .097), "concrete": (.36, .37, .38),
    "glass": (.036, .112, .155), "ochre": (.70, .31, .038), "green": (.085, .23, .102),
    "teal": (.048, .255, .268),
}
EXCLUDED = ("far", "city", "context", "perimeter_rail", "roads", "site_base",
            "light_poles", "pad_detail")
VIEWS = {"overview": (1.1, -1.65, 1.24), "top": (0, 0, 1)}
ITEM = "roy_item"
GEOMETRY = 2


class Batch:
    """Одна сетка на материал внутри части. Номер элемента хранится на каждой грани."""

    def __init__(self):
        self.vertices = []
        self.faces = []
        self.items = []

    def add(self, item, index, vertices, faces):
        start = len(self.vertices)
        angle = math.radians(item["yaw"])
        c, s = math.cos(angle), math.sin(angle)
        for u, v, t in vertices:
            x, y = u * item["w"], v * item["d"]
            self.vertices.append((item["x"] + c*x - s*y, item["y"] + s*x + c*y,
                                  item["z"] + item["h"]*t))
        for face in faces:
            self.faces.append(tuple(start + i for i in face))
            self.items.append(index)


def _shape(batches, item, index, revision):
    """Локальное основание от -0.5 до 0.5, отметки по высоте от 0 до 1."""
    for key in ("x", "y", "z", "w", "d", "h", "yaw"):
        value = item[key]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"Недопустимое число {key}")
    material = item["material"]
    if material not in COLORS or min(item["w"], item["d"], item["h"]) <= 0:
        raise ValueError("Недопустимый материал или размер")

    kind = item["kind"]
    width, depth, height = item["w"], item["d"], item["h"]
    # У трубы и продолговатого барабана продольная ось идёт по большей
    # стороне основания до поворота yaw. Компактная бочка стоит вертикально.
    horizontal = (kind == "pipe" or
                  (kind == "barrel" and max(width, depth) >= 1.2*min(width, depth)
                   and max(width, depth) >= height))
    if revision == 2:
        if horizontal and depth > width:
            item = dict(item, w=depth, d=width, yaw=item["yaw"]+90)
        if not horizontal and kind in ("barrel", "tank", "column", "tower", "stack", "cooler"):
            item = dict(item, w=min(width, depth), d=min(width, depth))

    def box(x, y, z, w, d, h, color=material, *, shift=0):
        vertices = [(x + a*w/2 + shift*k, y + b*d/2, z + k*h)
                    for k in (0, 1) for a, b in ((-1,-1), (1,-1), (1,1), (-1,1))]
        batches[color].add(item, index, vertices, [
            (3,2,1,0), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)])

    def lathe(profile, color=material, *, x=0, y=0, horizontal=False, count=32, loop=False,
              target=None):
        points, faces = [], []
        for z, radius in profile:
            for j in range(count):
                angle = math.tau*j/count
                u, v = x + radius*math.cos(angle), y + radius*math.sin(angle)
                if horizontal and revision == 2:
                    # Круглый торец в метрах. Избыточная высота остаётся под опоры.
                    diameter = min(item["d"], height)
                    points.append((z-.5, u*diameter/item["d"], 1 + (v-.5)*diameter/height))
                else:
                    points.append((z-.5, u, .5+v) if horizontal else (u, v, z))
        for i in range(0, len(points) if loop else len(points)-count, count):
            for j in range(count):
                a, b = i+j, i+(j+1) % count
                faces.append((a, b, (b+count) % len(points), (a+count) % len(points)))
        if not loop:
            faces.extend((tuple(reversed(range(count))), tuple(range(len(points)-count, len(points)))))
        batches[color].add(item if target is None else target, index, points, faces)

    def ladder(x, y, top):
        steps = min(23, max(7, round(item["h"]/.4)))
        for side in (-1, 1):
            box(x + side*.07, y, 0, .016, .02, top, "steel")
        for j in range(1, steps):
            box(x, y, j*top/steps, .14, .014, .009, "ochre")

    def gallery(z, height):
        lathe([(z,.5), (z+.012,.5), (z+.012,.37), (z,.37)], "steel", loop=True)
        for i in range(12):
            angle = i*math.tau/12
            box(.483*math.cos(angle), .483*math.sin(angle), z+.012, .012, .012, height, "steel")
        for h in (.48, 1):
            level = z+.012+h*height
            lathe([(level-.006,.49), (level,.49), (level,.475), (level-.006,.475)],
                  "ochre", loop=True, count=24)

    def vessel():
        length = item["w"]
        diameter = min(item["d"], height)
        fraction = diameter/height
        ratio = diameter/length
        drum = kind == "barrel"
        # Размеры швов, днищ и опор зависят от диаметра, а не от длины пролёта.
        if drum:
            cap = .24*ratio
            profile = [(0,.075), (.12*cap,.22), (.4*cap,.34), (.75*cap,.412), (cap,.43)]
            lathe(profile + [(1-z,r) for z,r in reversed(profile)], horizontal=True)
            stations = (.22, .78)
            collar = min(.044, .07*ratio)
            for side in (-1, 1):
                box(side*.28, 0, 0, collar*1.6, .96*diameter/item["d"], 1-.39*fraction, "concrete")
            # Горловина и крышка люка, с круглым сечением в локальной плоскости XY.
            neck = dict(item, w=diameter, d=diameter)
            distance = .13*length
            yaw = math.radians(item["yaw"])
            neck.update(x=item["x"]+distance*math.cos(yaw), y=item["y"]+distance*math.sin(yaw))
            lathe([(1-.09*fraction,.073), (1-.025*fraction,.073),
                   (1-.025*fraction,.098), (1,.098)], "steel", count=20, target=neck)
        else:
            lip = .024*ratio
            lathe([(0,.385), (lip,.40), (1-lip,.40), (1,.385)], horizontal=True)
            collar = .06*ratio
            stations = (.08*ratio, 1-.08*ratio)
        for t in stations:
            lathe([(t-collar,.455), (t-.72*collar,.50), (t+.72*collar,.50), (t+collar,.455)],
                  "steel", horizontal=True)
            if drum:
                box(t-.5, 0, 0, collar, .45*diameter/item["d"], 1-.2*fraction, "steel")
        seams = min(9, max(2, math.ceil(length/7)))
        for j in range(1, seams):
            t = j/seams
            seam = min(.005, .026*ratio)
            radius = .445 if drum else .428
            lathe([(t-seam,radius), (t+seam,radius)], "dark", horizontal=True, count=24)
            if not drum:
                box(t-.5, 0, 0, min(.024,.20*ratio), .79*diameter/item["d"],
                    1-.84*fraction, "steel")

    def facade():
        pitched = kind == "shed"
        eave = .79 if pitched else .92
        box(0, 0, 0, .98, .98, .088, "concrete")
        box(0, 0, .085, .966, .966, eave-.085)
        if pitched:
            roof = [(x,y,z) for x in (-.5,.5) for y,z in ((-.5,eave), (.5,eave), (0,.99))]
            batches["steel"].add(item, index, roof,
                                 [(2,1,0), (3,4,5), (0,1,4,3), (1,2,5,4), (2,0,3,5)])
            box(0, 0, .976, 1, .048, .024, "dark")
        else:
            box(0, 0, eave, .994, .994, .04, "steel")
            for side in (-1, 1):
                box(0, side*.487, .96, 1, .026, .04, "light")
                box(side*.487, 0, .96, .026, .948, .04, "light")
            # Низкие кровельные люки.
            for side in (-1, 1):
                box(side*.22, 0, .96, .17, .24, .025, "dark")
                box(side*.22, 0, .985, .15, .22, .012, "steel")
        bays = min(18, max(3, round(width/4)))
        floors = min(3, max(1, int(height/4)))
        for side in (-1, 1):
            box(0, side*.49, eave-.05, 1, .02, .05, "steel")
            for j in range(bays+1):
                box((j/bays-.5)*.965, side*.49, .08, .045/bays, .017, eave-.13, "steel")
            for floor in range(floors):
                sill = .09 + (floor+.43)*(eave-.15)/floors
                box(0, side*.485, sill-.018, .96, .012, .018, "dark")
                for j in range(bays):
                    x = ((j+.5)/bays-.5)*.965
                    box(x, side*.486, sill, .79/bays, .012, .245/floors, "glass")
            # Торцевые ворота с направляющими и секциями.
            box(side*.486, 0, .01, .012, .50, .58, "dark")
            for j in range(7):
                box(side*.493, 0, .028+j*.076, .009, .44, .065, "steel")
            for j in (-1, 1):
                box(side*.491, j*.27, .02, .018, .028, .58, "light")
                for k in range(3):
                    box(side*.49, j*.38, .36+k*.075, .016, .12, .029, "dark")

    if revision == 2 and horizontal:
        vessel()
    elif revision == 2 and (kind == "shed" or (kind == "box" and min(width, depth, height) >= 2)):
        facade()
    elif kind == "box":
        box(0, 0, 0, 1, 1, 1)
    elif kind == "shed":
        box(0, 0, 0, .97, .97, .81)
        roof = [(x, y, z) for x in (-.5, .5) for y, z in ((-.5, .8), (.5, .8), (0, 1))]
        batches["steel"].add(item, index, roof,
                             [(2,1,0), (3,4,5), (0,1,4,3), (1,2,5,4), (2,0,3,5)])
        for side in (-1, 1):
            for j in range(5):
                box((j-2)*.19, side*.487, .46, .14, .02, .19, "glass")
            box(side*.487, 0, 0, .02, .42, .62, "dark")
    elif kind in ("column", "tower", "stack", "tank", "barrel", "cooler"):
        if kind == "cooler":
            profile = [(0,.5), (.14,.43), (.32,.36), (.52,.31), (.7,.29),
                       (.84,.30), (.98,.34)]
            lathe(profile)
            lathe([(.976,.35), (1,.35), (1,.315), (.976,.315)], "steel", loop=True)
            lathe([(.979,.315), (.981,.315)], "dark")
        elif kind == "stack":
            lathe([(0,.5), (.08,.5), (.09,.42), (.76,.30), (1,.27)])
            for z in (.76, .9):
                lathe([(z,.31), (z+.065,.30)], "light")
        elif kind in ("tank", "barrel"):
            lathe([(0,.42), (.02,.45), (.04,.46), (.85,.46), (.88,.45),
                   (.90,.43), (.967,.12), (.969,.08)])
            for z in (.07, .82):
                lathe([(z,.46), (z+.008,.50), (z+.023,.50), (z+.030,.46)], "steel")
            for z in (.27, .47, .67):
                lathe([(z,.46), (z+.005,.466), (z+.010,.46)], "dark")
            lathe([(.96,.11), (.99,.11), (1,.09)], "steel")
            if revision == 2:
                # Второй крышевой люк и короткий мостик к нему.
                lathe([(.925,.058), (.964,.058), (.967,.075), (.976,.075)],
                      "steel", x=.256, count=20)
                box(.21, -.12, .94, .055, .24, .012, "dark")
            if kind == "tank":
                ladder(0, -.49, .92)
                gallery(.85, .115)
        else:
            lathe([(0,.5), (.036,.5), (.045,.47), (.045,.395), (.055,.38),
                   (.938,.38), (.946,.395), (.946,.45), (.96,.46), (.982,.45),
                   (.991 if revision == 2 else 1,.37)])
            for z in (.16, .40, .64, .88):
                lathe([(z,.38), (z+.004,.388), (z+.008,.38)], "steel", count=24)
            if revision == 2:
                lathe([(.989,.13), (1,.125)], "dark", x=.11, count=20)
                for side in (-1, 1):
                    box(side*.20, -.35, .065, .05, .075, .07, "steel")
                if kind == "column":
                    gallery(.75, .125)
                    ladder(0, -.45, .89)
            if kind == "tower":
                for z in (.28, .56, .84):
                    gallery(z, .064)
                ladder(0, -.45, .95)
                for side in (-1, 1):
                    lathe([(.04,.023), (.94,.023)], "steel", x=side*.42, count=12)
    elif kind == "sphere":
        lathe([((1-math.cos(math.pi*i/14))/2, max(.004, math.sin(math.pi*i/14)/2))
               for i in range(15)])
    elif kind == "pipe":
        lathe([(0,.38), (.01,.40), (.99,.40), (1,.38)], horizontal=True)
        for z in (.035, .925):
            lathe([(z,.46), (z+.006,.50), (z+.034,.50), (z+.04,.46)], "steel", horizontal=True)
        bays = min(10, max(2, math.ceil(item["w"]/7)))
        for i in range(1, bays):
            t = i/bays
            lathe([(t-.005,.428), (t+.005,.428)], "dark", horizontal=True, count=24)
            box(t-.5, 0, 0, .024, .79, .12, "steel")
    elif kind == "trees":
        for x, y, height in ((-.29,-.29,.89), (.29,-.29,.78), (-.29,.29,.82), (.29,.29,1)):
            lathe([(0,.035), (.44,.03)], "ochre", x=x, y=y, count=8)
            lathe([(.25,.07), (.44,.21), (height,.014)], x=x, y=y, count=12)
    elif kind == "road":
        box(0, 0, 0, 1, 1, .95)
        for side in (-1, 1):
            box(0, side*.43, .95, 1, .028, .05, "light")
        marks = min(30, max(4, round(item["w"]/5)))
        for j in range(marks):
            x = (j+.5)/marks-.5
            box(x, 0, .95, .55/marks, .03, .05, "light")
            for side in (-1, 1):
                box(x, side*.485, .95, .25/marks, .03, .05, "ochre")
    elif kind in ("rack", "frame", "gantry", "platform"):
        bays = min(12, max(1, math.ceil(item["w"]/8)))
        post = min(.065, .4/item["w"])
        for j in range(bays+1):
            x = (j/bays-.5)*(1-post)
            for y in (-.46, .46):
                box(x, y, 0, post, .08, .90)
            box(x, 0, .84, post, .86, .06, "steel")
        if kind == "frame":
            for side in (-1, 1):
                box(0, side*.46, .90, 1, .08, .10)
                box(side*.46, 0, .90, .08, .84, .10)
                for j in range(bays):
                    start = (j + j%2)/bays-.5
                    box(start*(1-post), side*.46, 0, post*.55, .045, .90,
                        shift=(1-post)*(1-2*(j%2))/bays)
        else:
            box(0, 0, .86, 1, 1, .045)
            for side in (-1, 1):
                for j in range(bays*2+1):
                    box((j/(bays*2)-.5)*.98, side*.48, .905, post*.23, .017, .095, "steel")
                for h in (.945, .988):
                    box(0, side*.48, h, 1, .017, .012, "ochre")
                    box(side*.49, 0, h, .017, .96, .012, "ochre")
            if kind == "rack":
                for z in (.2, .44, .68):
                    box(0, 0, z, 1, 1, .045, "steel")
            elif kind == "platform":
                ladder(0, -.49, .86)
            elif kind == "gantry":
                box(0, 0, .78, .23, .38, .08, "ochre")
                box(0, 0, .39, .03, .03, .39, "dark")
                box(0, 0, .33, .13, .11, .06, "ochre")
    else:
        raise ValueError("Неизвестный вид геометрии")


def _batches(items, revision=GEOMETRY):
    if type(revision) is not int or revision not in (1, GEOMETRY):
        raise ValueError("Неподдерживаемая версия геометрии")
    batches = defaultdict(Batch)
    for index, item in enumerate(items, start=1):
        _shape(batches, item, index, revision)
    return batches


def _parts(directory, *, assembly=False):
    parts = json.loads((directory / "scene.json").read_text(encoding="utf-8"))["parts"]
    ids = set()
    if not isinstance(parts, list) or not 1 <= len(parts) <= (160 if assembly else 36):
        raise ValueError("Некорректное число частей")
    for part in parts:
        key, items = part["id"], part["items"]
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", key) or key in ids:
            raise ValueError("Некорректный или повторный идентификатор")
        if not isinstance(items, list) or not items or not isinstance(part["label"], str):
            raise ValueError("Часть без элементов или названия")
        ids.add(key)
    if sum(len(part["items"]) for part in parts) > (6000 if assembly else 1200):
        raise ValueError("Превышено число элементов")
    return parts


def _collection(bpy, scene, name):
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    return collection


def _link(bpy, collection, data):
    obj = bpy.data.objects.new(data.name, data)
    collection.objects.link(obj)
    return obj


def _import_base(bpy, scene):
    """Снимок видимой геометрии без камер, окружения, драйверов и модификаторов."""
    collection = _collection(bpy, scene, "Base")
    collection["roy_base"] = True
    depsgraph = bpy.context.evaluated_depsgraph_get()

    def included(group):
        if group.hide_render or group.name.lower().startswith(EXCLUDED):
            return
        yield from group.objects
        for child in group.children:
            yield from included(child)

    for obj in dict.fromkeys(included(bpy.context.scene.collection)):
        if obj.hide_render or obj.type not in ("MESH", "CURVE", "SURFACE", "FONT", "META"):
            continue
        current = obj
        while current and not current.name.lower().startswith(EXCLUDED):
            current = current.parent
        if current:
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = bpy.data.meshes.new_from_object(evaluated, depsgraph=depsgraph)
        if not mesh.polygons:
            continue
        new = _link(bpy, collection, mesh)
        new.name = obj.name
        new.matrix_world = evaluated.matrix_world.copy()
    if not collection.objects:
        raise ValueError("В исходной сцене нет подходящей геометрии")


def _material(bpy, color):
    mat = bpy.data.materials.new("Roy " + color)
    rgb = (.045, .052, .063) if color == "graphite" else COLORS[color]
    metallic = {"steel": .78, "dark": .32, "blue": .24, "teal": .22}.get(color, .04)
    rough = {"steel": .29, "glass": .13, "graphite": .80, "concrete": .76}.get(color, .43)
    mat.diffuse_color = (*rgb, 1)
    mat.metallic = metallic
    mat.roughness = rough
    # В Blender 5 Cycles использует входы шейдера, независимо от цвета вьюпорта.
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = rough
    return mat


def _assemble(bpy, scene, parts):
    materials = {color: _material(bpy, color) for color in COLORS}
    for part in parts:
        collection = _collection(bpy, scene, part["id"] + " · " + part["label"])
        collection["roy_part"] = part["id"]
        collection["roy_geometry"] = GEOMETRY
        for color, batch in _batches(part["items"]).items():
            mesh = bpy.data.meshes.new(part["id"] + " · " + color)
            mesh.from_pydata(batch.vertices, [], batch.faces)
            mesh.materials.append(materials[color])
            attr = mesh.attributes.new(ITEM, "INT", "FACE")
            attr.data.foreach_set("value", batch.items)
            mesh.update()
            if mesh.validate():
                raise ValueError("Ошибка топологии сетки")
            _link(bpy, collection, mesh)["roy_color"] = color


def _studio(bpy, scene):
    from mathutils import Vector

    bpy.context.view_layer.update()
    bounds = [obj.matrix_world @ Vector(corner) for obj in scene.objects for corner in obj.bound_box]
    if not bounds or not all(math.isfinite(x) for v in bounds for x in v):
        raise ValueError("Нет границ сцены")
    studio = _collection(bpy, scene, "Studio")
    cameras = {}
    for name, direction in VIEWS.items():
        camera = _link(bpy, studio, bpy.data.cameras.new(name))
        camera["roy_view"] = name
        cameras[name] = camera
        rotation = (-Vector(direction)).to_track_quat("-Z", "Y")
        # У строго вертикальной камеры зафиксировать север сверху.
        if name == "top":
            rotation.identity()
        inverse = rotation.inverted()
        axes = list(zip(*(inverse @ v for v in bounds)))
        width, height, depth = (max(a)-min(a) for a in axes)
        center = Vector([(min(a)+max(a))/2 for a in axes])
        scale = max(width, height * 1920/1080, .001) * 1.12
        camera.rotation_euler = rotation.to_euler()
        camera.location = rotation @ (center + Vector((0, 0, depth/2 + scale)))
        camera.data.type = "ORTHO"
        camera.data.ortho_scale = scale
        camera.data.clip_start = max(.00001, scale * .001)
        camera.data.clip_end = max(1, depth + 3*scale)

    # Плоскость для теней не участвует в расчёте границ или подсчёте частей.
    focus = cameras["top"]
    x, y = focus.location.xy
    size = focus.data.ortho_scale + cameras["overview"].data.ortho_scale * 3
    z = min(v.z for v in bounds) - size * .00001
    plane = bpy.data.meshes.new("Backdrop")
    plane.from_pydata([(x+a*size, y+b*size, z) for a, b in ((-1,-1), (1,-1), (1,1), (-1,1))],
                      [], [(0,1,2,3)])
    plane.materials.append(_material(bpy, "graphite"))
    _link(bpy, studio, plane).hide_select = True
    scene.world = bpy.data.worlds.new("Daylight")
    bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (.78, .87, 1.0, 1)
    bg.inputs["Strength"].default_value = .54
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -.15
    sun = _link(bpy, studio, bpy.data.lights.new("Sun", "SUN"))
    sun.rotation_euler = (.57, -.48, -.35)
    sun.data.color = (1, .93, .84)
    sun.data.energy = 2.65
    sun.data.angle = .18
    # Прямоугольный софтбокс даёт продольные блики на криволинейных поверхностях.
    span = max(focus.data.ortho_scale, cameras["overview"].data.ortho_scale)
    rim = _link(bpy, studio, bpy.data.lights.new("Softbox", "AREA"))
    rim.location = (x + .42*span, y + .54*span, z + .68*span)
    rim.rotation_euler = (Vector((x, y, z))-rim.location).to_track_quat("-Z", "Y").to_euler()
    rim.data.shape = "RECTANGLE"
    rim.data.size = span
    rim.data.size_y = .28*span
    rim.data.color = (.78, .88, 1.0)
    rim.data.energy = 5 * span**2
    scene.camera = cameras["overview"]
    return cameras


def _device(bpy):
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.refresh_devices()
        for backend in ("OPTIX", "CUDA", "METAL", "HIP", "ONEAPI"):
            if any(d.type == backend for d in prefs.devices):
                prefs.compute_device_type = backend
                for d in prefs.devices:
                    d.use = d.type == backend
                return "GPU"
    except (RuntimeError, KeyError, TypeError) as error:
        print("GPU недоступен", error)
    return "CPU"


def _build(bpy, directory, base, parts):
    source = bpy.data.filepath
    if bool(source) != bool(base) or (base and Path(source).resolve() != base.resolve(strict=True)):
        raise ValueError("Открыт другой исходный файл")
    for name in ("result.blend", "overview.png", "top.png", "observed.json"):
        if (directory / name).exists() or (directory / name).is_symlink():
            raise FileExistsError(name)
    scene = bpy.data.scenes.new("Roy")
    if base:
        _import_base(bpy, scene)
    bpy.context.window.scene = scene
    for old in list(bpy.data.scenes):
        if old != scene:
            bpy.data.scenes.remove(old)
    for block in list(bpy.data.texts):
        bpy.data.texts.remove(block)
    bpy.data.orphans_purge(do_recursive=True)
    _assemble(bpy, scene, parts)
    cameras = _studio(bpy, scene)
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.cycles.samples = 12
    scene.cycles.max_bounces = 3
    scene.cycles.sample_clamp_indirect = 3
    scene.cycles.use_denoising = True
    scene.cycles.device = _device(bpy)
    for name, camera in cameras.items():
        scene.camera = camera
        try:
            status = bpy.ops.render.render()
            if status != {"FINISHED"}:
                raise RuntimeError("Рендер прерван")
        except RuntimeError as error:
            if scene.cycles.device != "GPU":
                raise
            print("Повтор на CPU", error)
            scene.cycles.device = "CPU"
            status = bpy.ops.render.render()
        if status != {"FINISHED"}:
            raise RuntimeError("Рендер прерван")
        # Прямое сохранение не подставляет переменные Blender в пути каталога.
        bpy.data.images["Render Result"].save_render(str(directory / (name + ".png")), scene=scene)
    scene.camera = cameras["overview"]
    scene.render.filepath = "//overview.png"
    if bpy.ops.wm.save_as_mainfile(filepath=str(directory / "result.blend"), check_existing=True,
                                  relative_remap=True) != {"FINISHED"}:
        raise RuntimeError("Не удалось сохранить результат")


def _read_mesh(obj, expected):
    """Проверка по фактическим координатам и граням, включая потерю слоя материала."""
    if obj.type != "MESH" or obj.hide_render or not obj.data.polygons:
        raise ValueError("Пустая или скрытая сетка")
    mesh = obj.data
    color = obj.get("roy_color")
    spec = expected.pop(color, None)
    if not spec or len(mesh.materials) != 1 or not mesh.materials[0]:
        raise ValueError("Неизвестный материал сетки")
    attr = mesh.attributes.get(ITEM)
    if not attr or attr.domain != "FACE" or attr.data_type != "INT":
        raise ValueError("Неверная разметка сетки")
    if len(mesh.vertices) != len(spec.vertices) or len(mesh.polygons) != len(spec.faces):
        raise ValueError("Изменилось число граней или вершин")
    # Blender хранит координаты вершин в одинарной точности.
    points = array("f", [0.]) * (3 * len(mesh.vertices))
    mesh.vertices.foreach_get("co", points)
    if (not obj.matrix_world.is_identity
            or points != array("f", (v for vertex in spec.vertices for v in vertex))):
        raise ValueError("Изменилось положение геометрии")
    indices = [row.value for row in attr.data]
    if indices != spec.items:
        raise ValueError("Грани не соответствуют элементам")
    return indices


def _inspect(bpy, directory, parts):
    if Path(bpy.data.filepath).resolve() != (directory / "result.blend").resolve(strict=True):
        raise ValueError("Открыт другой результат")
    scene = bpy.context.scene
    observed = {"parts": [], "cameras": [], "blender": bpy.app.version_string,
                "base": {"meshes": 0, "faces": 0}, "device": scene.cycles.device}
    groups = {}
    for group in scene.collection.children:
        if "roy_part" in group:
            key = group["roy_part"]
            if key in groups or not group.objects or group.hide_render:
                raise ValueError("Повторная, скрытая или пустая группа")
            groups[key] = group
        if group.get("roy_base"):
            observed["base"]["meshes"] += len(group.objects)
            observed["base"]["faces"] += sum(len(obj.data.polygons) for obj in group.objects)
    if set(groups) != {part["id"] for part in parts}:
        raise ValueError("Состав частей не совпадает с заданием")
    for part in parts:
        group = groups[part["id"]]
        expected = _batches(part["items"], group.get("roy_geometry", 1))
        indices = set()
        faces = 0
        for obj in group.objects:
            indices.update(_read_mesh(obj, expected))
            faces += len(obj.data.polygons)
        if expected or indices != set(range(1, len(part["items"])+1)):
            raise ValueError("Часть элементов отсутствует")
        observed["parts"].append(dict(id=part["id"], items=len(indices),
                                      meshes=len(group.objects), faces=faces))
    for name in VIEWS:
        cameras = [o for o in scene.objects if o.type == "CAMERA" and o.get("roy_view") == name]
        if len(cameras) != 1 or cameras[0].data.type != "ORTHO":
            raise ValueError("Отсутствует камера " + name)
        observed["cameras"].append(cameras[0].name)
    with (directory / "observed.json").open("x", encoding="utf-8") as file:
        json.dump(observed, file, ensure_ascii=False)


def main():
    import bpy

    if not bpy.app.background or "--disable-autoexec" not in sys.argv[:sys.argv.index("--")]:
        raise RuntimeError("Нужен фоновый Blender с отключёнными сценариями")
    mode, path, *extra = sys.argv[sys.argv.index("--")+1:]
    directory = Path(path).resolve(strict=True)
    parts = _parts(directory, assembly=mode in ("assemble", "readback"))
    if mode in ("build","assemble") and len(extra) <= 1:
        _build(bpy, directory, Path(extra[0]) if extra else None, parts)
    elif mode in ("inspect","readback") and not extra:
        _inspect(bpy, directory, parts)
    else:
        raise ValueError("Неизвестный режим или лишние аргументы")


if __name__ == "__main__":
    main()
