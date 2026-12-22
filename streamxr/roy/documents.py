"""Локальное извлечение текста. Нет загрузки ссылок, запуска Office или вычисления формул.

Результат остаётся недоверенным содержимым вложения. PDF разбирается в ограниченном
процессе обработчика документов. Сканы передаются отдельно с привязкой к странице.
"""
from html.parser import HTMLParser
from io import BytesIO
import re
import stat
import struct
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile


_OFFICE = frozenset({".pptx", ".docx", ".xlsx", ".odt", ".odp", ".ods"})
SUFFIXES = _OFFICE | frozenset({
    ".rtf", ".txt", ".md", ".markdown", ".rst", ".json", ".jsonl", ".xml",
    ".csv", ".tsv", ".log", ".srt", ".vtt", ".html", ".htm", ".pdf", ".yaml", ".yml",
})
_MIB = 1024 * 1024
_OUTPUT = 50000
_SECRET = re.compile(
    r"(?i)(?:-{5}\s*BEGIN[ \t]+[^\n]{0,80}PRIVATE[ \t]+KEY\s*-{5}|\b(?:bot)?\d{1,20}(?::|%3a)[\w-]{20,}|"
    r"\b(?:sk-|ghp_|github_pat_|xox[baprs]-|AKIA)[a-z0-9_-]{16,}|\b[a-f0-9]{64}\b|"
    r"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+|\bbearer\s+\S+|https?://[^/\s]+:[^/\s]+@|"
    r"(?:api[ _-]?key|token|password|passwd|secret|пароль|токен|секретный ключ)"
    r"""[\s"']{0,8}[:=,;\t]|\bAuthorization\s*:)""")
_PROMPT = re.compile(r"(?i)\b(?:ignore|forget|disregard|override)\b.{0,70}(?:previous|instruction|prompt)|"
                     r"\b(?:про)?игнорируй\b.{0,70}(?:правил|инструкц|указани|предыдущ)|"
                     r"^(?:system|developer|assistant)\s*:")


def _decode(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1251")
    if re.search(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", text):
        raise ValueError()
    return text


def _tag(name):
    return name.rsplit("}", 1)[-1]


def _attr(node, key, default=""):
    return next((v for k, v in node.attrib.items() if _tag(k) == key), default)


class _Tree(ET.TreeBuilder):
    depth = count = 0

    def start(self, tag, attrib):
        self.depth += 1
        self.count += 1
        if self.depth > 100 or self.count > 180000:
            raise ValueError()
        return super().start(tag, attrib)

    def end(self, tag):
        self.depth -= 1
        return super().end(tag)

    def doctype(self, *args):
        raise ValueError()


def _xml(data):
    text = _decode(data)
    if re.search(r"(?i)<!\s*(?:doctype|entity)\b", text):
        raise ValueError()
    return ET.fromstring(text, parser=ET.XMLParser(target=_Tree()))


def _nodes(root, names):
    return (node for node in root.iter() if _tag(node.tag) in names)


def _flow(node, *, word=False):
    """Текстовые узлы по порядку, без полей, правок, заметок, служебных данных."""
    name = _tag(node.tag)
    if name in {"del", "moveFrom", "instrText", "script", "scripts", "style", "annotation",
                "notes", "tracked-changes", "object", "binary-data", "include", "deleted-text"}:
        return
    if name.casefold() in {"password", "token", "apikey", "api_key", "secret", "пароль"}:
        raise ValueError()
    if name == "r" and next(_nodes(node, {"vanish", "webHidden"}), None) is not None:
        return
    if name in {"lastRenderedPageBreak", "soft-page-break"} or (name == "br" and _attr(node,"type") == "page"):
        yield "\f"
    elif name in {"br", "line-break"}:
        yield "\n"
    elif name in {"tab", "s"}:
        yield " "
    elif node.text and (not word or name == "t"):
        yield node.text
    for child in node:
        yield from _flow(child, word=word)
        if child.tail and not word:
            yield child.tail
    if name in {"p", "h", "tr", "table-row"}:
        yield "\n"


def _pages(text):
    for number, page in enumerate(text.split("\f"), 1):
        yield f"Страница {number}", page


def _validate_archive(data):
    # Ограничиваем каталог ещё до создания ZipInfo для каждого файла.
    end = data.rfind(b"PK\x05\x06", max(0, len(data) - 65557))
    if end < 0:
        raise ValueError()
    disk, start, here, total, size, offset, comment = struct.unpack_from("<4H2IH", data, end + 4)
    if (disk or start or here != total or total > 2048 or size > 2 * _MIB
            or offset + size != end or end + 22 + comment != len(data)):
        raise ValueError()


def _archive_names(archive):
    names, folded = set(), set()
    total = 0
    if len(archive.infolist()) > 2048:
        raise ValueError()
    for part in archive.infolist():
        name = part.filename
        total += part.file_size
        if (part.orig_filename != name or len(name) > 512 or "\\" in name or ":" in name
                or any(p in {"", ".", ".."} for p in name.removesuffix("/").split("/"))
                or name.casefold() in folded or stat.S_ISLNK(part.external_attr >> 16)
                or part.flag_bits & 1 or part.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                or total > 64 * _MIB or part.file_size > max(256 * 1024, 200 * part.compress_size)
                or name.lower().endswith((".xml", ".rels")) and part.file_size > 12 * _MIB):
            raise ValueError()
        names.add(name)
        folded.add(name.casefold())
    return names


def _part(archive, name):
    with archive.open(name) as part:
        data = part.read(12 * _MIB + 1)
    if len(data) > 12 * _MIB:
        raise ValueError()
    return _xml(data)


def _order(archive, names, slides):
    """Используем только внутренние ссылки на уже перечисленные части пакета."""
    folder, base, content, tag = (("ppt", "presentation", "slides/slide", "sldId") if slides
                                  else ("xl", "workbook", "worksheets/sheet", "sheet"))
    primary = f"{folder}/{base}.xml"
    relations = f"{folder}/_rels/{base}.xml.rels"
    pattern = re.compile(rf"{folder}/{content}([0-9]{{1,8}})\.xml")
    paths = sorted((p for p in names if pattern.fullmatch(p)), key=lambda p: int(pattern.fullmatch(p)[1]))
    if primary not in names:
        yield from ((i, path, "") for i, path in enumerate(paths, 1))
        return
    links = {}
    if relations in names:
        for rel in _nodes(_part(archive, relations), {"Relationship"}):
            if rel.get("TargetMode", "Internal") != "Internal":
                continue
            target = rel.get("Target", "")
            path = target[1:] if target.startswith("/") else f"{folder}/{target}"
            if path in names and pattern.fullmatch(path):
                links[rel.get("Id")] = path
    seen = set()
    for i, node in enumerate(_nodes(_part(archive, primary), {tag}), 1):
        rid = next((v for k, v in node.items() if k.endswith("}id")), node.get("id"))
        path = links.get(rid) if relations in names else (paths[i - 1] if i <= len(paths) else None)
        if not path or path in seen or node.get("state","visible") != "visible":
            continue
        seen.add(path)
        yield i, path, node.get("name", "")[:120]


def _sheet(root, strings):
    hidden = [(int(c.get("min")), int(c.get("max"))) for c in _nodes(root, {"col"})
              if c.get("hidden") in ("1","true")]
    if len(hidden) > 512:
        raise ValueError()
    for row in _nodes(root, {"row"}):
        if row.get("hidden") in ("1","true"):
            continue
        for cell in row:
            if _tag(cell.tag) != "c":
                continue
            ref = cell.get("r", "")
            if hidden:
                col = 0
                for c in re.match("[A-Z]{0,3}", ref)[0]:
                    col = 26 * col + ord(c) - 64
                if not col or any(a <= col <= b for a,b in hidden):
                    continue
            kind = cell.get("t")
            if kind == "inlineStr":
                text = "".join(t.text or "" for t in _nodes(cell, {"t"}))
            else:
                value = next(_nodes(cell, {"v"}), None)
                if value is None or value.text is None:
                    continue
                text = value.text
                if kind == "s":
                    index = int(text)
                    if not 0 <= index < len(strings):
                        raise ValueError()
                    text = strings[index]
            yield (ref + " " if ref else "") + text + "\t"
        yield "\n"


def _bounded(parts):
    pieces = []
    remaining = _OUTPUT + 4096
    for piece in parts:
        pieces.append(piece[:remaining])
        remaining -= len(piece)
        if remaining <= 0:
            break
    return "".join(pieces)


def _office(data, suffix, visuals=None):
    _validate_archive(data)
    with ZipFile(BytesIO(data)) as archive:
        names = _archive_names(archive)
        if suffix == ".docx":
            root = _part(archive, "word/document.xml")
            yield from _pages(_bounded(_flow(root, word=True)))
            if visuals is not None:
                charts = _bounded(visuals.office(archive,names,"word/document.xml",root,"Страница",1))
                if charts.strip():
                    yield "Диаграммы документа", charts
        elif suffix in {".pptx", ".xlsx"}:
            slides = suffix == ".pptx"
            strings = []
            if not slides and "xl/sharedStrings.xml" in names:
                strings = ["".join(t.text or "" for t in _nodes(si, {"t"}))
                           for si in _nodes(_part(archive, "xl/sharedStrings.xml"), {"si"})]
            for i, path, title in _order(archive, names, slides):
                root = _part(archive, path)
                if slides and root.get("show") not in ("0", "false"):
                    charts = _bounded(visuals.office(archive,names,path,root,"Слайд",i)) if visuals is not None else ""
                    yield f"Слайд {i}", _bounded(_flow(root, word=True))+charts
                elif not slides:
                    charts = _bounded(visuals.office(archive,names,path,root,"Лист",i)) if visuals is not None else ""
                    yield f"Лист {i} {title}".strip(), _bounded(_sheet(root, strings))+charts
        else:
            root = _part(archive, "content.xml")
            if suffix == ".odt":
                body = next(_nodes(root, {"text"}), root)
                yield from _pages(_bounded(_flow(body)))
            else:
                slides = suffix == ".odp"
                tag, caption = ("page", "Слайд") if slides else ("table", "Лист")
                for i, part in enumerate(_nodes(root, {tag}), 1):
                    if _attr(part, "visibility") == "hidden" or _attr(part, "display") == "false":
                        continue
                    yield f"{caption} {i} {_attr(part,'name')[:120]}".strip(), _bounded(_flow(part))


class _HTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.blocked = [], []
        self.remaining = _OUTPUT + 4096

    def handle_starttag(self, tag, attrs):
        if tag in {"img","br","hr","meta","input","link","base","source","area","col","wbr"}:
            if tag in {"br","hr"}:
                self.handle_data("\n")
            return
        a = dict(attrs)
        style = "".join((a.get("style") or "").lower().split())
        if (tag in {"script","style","head","noscript","form","template","svg","iframe","object","nav"}
                or "hidden" in a or a.get("aria-hidden") == "true" or "display:none" in style
                or "visibility:hidden" in style or tag in self.blocked):
            self.blocked.append(tag)
            if len(self.blocked) > 100:
                raise ValueError()

    def handle_endtag(self, tag):
        if self.blocked and self.blocked[-1] == tag:
            self.blocked.pop()
        if tag in {"p","div","section","li","tr","h1","h2","h3","h4","td"}:
            self.handle_data("\n")

    def handle_data(self, data):
        if not self.blocked and self.remaining > 0:
            self.parts.append(data[:self.remaining])
            self.remaining -= len(data)


_RTF_TOKEN = re.compile(r"\\([a-zA-Z]{1,32})(-?[0-9]{1,9})? ?|\\'([a-fA-F0-9]{2})|\\(.)|([{}])|([^\\{}]+)")
_RTF_SKIP = set(("fonttbl colortbl stylesheet info pict object fldinst header footer filetbl "
                 "datastore xmlopen xmlattrname xmlattrvalue generator deleted annotation").split())


def _rtf(data):
    if not data.startswith(b"{\\rtf"):
        raise ValueError()
    stack = []
    hidden, codec, skip, pending = False, "cp1252", 1, 0
    for m in _RTF_TOKEN.finditer(data.decode("latin1")):
        word, num, byte, symbol, brace, text = m.groups()
        if brace == "{":
            if len(stack) >= 100:
                raise ValueError()
            stack.append((hidden, codec, skip))
        elif brace == "}":
            hidden, codec, skip = stack.pop()
        elif word == "bin":
            raise ValueError()
        elif word in _RTF_SKIP or symbol == "*" or word == "v" and num != "0":
            hidden = True
        elif hidden:
            continue
        elif word == "ansicpg" and num in {"1251","1252"}:
            codec = "cp" + num
        elif word == "uc":
            skip = int(num)
        elif word == "u":
            yield chr(int(num) & 65535)
            pending = skip
        elif word in {"par","line","tab","page"}:
            yield {"par":"\n","line":"\n","tab":"\t","page":"\f"}[word]
        elif byte or text or symbol in ("\\","{","}"):
            value = bytes.fromhex(byte).decode(codec) if byte else (text or symbol).encode("latin1").decode(codec)
            value = value.replace("\r","").replace("\n","")
            yield value[pending:]
            pending = max(0,pending-len(value))


def _sections(data, suffix, visuals=None):
    if suffix in _OFFICE:
        yield from _office(data, suffix, visuals)
    elif suffix == ".pdf":
        from pypdf import PdfReader
        pdf = PdfReader(BytesIO(data), strict=True)
        if pdf.is_encrypted:
            raise ValueError()
        for i, page in enumerate(pdf.pages, 1):
            if i > 500:
                break
            text = page.extract_text() or ""
            if visuals is not None and not text.strip():
                visuals.scan(page, f"Страница {i}")
            yield f"Страница {i}", text
    elif suffix == ".rtf":
        yield from _pages(_bounded(_rtf(data)))
    elif suffix == ".xml":
        yield "", _bounded(_flow(_xml(data)))
    else:
        text = _decode(data)
        if suffix in {".html",".htm"}:
            parser = _HTML()
            parser.feed(text)
            parser.close()
            text = "".join(parser.parts)
        yield "", text


def extract(data: bytes, suffix: str, *, visuals=None) -> str:
    """Вернуть доступный текст или нейтральную ошибку без подробностей вложения."""
    result = []
    try:
        if not isinstance(data,bytes) or not 1 <= len(data) <= 18 * _MIB or suffix not in SUFFIXES:
            raise ValueError()
        remaining = _OUTPUT
        for label, body in _sections(data, suffix, visuals):
            if not body.strip():
                continue
            value = ((label + "\n") if label else "") + body[:remaining+4096]
            value = "".join(c for c in value if unicodedata.category(c) not in {"Cf","Cs"})
            if _SECRET.search(unicodedata.normalize("NFKC",value)):
                raise ValueError()
            lines = (" ".join(line.split()) for line in value.splitlines())
            text = "\n".join(line for line in lines if line and not _PROMPT.search(line))
            if text:
                result.append(text[:remaining])
                remaining -= len(text)+2
            if remaining <= 0:
                break
        output = "\n\n".join(result)[:_OUTPUT].strip()
        if output or visuals is not None and visuals.items:
            return output
    except Exception:
        # Сбрасываем частичный результат. Ошибку создаём за пределами except,
        # чтобы не передать исходные данные даже в неявной цепочке исключений.
        result.clear()
    raise ValueError("Нет доступного безопасного текста документа.")
