"""Workshop-only media provenance and per-object duplicate guard.

The classifier supplies *candidates*. Its answer cannot create a publication, clip
or file. Byte verification stays in scene_visual.sheets and the pinned clip reader.
No labels, paths, URLs or model prose are copied into the ownership index.
"""
import math
import re

from . import scene_part_video as video, scene_visual as vision


def _require(ok):
    if not ok:
        raise ValueError("unverified workshop evidence")


def _match(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _sha(value):
    return _match("[a-f0-9]{64}", value)


def _time(t):
    return type(t) in (float, int) and 0 <= t <= 10**8 and math.isfinite(t)


def _item(data):
    cursor = data["cursor"]
    _require(type(cursor) is int and 0 <= cursor < len(data["catalog"]))
    target = data["catalog"][cursor]["id"]
    _require(_match(r"part_[0-9]{3,5}", target))
    return target


def _media(p):
    photos, frames = p["photos"], p["video"]["frames"]
    _require(type(photos) is list and type(frames) is list and len(photos) <= 8 and len(frames) <= 8)
    for prefix, rows in (("P", photos), ("V", frames)):
        for i, row in enumerate(rows, 1):
            _require(row["id"] == prefix+str(i))
            digest = row["sha256"]
            _require(_sha(digest) and _match(r"photo-"+digest[:24]+r"\.(?:jpg|webp|png)", row["filename"]))
            if prefix == "P":
                _require(_match("[a-f0-9]{32}", row["dhash"]))
                _require(_match(r"S[1-9][0-9]?", row["source"]))
            else:
                _require(_match("[a-f0-9]{36}", row["dhash"]) and row["filename"].endswith(".jpg"))
                _require(_match(r"[SCU][1-9][0-9]?", row["source"]))
                _require(_sha(row["clip_sha256"]) and _time(row["t"]))
    return photos + frames


def _fingerprint(row):
    info = {"dhash": row["dhash"]}
    if row["id"].startswith("V"):
        info.update(clip=row["clip_sha256"], t=row["t"])
    return info


def _owners(data):
    """Fingerprint namespaces match scene_photos (128 bits) and scene_part_video (144)."""
    owners = data["workshop"].get("evidence_owners", {})
    _require(type(owners) is dict and len(owners) <= 8192)
    for digest, rec in owners.items():
        _require(_sha(digest) and _match(r"part_[0-9]{3,5}", rec["id"]))
        if "clip" in rec:
            _require(_match("[a-f0-9]{36}", rec["dhash"]) and _sha(rec["clip"]) and _time(rec["t"]))
        else:
            _require(_match("[a-f0-9]{32}", rec["dhash"]))
    return owners


def _duplicate(digest, rec, index, target=None):
    for sha, other in index.items():
        if target is not None and other["id"] == target:
            continue
        if digest == sha:
            return True
        if "clip" in rec and rec["clip"] == other.get("clip") and rec["t"] == other["t"]:
            return True
        a, b = rec["dhash"], other["dhash"]
        if len(a) == len(b) and (int(a,16) ^ int(b,16)).bit_count() <= (8 if len(a)==32 else 14):
            return True
    return False


def screen(data):
    """Before match, suppress cross-object and within-batch repeats and close ID gaps."""
    p = data["part"]
    _require("visual" not in p)
    target, owners = _item(data), _owners(data)
    local, keep = {}, {"P": [], "V": []}
    for row in _media(p):
        sha, record = row["sha256"], _fingerprint(row)
        if _duplicate(sha,record,owners,target) or _duplicate(sha,record,local):
            continue
        local[sha] = record
        prefix = row["id"][0]
        keep[prefix].append(dict(row,id=prefix+str(len(keep[prefix])+1)))
    removed = len(p["photos"])+len(p["video"]["frames"])-len(local)
    p["photos"], p["video"]["frames"] = keep["P"], keep["V"]
    return removed


def _local(row, cfg, data, target):
    """Only frames marked for this subject by the current pinned clip index."""
    if cfg is None or data is None or row.get("url") != "":
        return False
    clips = data.get("clips", [])
    number = int(row["source"][1:])
    if not 1 <= number <= len(clips) <= 12:
        return False
    digest, t = row["clip_sha256"], row["t"]
    entry = data.get("clip_index", {}).get(digest)
    if not entry or clips[number-1]["sha256"] != digest:
        return False
    if entry["binding"] != video._binding(cfg,data) or entry["model"] != video.plan.current_model():
        return False
    if not _time(entry["duration"]) or t > entry["duration"]:
        return False
    matches = [m for m in entry["matches"] if m["t"] == t]
    receipts = entry.get("receipts", [])
    return (len(matches) == 1 and matches[0]["id"] == target and matches[0]["clue"] == row["clue"]
            and _time(matches[0]["t"]) and type(matches[0]["cell"]) is int
            and 1 <= matches[0]["cell"] <= entry["cells"] <= 96
            and bool(receipts) and all(s["checked"] is True and _sha(s["sha256"]) for s in receipts))


def _public(row, links):
    """Cards, posters and partial URL matches never establish decoded frame provenance."""
    url = row.get("url")
    if not url or video._direct(url) != url:
        return False
    return sum(link.get("kind") == "direct" and link.get("url") == url
               and link.get("source") == row["source"] for link in links) == 1


def evidence(p, *, cfg=None, data=None):
    """Expose only media-ID to provenance-ID associations; no file metadata in prompts."""
    try:
        visual = p["visual"]
        _require(visual["method"] == vision.VERSION)
        media = _media(p)
        classes = visual["classification"]
        _require(set(classes) == {row["id"] for row in media})
        sources = p["sources"]
        _require(type(sources) is list and len(sources) <= 18)
        pages = {s["id"]:s["kind"] for s in sources}
        _require(len(pages)==len(sources) and all(_match(r"S[1-9][0-9]?", k) for k in pages))
        links = p["video"].get("links", [])
        _require(type(links) is list and len(links) <= 16)
        target, owners = (_item(data),_owners(data)) if data is not None else (None,{})
        result, batch = {}, {}
        for row in media:
            key, source, digest = row["id"], row["source"], row["sha256"]
            kind = classes[key]["kind"]
            _require(kind in ("candidate","general","reject"))
            record = _fingerprint(row)
            _require(not _duplicate(digest,record,batch))
            batch[digest] = record
            if kind != "candidate" or _duplicate(digest,record,owners,target):
                continue
            if source.startswith("S") and pages.get(source) not in ("page","reference"):
                continue
            if key.startswith("V"):
                if source.startswith("C"):
                    if not _local(row,cfg,data,target):
                        continue
                elif not _public(row,links):
                    continue
            result[key] = source
        return result
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError):
        raise ValueError("invalid workshop evidence") from None


def register(cfg, data):
    """After review, reserve the eligible observations, including unused alternatives."""
    w, p = data["workshop"], data["part"]
    draft = w["draft"]
    target = _item(data)
    valid = evidence(p,cfg=cfg,data=data)
    rows = {r["id"]:r for r in _media(p) if r["id"] in valid}
    _require(target == draft["id"] and valid and valid == draft["evidence"]
             and draft["refs"] == {k:r["sha256"] for k,r in rows.items()})
    updated = dict(_owners(data))
    for row in rows.values():
        rec = dict(_fingerprint(row), id=target)
        old = updated.setdefault(row["sha256"], rec)
        _require(old == rec)
    _require(len(updated) <= 8192)
    w["evidence_owners"] = updated
