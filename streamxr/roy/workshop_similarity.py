"""Compare the three orthographic masks of reopened assets, never the RGB showcase."""
import base64
import io
from hashlib import sha256

from . import scene_visual

_VIEWS = ("top","front","right")
_GRID = 32


def _mask(raw):
    from PIL import Image
    with Image.open(io.BytesIO(raw),formats=["PNG"]) as image:
        if image.size != (1024,768) or image.mode!="L":
            raise ValueError("projection format")
        # workshop_blender._png reserves 249 for the background.
        mask = image.point([0 if i==249 else 255 for i in range(256)])
        box = mask.getbbox()
        if not box:
            raise ValueError("empty projection")
        # Keep the original aspect ratio. Remove empty margins and uniformly fit.
        crop = mask.crop(box)
        side = max(crop.size)
        tile = Image.new("L",(side,side))
        tile.paste(crop,((side-crop.width)//2,(side-crop.height)//2))
        return tile.resize((_GRID,_GRID),Image.Resampling.BOX).tobytes()


def descriptor(run,views):
    cells = []
    for key in _VIEWS:
        path = scene_visual.checked(run,key+".png",views[key])
        raw = path.read_bytes()
        if sha256(raw).hexdigest()!=views[key]:
            raise ValueError("changed projection")
        cells.append(_mask(raw))
    return base64.b64encode(b"".join(cells)).decode("ascii")


def close(a,b):
    # A hit means manual review, never a proof of identity. For a common layout
    # require at least 92% weighted overlap in EACH view, not just the footprint.
    n = _GRID**2
    def unpack(x):
        if type(x) is not str or len(x)!=4*n:
            raise ValueError("invalid view summary")
        return base64.b64decode(x,validate=True)
    left,right = unpack(a),unpack(b)
    if len(left)!=3*n or len(right)!=3*n:
        raise ValueError("invalid view summary")
    for start in range(0,len(left),n):
        l,r = left[start:start+n],right[start:start+n]
        total = sum(l)+sum(r)
        diff = sum(abs(i-j) for i,j in zip(l,r))
        if not total or (total-diff)*100 < (total+diff)*92:
            return False
    return True


def conflict(reports, subject, descriptor):
    return any(close(descriptor,other) for r in reports if r["id"]!=subject
               for other in r.get("outlines",[]))
