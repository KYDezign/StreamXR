"""Visible Office drawings and simple full-page scans in Roy's isolated document reader.

No Office, browser, macros, rendering engine, external resources or formula evaluation.
Images are optional evidence. Unsupported objects never authorize a network fetch.
"""
import base64
import math
import posixpath
import re
import struct
import zlib

from . import documents as doc

LIMIT = 3
MAX_BYTES = 4 * 1024 * 1024
LABEL = re.compile(r"(?:Страница|Слайд|Лист) [1-9]\d{0,3}")


def _png(w, h, channels, raw):
    def chunk(tag, b):
        return struct.pack(">I", len(b))+tag+b+struct.pack(">I", zlib.crc32(tag+b))

    stride = w*channels
    pixels = b"".join(b"\0"+raw[i:i+stride] for i in range(0, len(raw), stride))
    header = struct.pack(">IIBBBBB", w, h, 8, 0 if channels == 1 else 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", header)
            +chunk(b"IDAT", zlib.compress(pixels, 2))+chunk(b"IEND", b""))


def _scan(page):
    # Reject overlays, masks, cropped regions and unused XObjects. Extracting a raw
    # image under a redaction, even for local OCR, could reveal concealed content.
    if page.get('/Annots') or page.get('/Rotate', 0) or not page.get('/Contents'):
        return
    ops = page.get_contents().operations
    if [op for _, op in ops] != [b'q', b'cm', b'Do', b'Q']:
        return
    matrix = list(map(float, ops[1][0]))
    box = page.cropbox
    target = [float(box.width), 0, 0, float(box.height), float(box.left), float(box.bottom)]
    if len(matrix)!=6 or not all(math.isclose(x,y,abs_tol=0.01) for x,y in zip(matrix,target)):
        return
    image = page['/Resources']['/XObject'][ops[2][0][0]]
    if (image.get('/Subtype') != '/Image' or image.get('/BitsPerComponent') != 8
            or any(k in image for k in ('/Mask','/SMask','/ImageMask','/Decode','/OC','/F'))):
        return
    w, h = int(image['/Width']), int(image['/Height'])
    channels = {'/DeviceGray':1, '/DeviceRGB':3}.get(image.get('/ColorSpace'))
    if not channels or not 1<=w<=8192 or not 1<=h<=8192 or w*h>12_000_000:
        return
    fmt = image.get('/Filter')
    if isinstance(fmt,list) and len(fmt)==1:
        fmt = fmt[0]
    raw = getattr(image, '_data', None)
    if not isinstance(raw,bytes):
        return
    if fmt == '/DCTDecode':
        return raw
    if fmt == '/FlateDecode' and not image.get('/DecodeParms'):
        expected = w*h*channels
        stream = zlib.decompressobj()
        pixels = stream.decompress(raw, expected+1)
        if len(pixels)==expected and stream.eof and not stream.unused_data:
            return _png(w,h,channels,pixels)


def _relations(archive, names, path):
    folder, file = posixpath.split(path)
    rels = posixpath.join(folder, "_rels", file+".rels")
    if rels not in names:
        return {}
    links = {}
    for rel in doc._nodes(doc._part(archive, rels), {"Relationship"}):
        ident, target = rel.get("Id"), rel.get("Target","")
        if not ident or rel.get("TargetMode","Internal") != "Internal":
            continue
        if not re.fullmatch(r"[a-zA-Z0-9._/-]{1,256}", target):
            continue
        candidate = posixpath.normpath(posixpath.join(folder,target)).removeprefix("/")
        if candidate in names and candidate.split("/")[0] == path.split("/")[0]:
            if ident in links:
                raise ValueError("ambiguous drawing")
            links[ident] = candidate
    return links


def _visible(node):
    tag = doc._tag(node.tag)
    if (tag in {"del","moveFrom","instrText","script","notes","object","oleObj","extLst",
                "Fallback","binary-data","annotation","include","deleted-text"}
            or doc._attr(node,"hidden") in ("1","true")):
        return
    if tag in {"pic","sp","grpSp","graphicFrame","r"}:
        if next(doc._nodes(node, {"vanish","webHidden"}), None) is not None:
            return
        if any(doc._attr(x,"hidden") in ("1","true") for x in doc._nodes(node,{"cNvPr","docPr"})):
            return
    if tag in {"pic","blipFill"} and any(any(v!="0" for v in x.attrib.values())
                                      for x in doc._nodes(node, {"srcRect"})):
        return
    if (tag in {"blip","chart","drawing","lastRenderedPageBreak"}
            or tag=="br" and doc._attr(node,"type")=="page"):
        yield tag, node
    for child in node:
        yield from _visible(child)


def _chart(root):
    # Series data are caches, not a recalculation or a claim that the source workbook is fresh.
    for i, series in enumerate(doc._nodes(root, {"ser"}), 1):
        for part in series:
            kind = doc._tag(part.tag)
            if kind not in {"tx","cat","val","xVal","yVal"}:
                continue
            field = {"tx":"название","cat":"категории","val":"значения","xVal":"X","yVal":"Y"}[kind]
            points = []
            for point in doc._nodes(part, {"pt"}):
                n = point.get("idx","")
                value = next(doc._nodes(point, {"v"}), None)
                if n.isdigit() and value is not None and value.text:
                    points.append(n[:6]+"="+value.text[:160])
                if len(points)>=64:
                    break
            if kind=="tx" and not points:
                points = [(p.text or "")[:160] for p in part if doc._tag(p.tag)=="v"]
            if points:
                yield f"\nДиаграмма · кэш · ряд {i} · {field} · " + " | ".join(points)


class Visuals:
    def __init__(self):
        self.items = []
        self.remaining = MAX_BYTES
        self.skipped = False
        self.reads = 0

    def _add(self, label, raw):
        from .vision import _check_image
        if not raw or len(raw)>self.remaining or len(self.items)>=LIMIT or not LABEL.fullmatch(label):
            self.skipped = True
            return
        try:
            _check_image(raw)
        except ValueError:
            self.skipped = True
            return
        self.items.append([label,base64.b64encode(raw).decode("ascii")])
        self.remaining -= len(raw)

    def scan(self, page, label):
        if len(self.items)>=LIMIT:
            self.skipped = True
            return
        try:
            self._add(label,_scan(page))
        except (KeyError,ValueError,TypeError,AttributeError,IndexError,zlib.error):
            self.skipped = True

    def office(self, archive, names, path, root, kind, i):
        links = _relations(archive,names,path)
        for tag, node in _visible(root):
            if tag in ("lastRenderedPageBreak","br"):
                if kind=="Страница":
                    i += 1
                continue
            rid = doc._attr(node, "embed" if tag=="blip" else "id")
            target = links.get(rid, "")
            if not target:
                continue
            self.reads += 1
            if self.reads > 64:
                self.skipped = True
                return
            if tag=="chart" and re.fullmatch(r"(?:word|xl|ppt)/charts/chart[0-9]+\.xml", target):
                yield from _chart(doc._part(archive, target))
            elif tag=="drawing" and re.fullmatch(r"xl/drawings/drawing[0-9]+\.xml", target) and path.startswith("xl/worksheets/"):
                yield from self.office(archive,names,target,doc._part(archive,target),kind,i)
            elif tag=="blip" and re.fullmatch(r"(?:word|xl|ppt)/media/[\w.-]+\.(?:png|jpe?g|webp)", target,re.I):
                if archive.getinfo(target).file_size > self.remaining or len(self.items)>=LIMIT:
                    self.skipped = True
                    continue
                self._add(f"{kind} {i}", archive.read(target))
