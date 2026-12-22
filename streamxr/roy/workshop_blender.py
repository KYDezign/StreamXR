"""Replay approved workshop builders in Blender and compare a separate readback.

Only the five pinned libraries are executable. Roy's layout crosses the process
boundary as literal arguments for a fixed set of functions.
"""
from array import array
import ast
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import time
from typing import Callable
import zlib


BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
MANIFEST = "401eecb780bd0df2d8c2b04a4664e10f51a67d84c26dd1fff84308eb035e2dba"
# E also defines flush. The original build deliberately loads A after E.
LIBRARIES = ("E_look", "A_geometry", "B_towers", "C_frames", "D_modules")
CALLS = frozenset("group box cyl ball beam pipe ring tower rack frame aircool heater pumps vessels".split())
IDENT = re.compile(r"[A-Za-z0-9_-]{1,64}")
TIMEOUT = 330
VIEWS = {"top": ((0, 0, 1), (1, 0, 0)), "front": ((0, -1, 0), (1, 0, 0)),
         "right": ((1, 0, 0), (0, 1, 0)), "iso": ((1, -1, 1), (1, 1, 0))}
WIDTH, HEIGHT = 1024, 768
BEAUTY_SIZE = (1536, 960)
BEAUTY_TIMEOUT = 105
LENS = 68.


def _plain(path, directory=False):
    if (not path.is_absolute() or path.resolve(strict=True) != path
            or any(":" in p for p in path.parts[1:])):
        raise ValueError("workshop path")
    for node in (path, *path.parents):
        info = node.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("workshop link")
    info = path.stat()
    if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1):
        raise ValueError("workshop file")
    return path


def _hash(path):
    h = sha256()
    with _plain(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read(path, limit, digest=None):
    with _plain(path).open("rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit or (digest and sha256(raw).hexdigest() != digest):
        raise ValueError("workshop input " + path.name)
    return raw.decode("utf8")


def _write(path, value):
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf8")
    with path.open("xb") as f:
        f.write(raw)
    return sha256(raw).hexdigest()


def _calls(source):
    from .workshop_code import compile_module
    tree = ast.parse(compile_module(source))
    func, = tree.body
    if not isinstance(func, ast.FunctionDef) or func.name != "layout":
        raise ValueError("workshop layout")
    rows = []
    for stmt in func.body:
        if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)
                and isinstance(stmt.value.func, ast.Name) and stmt.value.func.id in CALLS
                and not stmt.value.keywords):
            raise ValueError("workshop calls")
        rows.append([stmt.value.func.id, [ast.literal_eval(a) for a in stmt.value.args]])
    if not rows:
        raise ValueError("empty workshop layout")
    return rows


def _check(guard):
    if not guard():
        raise ValueError("workshop cancelled")


def _launch(run, mode, digest, exe_hash, guard, blend_hash=None):
    _check(guard)
    _plain(run, True)
    if _hash(BLENDER) != exe_hash:
        raise ValueError("Blender changed")
    args = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "--offline-mode"]
    if mode == "readback":
        args.append(str(_plain(run / "result.blend")))
    args += ["--python-exit-code", "17", "--python", str(_plain(Path(__file__))),
             "--", mode, str(run), digest, blend_hash or "-"]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("BLENDER_", "PYTHON"))}
    log = run / (mode + ".log")
    with log.open("xb") as out:
        _check(guard)
        p = subprocess.Popen(args, cwd=run, env=env, stdin=subprocess.DEVNULL, stdout=out,
                             stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        deadline = time.monotonic() + TIMEOUT
        optional = False
        try:
            while p.poll() is None:
                _check(guard)
                if mode == "readback" and not optional and (run / "readback.json").is_file():
                    # The complete technical report is persisted before Cycles starts.
                    optional = True
                    deadline = min(deadline, time.monotonic() + BEAUTY_TIMEOUT)
                if time.monotonic() > deadline:
                    if optional:
                        break
                    raise ValueError("workshop timeout " + mode)
                time.sleep(.25)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=10)
    _check(guard)
    if p.returncode and not (mode == "readback" and (run / "readback.json").is_file()):
        with _plain(log).open("rb") as f:
            failed = re.search(rb"WORKSHOP_FAILED ([A-Za-z0-9_-]{1,64})\b", f.read(65536))
        raise ValueError("Blender " + mode + (" " + failed[1].decode() if failed else ""))


def _checked_beauty(run, digest, blend):
    """Optional render. Decode the actual RGB file, bound to this run and scene."""
    try:
        from PIL import Image
        from io import BytesIO
        report = json.loads(_read(run / "beauty.json", 1024))
        with _plain(run / "beauty.png").open("rb") as f:
            data = f.read(8 * 1024 * 1024 + 1)
        key = sha256(data).hexdigest()
        if (len(data) > 8 * 1024 * 1024 or report != dict(inputs=digest, blend=blend, sha256=key)
                or data[16:24] != struct.pack(">II", *BEAUTY_SIZE)):
            return None
        with Image.open(BytesIO(data), formats=["PNG"]) as img:
            if img.mode != "RGB" or img.size != BEAUTY_SIZE or img.is_animated:
                return None
            img.verify()
        with Image.open(BytesIO(data), formats=["PNG"]) as img:
            img.load()
            if max(b-a for a, b in img.getextrema()) < 8:
                return None
        return key
    except (ImportError, OSError, ValueError, SyntaxError, EOFError, struct.error, zlib.error):
        return None


def build(root: Path, pins: dict, run: Path, modules: dict[str, str], guard: Callable[[], bool]) -> dict:
    """Create one new run directory. Never reuse a previous scene, camera or layout."""
    try:
        _check(guard)
        _plain(root, True)
        if (not run.is_relative_to(root) or run == root or ".." in run.parts
                or ":" in run.name or not _plain(run.parent, True).is_relative_to(root)):
            raise ValueError("workshop output")
        if pins["manifest"].lower() != MANIFEST or not re.fullmatch("[a-fA-F0-9]{64}", pins["blender"]):
            raise ValueError("workshop pins")
        exe_hash = pins["blender"].lower()
        if not isinstance(modules, dict) or not 1 <= len(modules) <= 32:
            raise ValueError("workshop module count")
        manifest = _read(root / "Проверка" / "v11-inputs.json", 16384, MANIFEST)
        hashes = json.loads(manifest)
        kernels = {k: _read(root / "Исходники" / "Код" / (k + ".py"), 65536, hashes[k]) for k in LIBRARIES}
        orders = {}
        for key, source in modules.items():
            _check(guard)
            if not IDENT.fullmatch(key) or not isinstance(source, str):
                raise ValueError("workshop module")
            try:
                orders[key] = _calls(source)
            except (ValueError, SyntaxError) as error:
                raise ValueError("workshop module " + key + ": " + str(error)[:160]) from error
        _check(guard)
        run.mkdir()
        _plain(run, True)
        digest = _write(run / "inputs.json", dict(manifest=manifest, kernels=kernels, modules=orders))
        _launch(run, "build", digest, exe_hash, guard)
        blend = run / "result.blend"
        result = _hash(blend)
        if not blend.stat().st_size:
            raise ValueError("empty Blender file")
        first = json.loads(_read(run / "build.json", 1024 * 1024))
        _launch(run, "readback", digest, exe_hash, guard, result)
        verified = json.loads(_read(run / "readback.json", 1024 * 1024))
        hashes = verified.pop("views")
        if (first != verified or _hash(blend) != result or _hash(run / "inputs.json") != digest
                or verified["inputs"] != digest or verified["blend"] != result
                or set(verified["modules"]) != set(orders)):
            raise ValueError("workshop readback mismatch")
        for field in ("meshes", "faces", "vertices"):
            values = [m[field] for m in verified["modules"].values()]
            if any(type(v) is not int or v < 1 for v in values) or sum(values) != verified[field]:
                raise ValueError("workshop readback totals")
        views = {}
        if set(hashes) != set(VIEWS):
            raise ValueError("missing workshop projections")
        for name in VIEWS:
            path = run / (name + ".png")
            if _hash(path) != hashes[name]:
                raise ValueError("changed workshop projection")
            with path.open("rb") as f:
                if f.read(24) != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", WIDTH, HEIGHT):
                    raise ValueError("invalid workshop projection")
            views[name] = dict(path=str(path), sha256=hashes[name])
        output = dict(path=str(blend), sha256=result, geometry=verified, inputs_sha256=digest, views=views)
        from . import workshop_similarity
        output["outline"] = workshop_similarity.descriptor(run,hashes)
        beauty = _checked_beauty(run, digest, result)
        if beauty:
            output["beauty"] = beauty
        _check(guard)
        return output
    except (OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        raise ValueError("workshop " + type(exc).__name__) from exc


def _assemble(bpy, job, digest):
    if sha256(job["manifest"].encode("utf8")).hexdigest() != MANIFEST:
        raise ValueError("unapproved library manifest")
    hashes = json.loads(job["manifest"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene["roy_workshop"] = digest
    env = {"__name__": "roy_project"}
    for name in LIBRARIES:
        source = job["kernels"][name].encode("utf8")
        if sha256(source).hexdigest() != hashes[name]:
            raise ValueError("changed library " + name)
        exec(compile(source, name + ".py", "exec"), env)
    mats = env["look"]()
    ball = env["ball"]
    env["ball"] = lambda center, scale, mat, n=16: ball(
        center, (scale,) * 3 if isinstance(scale, (float, int)) else scale, mat, n)
    base_group = env["group"]
    # C_frames consumes R for rack details. Replaying a corrected module must
    # not shift the random sequence or group names of any other module.
    initial = env["R"].getstate()
    for key, calls in job["modules"].items():
        if not IDENT.fullmatch(key):
            raise ValueError("invalid module")
        try:
            env["R"].setstate(initial)
            prefix = "M" + sha256(key.encode()).hexdigest()[:10] + "_"
            env["group"] = lambda name, tag=prefix: base_group(tag + name)
            env["group"]("default")
            for name, args in calls:
                if name not in CALLS:
                    raise ValueError("invalid instruction")
                env[name](*args)
            if not env["_buffers"] or any(mat not in mats for _, mat in env["_buffers"]):
                raise ValueError("empty module or unknown material")
            env["flush"](mats)
            for ob in scene.objects:
                if ob.type == "MESH" and ob.name.startswith(prefix):
                    ob["roy_module"] = key
        except Exception:
            print("WORKSHOP_FAILED", key, flush=True)
            raise
    bpy.context.view_layer.update()


def _measure(bpy, keys, digest):
    scene = bpy.context.scene
    if (scene.get("roy_workshop") != digest or bpy.data.libraries or bpy.data.cameras
            or any(o.type not in ("MESH", "LIGHT") for o in scene.objects)):
        raise ValueError("unexpected scene content")
    modules = {k: dict(meshes=0, faces=0, vertices=0, bounds=[[math.inf]*3, [-math.inf]*3])
               for k in keys}
    checks = {k: sha256() for k in keys}
    materials = set()
    for ob in sorted(scene.objects, key=lambda o: o.name):
        if ob.type != "MESH":
            continue
        key, mesh = ob.get("roy_module"), ob.data
        if (key not in modules or not mesh.polygons or not mesh.vertices or ob.hide_render
                or not ob.matrix_world.is_identity or len(mesh.materials) != 1 or not mesh.materials[0]):
            raise ValueError("unverified mesh")
        rec = modules[key]
        rec["meshes"] += 1
        rec["faces"] += len(mesh.polygons)
        rec["vertices"] += len(mesh.vertices)
        material = mesh.materials[0].name
        materials.add(material)
        checks[key].update(json.dumps([ob.name, material, len(mesh.vertices), len(mesh.polygons)]).encode())
        coords = array("f", [0.]) * (3 * len(mesh.vertices))
        mesh.vertices.foreach_get("co", coords)
        if not all(map(math.isfinite, coords)):
            raise ValueError("invalid mesh coordinates")
        checks[key].update(coords)
        for collection, prop in ((mesh.loops, "vertex_index"), (mesh.polygons, "loop_start")):
            indices = array("i", [0]) * len(collection)
            collection.foreach_get(prop, indices)
            checks[key].update(indices)
        lo, hi = rec["bounds"]
        for axis in range(3):
            values = coords[axis::3]
            lo[axis], hi[axis] = min(lo[axis], min(values)), max(hi[axis], max(values))
    for key, rec in modules.items():
        if not rec["meshes"]:
            raise ValueError("missing module " + key)
        rec["geometry_sha256"] = checks[key].hexdigest()
    lo, hi = [[op(r["bounds"][i][axis] for r in modules.values()) for axis in range(3)]
              for i, op in enumerate((min, max))]
    projections = {name: dict(direction=direction, bounds=[[v[a], v[b]] for v in (lo, hi)])
                   for name, a, b, direction in (("top", 0, 1, [0, 0, -1]),
                                                 ("front", 0, 2, [0, 1, 0]),
                                                 ("right", 1, 2, [-1, 0, 0]))}
    totals = {k: sum(row[k] for row in modules.values()) for k in ("meshes", "faces", "vertices")}
    return dict(inputs=digest, blender=bpy.app.version_string, modules=modules, materials=sorted(materials),
                bounds=[lo, hi], projections=projections, **totals)


def _raster(np, depth, xyz, triangles):
    """Orthographic Z buffer on the CPU. Expand only bounded batches of candidate pixels."""
    for start in range(0, len(triangles), 16384):
        tri = xyz[triangles[start:start+16384]]
        low = np.ceil(tri[:, :, :2].min(axis=1)).astype(np.int32)
        size = np.floor(tri[:, :, :2].max(axis=1)).astype(np.int32) - low + 1
        a = tri[:, 0]
        b, c = tri[:, 1] - a, tri[:, 2] - a
        det = b[:, 0]*c[:, 1] - b[:, 1]*c[:, 0]
        count = np.where((size > 0).all(axis=1) & (np.abs(det) > 1e-10), size.prod(axis=1), 0)
        offsets = np.concatenate(([0], np.cumsum(count)))
        first = 0
        while first < len(tri):
            end = max(first+1, int(offsets.searchsorted(offsets[first]+200000, side="right"))-1)
            ids = np.repeat(np.arange(first, end), count[first:end])
            index = np.arange(offsets[first], offsets[end]) - offsets[ids]
            first = end
            x = low[ids, 0] + index % size[ids, 0]
            y = low[ids, 1] + index // size[ids, 0]
            dx, dy = x - a[ids, 0], y - a[ids, 1]
            u = (dx*c[ids, 1] - dy*c[ids, 0]) / det[ids]
            v = (dy*b[ids, 0] - dx*b[ids, 1]) / det[ids]
            inside = (u >= -1e-7) & (v >= -1e-7) & (u + v <= 1.0000001)
            z = a[ids, 2] + u*b[ids, 2] + v*c[ids, 2]
            np.maximum.at(depth, (y[inside], x[inside]), z[inside])


def _png(np, depth):
    """Depth relief with visible discontinuities. No scene lights, materials or cameras."""
    mask = np.isfinite(depth)
    if not mask.any():
        raise ValueError("empty projection")
    far, near = depth[mask].min(), depth[mask].max()
    depth[~mask] = far - 10
    dy, dx = np.gradient(depth)
    level = 105 + 68*(depth - far)/max(1., near - far)
    light = np.clip((dx + dy)*18, -42, 42)
    pixels = np.where(mask, np.where(np.hypot(dx, dy) > 2.5, 36, level + light), 249).astype("uint8")
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    data = b"".join(b"\0" + row.tobytes() for row in pixels)
    header = struct.pack(">IIBBBBB", depth.shape[1], depth.shape[0], 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(data)) + chunk(b"IEND", b"")


def _projections(bpy, run, bounds):
    import numpy as np  # bundled with Blender
    lo, hi = np.array(bounds)
    center = (hi + lo)/2
    hashes = {}
    for name, (direction, right) in VIEWS.items():
        z, x = np.array(direction, dtype=float), np.array(right, dtype=float)
        z /= np.linalg.norm(z)
        x /= np.linalg.norm(x)
        axes = np.stack((x, np.cross(x, z), z), axis=1)
        extent = (hi - lo) @ np.abs(axes)
        scale = .94 * min(WIDTH / extent[0], HEIGHT / extent[1])
        depth = np.full((HEIGHT, WIDTH), -np.inf)
        for ob in bpy.context.scene.objects:
            if ob.type != "MESH":
                continue
            mesh = ob.data
            mesh.calc_loop_triangles()
            verts = np.empty(3 * len(mesh.vertices), dtype=np.float32)
            faces = np.empty(3 * len(mesh.loop_triangles), dtype=np.int32)
            mesh.vertices.foreach_get("co", verts)
            mesh.loop_triangles.foreach_get("vertices", faces)
            projected = ((verts.reshape(-1, 3) - center) @ axes) * scale
            projected[:, :2] += ((WIDTH-1)/2, (HEIGHT-1)/2)
            _raster(np, depth, projected, faces.reshape(-1, 3))
        raw = _png(np, depth)
        with (run / (name + ".png")).open("xb") as f:
            f.write(raw)
        hashes[name] = sha256(raw).hexdigest()
    return hashes


def _framing(bounds, boxes):
    """Aim across the long axis, with tall structures toward the back."""
    lo, hi = bounds
    dx, dy, dz = (b-a for a, b in zip(lo, hi))
    center = tuple((a+b)*.5 for a, b in zip(lo, hi))
    elevation = math.radians(27 + min(5., 8*dz/max(dx, dy, 1e-6)))
    c, s = math.cos(elevation), math.sin(elevation)
    azimuth = math.radians(32 if dx >= dy else 58)
    ax, ay = math.sin(azimuth), math.cos(azimuth)
    # World-space boxes are valid here because _measure rejects transformed meshes.
    mx = my = 0.
    for box in boxes:
        weight = (max(v[2] for v in box) - lo[2]) ** 2
        mx += weight * (sum(v[0] for v in box)/len(box) - center[0])
        my += weight * (sum(v[1] for v in box)/len(box) - center[1])
    x, y = (-ax if mx > 0 else ax), (-ay if my >= 0 else ay)
    back, right, up = (x*c, y*c, s), (-y, x, 0.), (-x*s, -y*s, c)
    # Fit the perspective frustum to all eight corners of each mesh, leaving
    # margins on all sides. Nearer objects project larger than distant ones.
    k = .9 * 18 / LENS
    slopes = (k, k*BEAUTY_SIZE[1]/BEAUTY_SIZE[0])
    low, high = [math.inf]*2, [-math.inf]*2
    for box in boxes:
        for point in box:
            p = tuple(a-b for a, b in zip(point, center))
            z = sum(a*b for a, b in zip(p, back))
            for i, axis in enumerate((right, up)):
                v = sum(a*b for a, b in zip(p, axis))
                low[i] = min(low[i], v-slopes[i]*z)
                high[i] = max(high[i], v+slopes[i]*z)
    distance = max((high[i]-low[i])/(2*slopes[i]) for i in range(2))
    u, v = ((a+b)*.5 for a, b in zip(low, high))
    location = tuple(mid+u*r+v*t+distance*b for mid, r, t, b in zip(center, right, up, back))
    return location, back, right


def _beauty(bpy, run, bounds):
    """Camera and lighting exist only in the readback process. Never save the scene."""
    from mathutils import Vector
    scene = bpy.context.scene
    path = run / "beauty.png"
    if os.path.lexists(path):
        raise ValueError("occupied render output")
    boxes = [o.bound_box for o in scene.objects if o.type == "MESH"]
    location, back, right = _framing(bounds, boxes)
    center = Vector(tuple((a+b)*.5 for a, b in zip(*bounds)))
    span = math.dist(*bounds)
    camera = bpy.data.cameras.new("Presentation")
    camera.lens, camera.sensor_width, camera.sensor_fit = LENS, 36., "HORIZONTAL"
    camera.clip_start, camera.clip_end = max(.001, span/1000), 12*span
    camera_obj = bpy.data.objects.new("Presentation", camera)
    scene.collection.objects.link(camera_obj)
    scene.camera = camera_obj
    scene.camera.location = location
    scene.camera.rotation_euler = (-Vector(back)).to_track_quat("-Z", "Y").to_euler()

    for obj in scene.objects:
        if obj.type == "LIGHT":
            obj.hide_render = True
    world = bpy.data.worlds.new("Sky")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    sky = world.node_tree.nodes.get("Background")
    sky.inputs["Color"].default_value = (.58, .72, .9, 1.)
    sky.inputs["Strength"].default_value = .58
    # Broad daylight casts soft contact shadows on the actual project geometry.
    # A large back light adds highlights to metal without replacing any material.
    for kind, direction, energy, color in (
            ("SUN", Vector(back)*.65 - Vector(right) + Vector((0, 0, .85)), 3.2, (1., .89, .74)),
            ("AREA", -Vector(back)*.7 + Vector(right)*.5 + Vector((0, 0, 1.1)),
             12.*span**2, (.8, .91, 1.))):
        light = bpy.data.lights.new(kind, kind)
        light.energy, light.color = energy, color
        if kind == "SUN":
            light.angle = math.radians(4)
        else:
            light.size = .8*span
        obj = bpy.data.objects.new(kind, light)
        scene.collection.objects.link(obj)
        obj.location = center + direction.normalized()*span
        obj.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()

    render = scene.render
    render.engine = "CYCLES"
    render.threads_mode = "FIXED"
    render.threads = max(1, min(6, (os.cpu_count() or 2)//2))
    cycles = scene.cycles
    cycles.device = "CPU"
    cycles.samples, cycles.time_limit = 16, 70.
    cycles.max_bounces, cycles.diffuse_bounces, cycles.glossy_bounces = 4, 2, 2
    cycles.use_denoising = True
    cycles.denoiser = "OPENIMAGEDENOISE"
    if hasattr(cycles, "denoising_use_gpu"):
        cycles.denoising_use_gpu = False
    scene.view_settings.view_transform = "AgX"
    render.resolution_x, render.resolution_y = BEAUTY_SIZE
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1.
    render.film_transparent = render.use_border = render.use_stamp = False
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode, render.image_settings.color_depth = "RGB", "8"
    render.filepath = str(path)
    if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
        raise ValueError("render incomplete")
    return _hash(path)


def _main():
    import bpy
    split = sys.argv.index("--")
    mode, location, digest, expected = sys.argv[split+1:]
    if (mode not in ("build", "readback") or not bpy.app.background or bpy.app.version[:2] != (5, 2)
            or not {"--factory-startup", "--disable-autoexec"} <= set(sys.argv[:split])):
        raise ValueError("workshop environment")
    run = _plain(Path(location), True)
    job = json.loads(_read(run / "inputs.json", 16 * 1024 * 1024, digest))
    blend = run / "result.blend"
    if mode == "build":
        if os.path.lexists(blend):
            raise ValueError("occupied output")
        _assemble(bpy, job, digest)
    elif Path(bpy.data.filepath) != blend or _hash(blend) != expected:
        raise ValueError("wrong scene")
    report = _measure(bpy, job["modules"], digest)
    if mode == "build" and bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True) != {"FINISHED"}:
        raise ValueError("could not save scene")
    report["blend"] = _hash(blend)
    if mode == "readback":
        report["views"] = _projections(bpy, run, report["bounds"])
    _write(run / (mode + ".json"), report)
    if mode == "readback":
        try:
            key = _beauty(bpy, run, report["bounds"])
            _write(run / "beauty.json", dict(inputs=digest, blend=expected, sha256=key))
        except Exception as exc:
            print("WORKSHOP_BEAUTY_SKIPPED", type(exc).__name__, flush=True)


if __name__ == "__main__":
    _main()
