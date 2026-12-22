"""Only re-encoded contact sheets from the owner's public study reach the MCP adapter."""
import base64
from dataclasses import dataclass
import hashlib
from io import BytesIO
from pathlib import Path
import re
import secrets

from . import scene_order as order

MAX_SHEETS = 4
MAX_JPEG = 1250000


@dataclass(frozen=True)
class Sheet:
    jpeg: str
    mark: str
    labels: tuple
    sha256: str

    def receipt(self):
        return dict(labels=list(self.labels), sha256=self.sha256, checked=True)


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.truetype("consolab.ttf", size)
    except OSError:
        return ImageFont.load_default(size=size)


def contact(entries):
    """Fixed labels. Marks are random, never derived from the image name or text prompt."""
    from PIL import Image, ImageDraw, ImageOps
    entries = list(entries)
    if not 1 <= len(entries) <= 8:
        raise ValueError("sheet size")
    cols = 1 if len(entries) <= 2 else 2
    rows = (len(entries) + cols - 1) // cols
    width = 1792
    cell_w = width // cols
    cell_h = min(1050, 1620 // rows)
    sheet = Image.new("RGB", (width, 84 + cell_h * rows), "#101922")
    pen = ImageDraw.Draw(sheet)
    mark = str(10000 + secrets.randbelow(90000))
    pen.text((20, 2), "CODE   " + mark, font=_font(68), fill="white")
    labels = []
    for i, (name, f) in enumerate(entries):
        if not re.fullmatch(r"[a-zA-Z0-9 ._:+-]{1,48}", name) or name in labels:
            raise ValueError("sheet label")
        labels.append(name)
        f = order.safe(Path(f))
        if f.stat().st_nlink != 1 or not 1 <= f.stat().st_size <= 12000000:
            raise ValueError("sheet input")
        with Image.open(f, formats=["PNG", "JPEG", "WEBP"]) as img:
            if img.width * img.height > 14000000 or getattr(img, "n_frames", 1) != 1:
                raise ValueError("sheet image")
            im = ImageOps.exif_transpose(img).convert("RGB")
            im.thumbnail((cell_w-10, cell_h-44), Image.Resampling.LANCZOS)
            x, y = (i % cols) * cell_w, 84 + (i // cols) * cell_h
            sheet.paste(im, (x + (cell_w-im.width)//2, y + 40 + (cell_h-40-im.height)//2))
            pen.text((x+10, y), name, font=_font(32), fill="#91d8ff")
    for quality in (90, 81, 69, 55):
        output = BytesIO()
        sheet.save(output, "JPEG", quality=quality)
        raw = output.getvalue()
        if len(raw) <= MAX_JPEG:
            return Sheet(base64.b64encode(raw).decode("ascii"), mark, tuple(labels),
                         hashlib.sha256(raw).hexdigest())
    raise ValueError("sheet bytes")


def decode(value):
    """The provider never accepts file paths, URLs or media outside the bounded JPEG envelope."""
    from PIL import Image
    if type(value) is not str or len(value) > 4*((MAX_JPEG+2)//3):
        raise ValueError("sheet bytes")
    raw = base64.b64decode(value, validate=True)
    if not raw.endswith(b"\xff\xd9") or len(raw)>MAX_JPEG:
        raise ValueError("sheet format")
    with Image.open(BytesIO(raw), formats=["JPEG"]) as image:
        if (image.width != 1792 or not 80 < image.height <= 1704 or
                image.mode != 'RGB' or any(kind not in ("APP0",) for kind, _ in image.applist)):
            raise ValueError("sheet shape")
        image.load()
    return raw


def verify(sheets, value):
    if (not isinstance(value, str) or re.findall(r"[0-9]+", value) != [s.mark for s in sheets]):
        from .brain_mcp import CallError
        raise CallError("image_receipt")
