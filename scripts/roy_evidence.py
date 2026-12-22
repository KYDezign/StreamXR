"""Pack a flat directory of manually anonymised JSON reports; verify offline.

python scripts/roy_evidence.py pack REPORT_DIR NEW.zip
python scripts/roy_evidence.py verify NEW.zip [--sha256 TRUSTED_ARCHIVE_DIGEST]

The checks below catch common accidental disclosures. Review the data before
packing. A valid checksum establishes integrity, not the truth of the report.
"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import math
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import unicodedata
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_STORED

ROOT = Path(__file__).resolve().parents[1]
META = "metadata.json"
MANIFEST = "SHA256SUMS"
MAX_FILES = 64
MAX_ITEM = 2 * 1024 * 1024
MAX_ARCHIVE = 16 * 1024 * 1024
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*\.json")
_HASH = re.compile("[0-9a-f]{64}")
_PRIVATE_KEYS = re.compile(
    r"(?i)(?:chat(?:id|name|title)?|threadid|user(?:id|name|profile)?|actor|owner|phone|email|"
    r"address|contact|peer|recipient|sender|messages?|history|transcript|prompt|conversation|"
    r"requestbody|responsebody|raw|body|authorization|cookie|.*(?:token|secret|password|passwd|"
    r"apikey|credential|privatekey)|переписка|текстсообщения|пароль|токен|телефон|адрес|почта)")
_PRIVATE_TEXT = re.compile(
    r"(?i)(?:[a-z]:[/\\]|\\\\|(?:^|[\s=:])(?:~/|/(?:home|users|root|private|var|tmp)/)|"
    r"%?(?:USERPROFILE|APPDATA|LOCALAPPDATA)%|(?:https?|file|tg)://|t\.me/|@[\w-]+|"
    r"-----BEGIN |(?:bot)?\d{6,20}:[\w-]{15,}|(?:sk-|gh[pousr]_|github_pat_|AKIA|xox[baprs]-)[\w-]{12,}|"
    r"bearer\s+\S+|(?:password|passwd|token|key|secret|authorization|cookie|chat[_-]?id|пароль|токен)"
    r"\s*[:=]\s*\S|[a-z0-9+/_=-]{100,})")


def _safe_path(path):
    path = Path(path).absolute()
    if ".." in path.parts or path.anchor.startswith(("\\\\", "//")):
        raise ValueError("local paths only")
    for p in (path, *path.parents):
        if p.is_symlink() or getattr(p, "is_junction", lambda:False)():
            raise ValueError("links not accepted")
    return path


def _read(path, limit):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or not 0<info.st_size<=limit
            or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("invalid input")
    with path.open("rb") as f:
        if not os.path.samestat(info, os.fstat(f.fileno())):
            raise ValueError("changed input")
        raw = f.read(limit+1)
    if len(raw)!=info.st_size:
        raise ValueError("changed input")
    return raw


def _git(*args):
    return subprocess.run(["git","--no-optional-locks","--literal-pathspecs",*args], cwd=ROOT,
                          stdin=subprocess.DEVNULL, capture_output=True, check=True,
                          timeout=20, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)).stdout.strip()


def metadata():
    return dict(format=1, revision=_git("rev-parse","--verify","HEAD").decode("ascii"),
                dirty=bool(_git("status","--porcelain","--untracked-files=normal")),
                version=_read(ROOT/"VERSION",96).decode("ascii").strip(),
                python=platform.python_version(), os=platform.system()+" "+platform.release())


def _check_meta(meta):
    if (not isinstance(meta,dict) or set(meta)!={"format","revision","dirty","version","python","os"}
            or type(meta["dirty"]) is not bool or type(meta["format"]) is not int or meta["format"]!=1
            or not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?",meta["revision"])
            or not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?",meta["version"])
            or not re.fullmatch(r"\d+\.\d+\.\d+[a-z0-9]*",meta["python"])
            or not re.fullmatch(r"[a-zA-Z]+ [a-zA-Z0-9._+-]{1,80}",meta["os"])):
        raise ValueError("metadata")


def _object(pairs):
    out = dict(pairs)
    if len(out)!=len(pairs):
        raise ValueError("duplicate key")
    return out


def _inspect(value, depth=0):
    if depth>40:
        raise ValueError("nested data")
    if isinstance(value, dict):
        for key, child in value.items():
            _inspect(key, depth+1)
            if _PRIVATE_KEYS.fullmatch(re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", key))):
                raise ValueError("private field")
            _inspect(child, depth+1)
    elif isinstance(value,list):
        for child in value:
            _inspect(child, depth+1)
    elif isinstance(value,str):
        clean = unicodedata.normalize("NFKC",value)
        if (_PRIVATE_TEXT.search(clean) or any(unicodedata.category(c) in {"Cf","Cs"} for c in clean)):
            raise ValueError("possible private data")
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("nonfinite")


def _check(payload):
    if META not in payload or not 2 <= len(payload) <= MAX_FILES+1:
        raise ValueError("report count")
    if len({s.lower() for s in payload}) != len(payload):
        raise ValueError("duplicate file")
    for name, raw in payload.items():
        if (len(name)>96 or not _NAME.fullmatch(name) or not 0<len(raw)<=MAX_ITEM
                or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d",name.split(".")[0])):
            raise ValueError("invalid report")
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_object)
        if not isinstance(data,(dict,list)) or not data:
            raise ValueError("empty report")
        _inspect(data)
        if name == META:
            _check_meta(data)
    return json.loads(payload[META].decode("utf-8"))


def _archive(payload):
    manifest = "".join(f"{sha256(raw).hexdigest()}  {name}\n"
                       for name,raw in sorted(payload.items())).encode("ascii")
    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_STORED, allowZip64=False) as archive:
        for name,raw in [*sorted(payload.items()),(MANIFEST,manifest)]:
            entry = ZipInfo(name, date_time=(1980,1,1,0,0,0))
            entry.create_system = 3
            entry.external_attr = 0o100600 << 16
            archive.writestr(entry,raw)
    return buf.getvalue()


def _verify(raw, expected):
    digest = sha256(raw).hexdigest()
    if expected is not None and (not _HASH.fullmatch(expected.lower()) or digest!=expected.lower()):
        raise ValueError("archive digest")
    if not 0 < len(raw) <= MAX_ARCHIVE:
        raise ValueError("archive limit")
    with ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        if (not 3<=len(entries)<=MAX_FILES+2 or sum(e.file_size for e in entries)>MAX_ARCHIVE
                or len({e.filename for e in entries})!=len(entries)
                or any(e.compress_type!=ZIP_STORED or e.flag_bits or e.filename!=e.orig_filename
                       or e.file_size!=e.compress_size or not 0<e.file_size<=MAX_ITEM for e in entries)):
            raise ValueError("invalid archive")
        payload = {e.filename:archive.read(e) for e in entries}
    if not payload.pop(MANIFEST,None):
        raise ValueError("missing manifest")
    meta = _check(payload)
    # Regeneration also rejects extra data, comments, missing checksums, and ZIP metadata leaks.
    if _archive(payload)!=raw:
        raise ValueError("contents or manifest differ")
    return dict(sha256=digest, bytes=len(raw), reports=len(payload)-1, metadata=meta)


def pack(source, destination):
    folder, target = _safe_path(source), _safe_path(destination)
    if (not folder.is_dir() or target.suffix.lower()!=".zip" or target.exists()
            or target.parent.resolve().is_relative_to(folder.resolve())):
        raise ValueError("use a new ZIP outside the input directory")
    if folder.resolve().is_relative_to(ROOT):
        rel = folder.resolve().relative_to(ROOT)
        if _git("ls-files","--",rel.as_posix()):
            raise ValueError("repository input")
    payload = {META:json.dumps(metadata(),sort_keys=True,ensure_ascii=True).encode("ascii")+b"\n"}
    for path in folder.iterdir():
        if (len(payload)>MAX_FILES or not _NAME.fullmatch(path.name) or path.name.lower()==META
                or len(path.name)>96):
            raise ValueError("JSON reports only")
        payload[path.name] = _read(_safe_path(path), MAX_ITEM)
        if sum(map(len,payload.values())) > MAX_ARCHIVE:
            raise ValueError("size limit")
    _check(payload)
    raw = _archive(payload)
    result = _verify(raw,None)
    with target.open("x+b") as output:
        output.write(raw)
        output.seek(0)
        if output.read(len(raw)+1)!=raw:
            raise ValueError("write check")
    return result


def verify(path, expected=None):
    return _verify(_read(_safe_path(path), MAX_ARCHIVE), expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("pack")
    create.add_argument("reports")
    create.add_argument("archive")
    validate = commands.add_parser("verify")
    validate.add_argument("archive")
    validate.add_argument("--sha256")
    args = parser.parse_args()
    try:
        result = pack(args.reports,args.archive) if args.command=="pack" else verify(args.archive,args.sha256)
    except (ValueError,TypeError,OSError,RecursionError,BadZipFile,subprocess.SubprocessError):
        print("FAIL. Проверьте обезличивание, состав JSON, доступность Git при упаковке и целостность ZIP.",
              file=sys.stderr)
        return 1
    print(json.dumps(dict(status="OK",**result),ensure_ascii=True))
    return 0


if __name__=="__main__":
    sys.exit(main())
