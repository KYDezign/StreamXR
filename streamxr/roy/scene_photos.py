"""Кандидаты из открытых публикаций. Содержимое и подписи не доказывают совпадение."""
from contextlib import closing
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
from time import monotonic
from urllib.parse import unquote, urljoin, urlsplit

from . import research, scene_photo_index as index, scene_research, web_reader

_FORMATS = {"image/jpeg": ("JPEG", "jpg"), "image/png": ("PNG", "png"), "image/webp": ("WEBP", "webp")}
_HTML = ("text/html", "application/xhtml+xml")
_MAX_IMAGE = 4 * 1024 * 1024
_SECONDS = 36
_DECORATION = re.compile(
    r"(?i)(?:^|[\W_])(?:logo\w*|icons?\w*|favicon\w*|avatar\w*|banner\w*|sprites?|"
    r"emoji\w*|buttons?|badges?|tracking|pixel|spacer|placeholder|loader|"
    r"логотип\w*|иконк\w*|аватар\w*|баннер\w*)(?:$|[\W_])")


def _address(value):
    url = scene_research._url(value)
    if not url and isinstance(value, str) and len(value) <= 500:
        # A date path or a separate thumbnail width isn't a phone number.
        # Preserve the shared checks on host, basename and all other segments.
        display, sep, path = value.removeprefix("https://").partition("/")
        if value.startswith("https://") and sep and not re.search(r"[%?#&;\\\s]", value):
            reduced = re.sub(r"(?:^|(?<=/))(?:19|20)\d{2}/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12]\d|3[01])/",
                             "date/", path)
            if re.search(r"(?i)\.(?:jpg|jpeg|png|webp)$", reduced):
                reduced = re.sub(r"/(?:[1-9]\d{2,3}(?:x[1-9]\d{2,3})?)/(?=[^/]+$)", "/size/", reduced)
                # A CDN content hash in the final filename is not a phone number.
                # Preserve checks on hosts, all path segments and any other digits.
                reduced = re.sub(r"(?i)(?:^|(?<=/))(?=[a-f0-9]{32,64}\.)(?=[a-f0-9]*[a-f])"
                                 r"(?:[a-f0-9]{32}|[a-f0-9]{40}|[a-f0-9]{64})(?=\.(?:jpg|jpeg|png|webp)$)",
                                 lambda m: m[0] if re.search(r"\d{8}", m[0]) else "image", reduced)
            if reduced != path and scene_research._url("https://" + display + "/" + reduced):
                try:
                    url = web_reader._url(value)
                except ValueError:
                    return ""
    if not url or urlsplit(url).hostname == "news.google.com":
        return ""
    return url


class _Photos(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.items = []
        self.meta = None
        self.descriptions = []
        self.linked_data = False

    def handle_starttag(self, tag, attrs):
        if len(self.stack) >= 128:
            raise ValueError
        a = {k: v or "" for k, v in attrs}
        _, hidden, figure, caption = self.stack[-1] if self.stack else ("", False, None, False)
        if tag=="script":
            # Never execute script content. Only accept explicit ImageObject captions,
            # and later only for a URL also present in the visible page.
            self.linked_data=(not hidden and a.get("type","").lower().strip()=="application/ld+json"
                              and "src" not in a and "hidden" not in a and a.get("aria-hidden")!="true")
        hidden = (hidden or tag in web_reader._DROP or "hidden" in a or a.get("aria-hidden") == "true"
                  or web_reader._HIDE.search("".join(a.get("style", "").lower().split()))
                  or web_reader._HIDDEN_CLASS.search(a.get("class", "").lower())
                  or _DECORATION.search(a.get("class", "") + " " + a.get("id", "")))
        if tag == "figure":
            figure, caption = [], False
        if tag not in web_reader._VOID:
            self.stack.append((tag, hidden, figure, caption or tag == "figcaption"))
        if hidden or len(self.items) >= 80:
            return
        if tag == "meta":
            key = (a.get("property") or a.get("name", "")).lower()
            if key in ("og:image", "og:image:url", "og:image:secure_url", "twitter:image"):
                self.meta = []
                self.items.append((1, a.get("content", ""), "", self.meta))
            elif key in ("og:image:alt", "twitter:image:alt") and self.meta is not None:
                self.meta.append(a.get("content", "")[:320])
        if tag == "img":
            if any(re.fullmatch(r"[0-9]{1,4}", a.get(k, "")) and int(a[k]) < 96 for k in ("width", "height")):
                return
            src = a.get("data-src") or a.get("data-original") or a.get("data-lazy-src") or a.get("src", "")
            alt = (a.get("data-caption") or a.get("alt") or a.get("aria-label") or a.get("title", ""))[:320]
            priority = 0 if figure is not None else 2 if alt else 3
            srcset = a.get("data-srcset") or a.get("srcset", "")
            if 0 < len(srcset) <= 8192:
                options = []
                for part in srcset.split(",")[:16]:
                    match = re.fullmatch(r"(\S+)\s+([0-9]{3,4})w", part.strip())
                    if match and 320 <= int(match[2]) <= 2400:
                        options.append((int(match[2]), match[1]))
                if options:
                    self.items.append((priority, max(options)[1], alt, figure))
            self.items.append((priority, src, alt, figure))

    def handle_endtag(self, tag):
        if tag=="script":
            self.linked_data=False
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self.linked_data and self.stack and self.stack[-1][0]=="script":
            if 0 < len(data) <= 128000 and len(self.descriptions)<80:
                try:
                    pending=[json.loads(data)]
                except (ValueError,RecursionError):
                    return
                for _ in range(256):
                    if not pending or len(self.descriptions)>=80:
                        break
                    item=pending.pop()
                    if isinstance(item,list):
                        pending.extend(item[:80])
                    if not isinstance(item,dict):
                        continue
                    if item.get("@type") in ("ImageObject","https://schema.org/ImageObject"):
                        src=item.get("contentUrl") or item.get("url")
                        label=item.get("caption")
                        if isinstance(src,str) and isinstance(label,str) and 0<len(src)<=1536 and len(label)<=320:
                            self.descriptions.append((src,label))
                    pending.extend(item[k] for k in ("@graph","mainEntity","image","associatedMedia") if k in item)
            return
        if self.stack:
            _, hidden, figure, caption = self.stack[-1]
            if caption and not hidden and figure is not None and len(figure) < 20:
                figure.append(data[:320])

    def candidates(self, base):
        labels={}
        for src, label in self.descriptions:
            if re.search(r"[\\\s\ud800-\udfff]",src) or re.search(r"[\ud800-\udfff]",label):
                continue
            try:
                key=_address(urljoin(base,src))
            except ValueError:
                continue
            caption=scene_research._clean(label,320)
            if key and caption:
                labels.setdefault(key,set()).add(caption)
        for _, src, alt, notes in sorted(self.items, key=lambda x: x[0]):
            if not 1 <= len(src) <= 1536 or src != src.strip() or any(c in src for c in "\r\n\t\\"):
                continue
            try:
                url = _address(urljoin(base, src))
            except ValueError:
                continue
            if not url or url == base or re.search(r"(?i)\.(svg|gif|ico|pdf|mp4|avif)$", url):
                continue
            note = " ".join(notes or [])
            if not note.strip() and not alt.strip() and len(labels.get(url,()))==1:
                note=next(iter(labels[url]))
            if _DECORATION.search(unquote(url) + " " + alt + " " + note):
                continue
            yield url, scene_research._clean(note, 320) or scene_research._clean(alt, 320)


def _fetch(url, photo, allowed, deadline):
    """Резолвер и подключение разделены повторной проверкой разрешения в вызывающем потоке."""
    end = min(deadline, monotonic() + web_reader._TIMEOUT)
    parts = urlsplit(url)
    path = parts.path
    if parts.query:
        # Arbitrary article/asset query strings are prohibited. The two fixed
        # search routes receive only keywords projected by the owner-side job.
        if (photo or not url.startswith(index._ENGINES)
                or not re.fullmatch(r"(?:text|q)=(?:[a-zA-Z0-9\-]|%[0-9A-F]{2}){1,600}", parts.query)):
            return None
        path += "?" + parts.query
    ip = scene_research._call(web_reader._address, parts.hostname, allowed, end)
    if ip is None:
        return None

    def get(host):
        remaining = end - monotonic()
        if remaining <= 0:
            return None
        accepts = _FORMATS if photo else _HTML
        cap = _MAX_IMAGE if photo else web_reader._LIMIT
        with closing(web_reader._Pinned(host, ip, min(4, remaining))) as connection:
            connection.request("GET", path, headers={"User-Agent": "StreamXR-Roy/1.0",
                               "Accept-Encoding": "identity", "Accept": ", ".join(accepts)})
            with closing(connection.getresponse()) as response:
                kind = response.getheader("Content-Type", "")
                size = response.getheader("Content-Length")
                if (response.status != 200 or response.getheader("Content-Encoding", "identity") != "identity"
                        or kind.split(";")[0].strip().lower() not in accepts
                        or size is not None and not 0 < int(size) <= cap):
                    return None
                raw = response.read(cap + 1)
                if not raw or len(raw) > cap or size is not None and int(size) != len(raw):
                    return None
                return kind, raw

    return scene_research._call(get, parts.hostname, allowed, end)


def _images(url, response):
    kind, raw = response
    charset = re.search(r"""charset\s*=\s*['"]?([\w-]+)""", kind, re.I)
    encoding = charset[1].lower() if charset else "utf-8-sig"
    if encoding not in ("utf-8-sig", "utf-8", "utf8", "ascii", "windows-1251", "cp1251", "koi8-r"):
        return []
    try:
        html = raw.decode(encoding)
        if "\0" in html or web_reader._WALL.search(html[:1000]):
            return []
        parser = _Photos()
        parser.feed(html)
        parser.close()
        return list(parser.candidates(url))
    except (ValueError, AssertionError, RecursionError):
        return []


def _inspect(kind, raw):
    from PIL import Image

    fmt, ext = _FORMATS[kind.split(";")[0].lower().strip()]
    if ((fmt == "JPEG" and not raw.endswith(b"\xff\xd9"))
            or (fmt == "PNG" and not raw.endswith(b"IEND\xaeB\x60\x82"))
            or (fmt == "WEBP" and int.from_bytes(raw[4:8], "little") + 8 != len(raw))):
        return None
    try:
        with Image.open(BytesIO(raw), formats=[fmt]) as picture:
            w, h = picture.size
            if (picture.format != fmt or min(w, h) < 128 or max(w, h) > 8192
                    or w * h > 12_000_000 or getattr(picture, "n_frames", 1) != 1):
                return None
            picture.verify()
        with Image.open(BytesIO(raw), formats=[fmt]) as picture:
            picture.load()
        return ext, w, h
    except (ValueError, SyntaxError, OSError, Image.DecompressionBombError, OverflowError, EOFError):
        return None


def _store(directory, raw, digest, ext, allowed):
    research._permitted(allowed)
    path = directory / f"photo-{digest[:24]}.{ext}"
    try:
        with path.open("x+b") as output:
            output.write(raw)
            output.seek(0)
            if sha256(output.read(len(raw) + 1)).hexdigest() != digest:
                return None
    except FileExistsError:
        info = path.lstat()
        if (scene_research._linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_size != len(raw)):
            return None
        with path.open("rb") as saved:
            if not os.path.samestat(info, os.fstat(saved.fileno())) or saved.read(len(raw) + 1) != raw:
                return None
    return path.name


def collect(sources, allowed, out_dir, *, limit=4):
    """Сохранить оригиналы в уже созданный закрытый каталог шага. Подписи — недоверенные данные."""
    research._permitted(allowed)
    directory = Path(out_dir)
    if (type(limit) is not int or limit <= 0 or not directory.is_absolute()
            or directory.anchor.startswith(("\\\\", "//")) or ".." in directory.parts
            or any(scene_research._linked(p.lstat()) for p in (*reversed(directory.parents), directory))
            or not directory.is_dir()):
        raise ValueError("Недопустимый каталог или лимит фотографий")
    deadline = monotonic() + _SECONDS
    pages, urls, hashes, result = set(), set(), set(), []
    for row in sources[:15]:
        if len(pages) >= 6 or monotonic() >= deadline:
            break
        if (not isinstance(row, dict) or row.get("kind") not in ("page", "reference", "snippet", "title")
                or not isinstance(row.get("id"), str) or not re.fullmatch(r"S[1-9][0-9]?", row["id"])):
            continue
        page = _address(row.get("url"))
        if not page or page in pages:
            continue
        if row.get('kind')=='title':
            asset=_address(row.get('asset'))
            if (not asset or urlsplit(page).hostname!="commons.wikimedia.org"
                    or urlsplit(asset).hostname!="upload.wikimedia.org"):continue
            entries=[(asset,scene_research._clean(row.get('title'),180))]
        else:
            response = _fetch(page, False, allowed, deadline)
            if not response:continue
            entries=_images(page,response)
        pages.add(page)
        for url, caption in entries:
            if len(urls) >= 12 or monotonic() >= deadline:
                break
            if url in urls:
                continue
            urls.add(url)
            image = _fetch(url, True, allowed, deadline)
            if not image:
                continue
            kind, raw = image
            digest = sha256(raw).hexdigest()
            if digest in hashes:
                continue
            dimensions = _inspect(kind, raw)
            if not dimensions:
                continue
            ext, width, height = dimensions
            filename = _store(directory, raw, digest, ext, allowed)
            if not filename:
                continue
            hashes.add(digest)
            result.append(dict(id=f"P{len(result)+1}", source=row["id"], url=url, caption=caption,
                               filename=filename, sha256=digest, width=width, height=height))
            if len(result) >= min(limit, 8):
                break
        if len(result) >= min(limit, 8) or len(urls) >= 12:
            break
    research._permitted(allowed)
    return result

def archived(root, sources, allowed, out_dir, *, limit=4, have=(), screen=None):
    """Verified archived publication photos. A page title never becomes a photo caption."""
    from . import scene_library,scene_order
    if not 1<=limit<=8:raise ValueError("limit")
    root=scene_order.safe(Path(root))
    if root.name!="Референсы":raise ValueError("scope")
    directory=scene_order.safe(Path(out_dir))
    if not directory.is_relative_to(root.parent) or not directory.is_dir():raise ValueError("output")
    manifest=scene_library._read(scene_order.safe(root.parent/"Проверка"/"Сверка.json"),allowed)
    if not isinstance(manifest,dict) or not isinstance(manifest.get("files"),dict):return []
    known=manifest['files']
    existing={s["sha256"] for s in have}
    result=[]
    pages={s['url']:s['id'] for s in sources if s['kind'] in ('reference','page')}
    for n in range(100):
        doc=scene_library._read(root/f"{n:02d}.json",allowed)
        if not isinstance(doc,dict) or not isinstance(doc.get('images'),list):continue
        page=scene_research._url(doc.get("url"))
        if not page or page not in pages:continue
        for num,image in enumerate(doc["images"][:100]):
            if not isinstance(image,str) or not image:continue
            for mime,(_,suffix) in _FORMATS.items():
                filename=f"{n:02d}-{num:02d}.{suffix}"
                relative="Референсы/Фотографии/"+filename
                meta=known.get(relative)
                if not isinstance(meta,dict):continue
                research._permitted(allowed)
                path=scene_order.safe(root/"Фотографии"/filename)
                if not path.is_file() or path.stat().st_nlink!=1 or not 1<=path.stat().st_size<=_MAX_IMAGE:
                    continue
                with path.open("rb") as f:raw=f.read(_MAX_IMAGE+1)
                digest=sha256(raw).hexdigest()
                if digest!=meta.get("sha256") or digest in existing:continue
                info=_inspect(mime,raw)
                if not info:continue
                ext,w,h=info
                if screen and not screen(raw, digest, w, h):continue
                saved=_store(directory,raw,digest,ext,allowed)
                if not saved:continue
                existing.add(digest)
                result.append(dict(id=f"P{1+len(have)+len(result)}",source=pages[page],url=page,caption="",
                                   filename=saved,sha256=digest,width=w,height=h,archived=True))
                if len(result)>=limit:return result
    return result


def _fingerprint(raw):
    """Horizontal/vertical difference hash, independent of file metadata and resolution."""
    from PIL import Image, ImageOps, ImageStat
    with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as opened:
        image = ImageOps.exif_transpose(opened).convert("L")
        stat = ImageStat.Stat(image)
        if stat.stddev[0] < 5:
            return ""
        values = image.resize((9, 9), Image.Resampling.LANCZOS).tobytes()
        code = 0
        for y in range(8):
            for x in range(8):
                i = y * 9 + x
                code = (code << 2) | ((values[i] > values[i + 1]) << 1) | (values[i] > values[i + 9])
        return f"{code:032x}"


def _remember(known, base, records, allowed):
    """Reconstruct fingerprints once for legacy receipts that store only exact hashes."""
    from . import scene_order
    for rec in records:
        digest = rec["sha256"]
        if digest in known:
            continue
        code = rec.get("dhash", "")
        if not re.fullmatch("[a-f0-9]{32}", code):
            filename = rec["filename"]
            if not re.fullmatch(r"photo-[a-f0-9]{24}\.(?:png|webp|jpg)", filename):
                raise ValueError("invalid photograph")
            path = scene_order.safe(base / filename)
            research._permitted(allowed)
            if path.stat().st_nlink != 1 or not 1 <= path.stat().st_size <= _MAX_IMAGE:
                raise ValueError("invalid photograph")
            with path.open("rb") as f:
                raw = f.read(_MAX_IMAGE + 1)
            mime = next(m for m, (_, ext) in _FORMATS.items() if filename.endswith("." + ext))
            if sha256(raw).hexdigest() != digest or not _inspect(mime, raw):
                raise ValueError("changed photograph")
            code = _fingerprint(raw)
        known[digest] = code


def _previous(atlas, finished, target, allowed):
    """Block reusing a photo from a different object."""
    from . import scene_library, scene_order
    known = {}
    for row in finished:
        if row["id"] == target["id"] or row.get("photo_candidates") == 0:
            continue
        folder = row.get("folder", row["id"])
        if not re.fullmatch(r"part_\d{3,5}(?:_v\d{1,5})?", folder):
            raise ValueError("invalid study")
        base = scene_order.safe(Path(atlas) / folder)
        receipt = scene_library._read(scene_order.safe(base / "review.json"), allowed)
        if (not isinstance(receipt, dict) or receipt.get("object", {}).get("id") != row["id"]
                or receipt.get("hashes", {}).get("result.blend") != row["sha256"]):
            raise ValueError("wrong prior study")
        _remember(known, base, receipt.get("photos", []), allowed)
    return known


def _publication(row, response, target, captions=()):
    """A search result becomes a read article only after fetching the page itself."""
    try:
        info = web_reader._extract(response[1], response[0], row["url"])
    except (ValueError, AssertionError, RecursionError):
        return row
    if not info:
        return row
    title = scene_research._clean(info["title"], 180)
    body = scene_research._clean(info["text"], 12000)
    direct = [c for c in captions if c and index.score(target,c)]
    if not title or len(body) < 40 or not (direct or index.score(target, title + " " + body)):
        return row
    excerpt = body[:1600]
    if len(body) > 1600:
        # Overlap the windows and keep whole words. A window cut midway
        # through a designation must not turn, for example, X-120 into X-12.
        words = list(re.finditer(r"\S+", body))
        codes = index._units(index.subject(target["label"])) | index._units(index.subject(target.get("alias","")))
        best = (False, 0)
        previous = -96
        for i, word in enumerate(words):
            start = word.start()
            if start-previous < 96 or word.end()-start > 192:
                continue
            previous = start
            end = i
            while end+1 < len(words) and words[end+1].end()-start <= 192:
                end += 1
            window = body[start:words[end].end()]
            score = index.score(target, window)
            if not score:
                continue
            rank = (bool(codes & index._units(window)), score)
            if rank > best:
                # Put the evidence near the beginning for shorter downstream
                # digests. Keep one contiguous slice of the actual article.
                left = i
                while left and start-words[left-1].start() <= 48:
                    left -= 1
                offset = words[left].start()
                while end+1 < len(words) and words[end+1].end()-offset <= 1600:
                    end += 1
                candidate = body[offset:words[end].end()]
                if index.score(target, candidate):
                    best, excerpt = rank, candidate
                    if rank[0]:
                        break
    # Caption and article remain separate. Only a fetched article can have kind page.
    return dict(url=row["url"], title=title, excerpt=excerpt, kind="page",
                sha256=sha256(body.encode("utf-8")).hexdigest())


def _pool(sources, hits, target, site, allowed, deadline, check, *, articles=(), visited=None, stats=None):
    """Keep caption evidence separate from titles. Diversify origins and likely viewing directions."""
    candidates = {}
    pages = {}
    indexed = {}
    galleries = {}
    for item, image in hits:
        pages.setdefault(item["url"], item)
        indexed.setdefault(item["url"], []).append(image)
    for row in sources:
        context = row["title"] + " " + row["excerpt"]
        if not _address(row["url"]) or not index.site_matches(site, target, context):
            continue
        if not index.score(target, context):
            # A broad publication can still contain a directly captioned
            # picture in its gallery. Never retain generic images from it.
            if row["kind"] in ("page", "reference") and len(galleries) < 2:
                galleries[row["url"]] = row
            continue
        if row["kind"] in ("page", "reference", "snippet"):
            pages[row["url"]] = row
        elif row["kind"]=="title":
            galleries.setdefault(row["url"],row)
        if (row["kind"] == "title" and urlsplit(row["url"]).hostname == "commons.wikimedia.org"
                and (asset := _address(row.get("asset"))) and urlsplit(asset).hostname == "upload.wikimedia.org"):
            pages[row["url"]] = row
            indexed.setdefault(row["url"], []).append(asset)

    def add(row, image, caption, provenance):
        if not image or _DECORATION.search(unquote(image)) or _DECORATION.search(caption):
            return
        scope = "caption" if index.score(target, caption) else provenance
        priority = {"caption": 0, "index": 1, "page": 2}[scope]
        if image not in candidates or candidates[image][0] > priority:
            candidates[image] = (priority, row, image, caption, provenance, scope)

    all_pages = dict(pages)
    for row in sorted(articles,key=lambda r:-index.score(target,r["title"])):
        if _address(row["url"]):
            all_pages.setdefault(row["url"],row)
    for url, row in galleries.items():
        all_pages.setdefault(url, row)
    # The second pass often has the same first ten results. Give unseen
    # publications priority. Previous failures can be retried if budget remains.
    prior=set(visited or ())
    keys={url:sha256(url.encode("utf8")).hexdigest() for url in all_pages}
    ordered=sorted(all_pages.items(),key=lambda pair:(
        keys[pair[0]] in prior, pair[0] not in pages,-index.score(target,pair[1]["title"])))
    if stats is not None:
        stats.update(article_pool=len(ordered),article_attempts=0,article_retries=0,article_reads=0)
    for i, (url, row) in enumerate(ordered):
        # Reserve a separate budget for files even if origin pages are unavailable.
        if i < 10 and monotonic() < deadline:
            check()
            if visited is not None and keys[url] not in prior:
                visited.append(keys[url])
            if stats is not None:
                stats["article_attempts"]+=1
                stats["article_retries"]+=int(keys[url] in prior)
            response = _fetch(url, False, allowed, min(deadline, monotonic() + 4))
            if response:
                if stats is not None:
                    stats["article_reads"]+=1
                images = sorted(_images(url, response),key=lambda pair:-index.score(target,pair[1]))[:40]
                row = _publication(row, response, target, (c for _,c in images))
                for image, caption in images:
                    if url in pages or index.score(target, caption) or (
                            row["kind"]=="page" and index.score(target, row["title"]+" "+row["excerpt"])):
                        add(row, image, caption, "page")
        for image in indexed.get(url, ()):
            add(row, image, "", "index")
    hosts, views = {}, {}
    ranked = []
    for entry in sorted(candidates.values(), key=lambda item: item[0]):
        priority, row, _, caption, _, _ = entry
        host = urlsplit(row["url"]).hostname
        hint = index.view(caption + " " + row["title"])
        ranked.append(((priority, hosts.get(host, 0), views.get(hint, 0) if hint else 2), entry))
        hosts[host] = hosts.get(host, 0) + 1
        views[hint] = views.get(hint, 0) + 1
    return [entry for _, entry in sorted(ranked, key=lambda x: x[0])]


def discover(sources, allowed, out_dir, *, queries, target, refs, atlas, finished, limit=6, check=lambda: None,
             have=(), stats=None, visited=None):
    """Return unique, scoped candidates; extend the cited S-list only for retained hits."""
    from . import scene_order
    research._permitted(allowed)
    directory = scene_order.safe(Path(out_dir))
    project = scene_order.safe(Path(atlas))
    if (type(limit) is not int or not 1 <= limit <= 8 or not directory.is_dir()
            or directory.anchor.startswith(("\\\\", "//")) or not directory.is_relative_to(project.parent)
            or ".." in directory.parts or not project.is_dir()):
        raise ValueError("invalid study directory")
    if stats is None:
        stats = {}
    stats.update(already=len(have), query_count=0, responses=0, matched_assets=0, attempted_files=0,
                 duplicate_files=0, duplicate_views=0, new_photos=0, new_captions=0)
    if len(have) >= limit:
        return []
    remaining = limit - len(have)
    known = _previous(project, finished, target, allowed)
    _remember(known, directory, have, allowed)
    deadline = monotonic() + 55
    galleries={}
    hits = index.lookup(queries, target, allowed, deadline, check, stats=stats,galleries=galleries)
    stats["gallery_candidates"]=len(galleries)
    site = queries[0].split()[:2] if queries and isinstance(queries[0], str) else []
    pool = _pool(sources, hits, target, site, allowed, min(deadline - 22, monotonic() + 15), check,
                 articles=galleries.values(),visited=visited,stats=stats)
    result = []
    by_page = {s["url"]: s for s in sources}
    room = min(6, max(0, 18 - len(sources)))
    tried = {rec.get("url") for rec in have}

    def screen(raw, digest, width, height):
        if digest in known:
            stats["duplicate_files"] += 1
            return False
        if (min(width, height) < 180 or max(width, height) < 360
                or max(width, height) > 5 * min(width, height)):
            return False
        try:
            code = _fingerprint(raw)
        except (OSError, ValueError, TypeError, SyntaxError):
            return False
        if not code:
            return False
        if any((int(code, 16) ^ int(other, 16)).bit_count() <= 8 for other in known.values() if other):
            stats["duplicate_views"] += 1
            return False
        known[digest] = code
        return True

    stats["image_candidates"]=len(pool)
    stats["captioned_candidates"]=sum(entry[-1]=="caption" for entry in pool)
    stats["read_failures"]=stats["format_failures"]=0
    for _, row, url, caption, provenance, scope in pool:
        if len(result) >= remaining or monotonic() >= deadline or stats["attempted_files"] >= 20:
            break
        check()
        source = by_page.get(row["url"])
        if url in tried or (not source and not room):
            continue
        tried.add(url)
        stats["attempted_files"] += 1
        image = _fetch(url, True, allowed, min(deadline, monotonic() + 5))
        if not image:
            stats["read_failures"]+=1
            continue
        kind, raw = image
        digest = sha256(raw).hexdigest()
        dimensions = _inspect(kind, raw)
        if not dimensions:
            stats["format_failures"]+=1
            continue
        if not screen(raw, digest, *dimensions[1:]):
            continue
        ext, width, height = dimensions
        filename = _store(directory, raw, digest, ext, allowed)
        if not filename:
            continue
        if source is None:
            source = dict(row, id=f"S{len(sources) + 1}")
            by_page[row["url"]] = source
            sources.append(source)
            room -= 1
        elif row["kind"] == "page" and source["kind"] not in ("page", "reference"):
            source.update(row, id=source["id"])
        result.append(dict(id=f"P{len(have) + len(result) + 1}", source=source["id"], url=url,
                           caption=caption if scope == "caption" else "", filename=filename, sha256=digest,
                           width=width, height=height, dhash=known[digest], provenance=provenance, scope=scope))
    if len(result) < remaining and refs is not None:
        check()
        relevant = [s for s in sources if index.score(target, s["title"] + " " + s["excerpt"])
                    and index.site_matches(site, target, s["title"] + " " + s["excerpt"])]
        if relevant:
            cached = archived(refs, relevant, allowed, directory, limit=remaining-len(result),
                              have=[*have, *result], screen=screen)
            result.extend(dict(r, dhash=known[r["sha256"]], provenance="archive", scope="page") for r in cached)
    research._permitted(allowed)
    stats.update(new_photos=len(result), new_captions=sum(bool(row["caption"]) for row in result))
    return result
