"""Проверка локальных компонентов Роя. Только явный --install разрешает загрузку.

python -B scripts/roy_media_install.py [--check]
python -B scripts/roy_media_install.py --install

Назначение относительно проекта — work/roy-media. Архивы необязательны после
извлечения. Существующий файл с другой суммой никогда не заменяется.
"""
import argparse
import hashlib
from http.client import HTTPException
import os
from pathlib import Path
import stat
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from zipfile import BadZipFile, ZipFile


_ROOT = Path(__file__).resolve().parents[1]
_DOWNLOADS = {
    "pypdf.whl": (
        "https://files.pythonhosted.org/packages/22/9e/d1dfa9f3fe72390050fff365c34137aab93f9d46771046fdd33ba0281ada/pypdf-7.4.2-py3-none-any.whl",
        "50c057d2928b337757944aff50d9da4f72666381f9f94f3684f490f1380bd3f7"),
    "ggml-base.bin": (
        "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin",
        "60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe"),
    "ffmpeg.zip": (
        "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip",
        "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"),
    "whisper.zip": (
        "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip",
        "ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b"),
}
_MEMBERS = {
    "ffmpeg.zip": {
        "ffmpeg-9.1-essentials_build/bin/ffmpeg.exe": "ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07",
        "ffmpeg-9.1-essentials_build/bin/ffprobe.exe": "df0199f606faa88e9ad192732a7c3987acfb647663534c297772e17730611a08",
        "ffmpeg-9.1-essentials_build/LICENSE": "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903",
    },
    "whisper.zip": {
        "Release/ggml-base.dll": "8d39c07aa87336605b9f635a620dca54717a05ee469a0a8360a98548c13f79f0",
        "Release/ggml-cpu-alderlake.dll": "ad8f82b0844638d32ae3430164253c2959c6ced3df91dfe537bf4a4659a78192",
        "Release/ggml-cpu-cannonlake.dll": "ee77279108cabd969f343d59e1b276cd4865e253fd9a95ff2964a3ffc8deb1e1",
        "Release/ggml-cpu-cascadelake.dll": "5fc36128c3fd4bdd9695a15a6fb107f0ddae8dfdfff5ebeb2c164cb86fab6c44",
        "Release/ggml-cpu-haswell.dll": "4f73242546d21ac9d969d7f0b65b59425b6735f200a282217e4bcdb1241b7412",
        "Release/ggml-cpu-icelake.dll": "0c81fb0c1eb667d16704db6769746452204765948e0acccf5a4ac0c24d48de87",
        "Release/ggml-cpu-sandybridge.dll": "7359322839c10611644a5f4905ae2bf94727f0d75199f7952c0156bbc07428a4",
        "Release/ggml-cpu-skylakex.dll": "1677c24c9dfc47e78af1a23151c39d7275198bc6195c6d3c6b303ab845527d48",
        "Release/ggml-cpu-sse42.dll": "12750ca1f363f89aac65897eec07e263f529fd4935d0ee12922663c7904b95e2",
        "Release/ggml-cpu-x64.dll": "c693e520294a5c4c664676d32a5adbd4dd4afc737abd7f722299833d46807ad1",
        "Release/ggml.dll": "854b3c776bf7b5dfe12dc64206a81fece241582d49adff87346b934e1f006361",
        "Release/llama.dll": "17b4ba358feaf56560c89842ad8466af79bd34101e2e5e66d0dac069f4b648c2",
        "Release/parakeet.dll": "b6eee996231ea539416e252b84504930231d3dcf7a86df5d89e1ed25b3fd4dfa",
        "Release/SDL2.dll": "de23db1694a3c7a4a735e7ecd3d214b2023cc2267922c6c35d30c7fc7370d677",
        "Release/whisper-cli.exe": "5d6dfed3346283b7deda6059540903c9fcffb438bdb9691dbbef8703215e74ab",
        "Release/whisper.dll": "9b97c86cc0980bf630c673916b2ab7a3f8f591bc8ed59361210d21d111b61e79",
    },
}
_MAX_FILE = 200 * 1024 * 1024


class _Problem(Exception):
    """Только локальные диагностические сообщения, без адресов временных загрузок."""


def _allowed(url):
    p = urlsplit(url)
    host = p.hostname or ""
    return (p.scheme == "https" and p.username is None and p.port in (None, 443)
            and (host in {"files.pythonhosted.org", "huggingface.co", "github.com"}
                 or host.endswith((".huggingface.co", ".hf.co", ".githubusercontent.com"))))


class _Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed(newurl):
            raise _Problem("Недопустимый адрес перенаправления.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url):
    if not _allowed(url):
        raise _Problem("Недопустимый адрес загрузки.")
    opener = build_opener(ProxyHandler({}), _Redirect())
    return opener.open(Request(url, headers={"User-Agent":"StreamXR-Roy/1.0", "Accept-Encoding":"identity"}),
                       timeout=60)


def _digest(source, output=None):
    size, digest = 0, hashlib.sha256()
    while chunk := source.read(1024 * 1024):
        size += len(chunk)
        if size > _MAX_FILE:
            raise _Problem("Превышен допустимый размер файла.")
        digest.update(chunk)
        if output is not None:
            output.write(chunk)
    return digest.hexdigest()


def _save(source, target, expected):
    with target.open("xb") as f:
        actual = _digest(source, f)
    if actual != expected:
        raise _Problem(f"SHA-256 не совпадает для {target.name}.")


def _checked_names(archive):
    seen = set()
    for part in archive.infolist():
        name = part.filename
        segments = name.removesuffix("/").split("/")
        if (part.orig_filename != name or "\\" in name or ":" in name or "\x00" in name
                or any(not item or item.endswith((" ", ".")) for item in segments)
                or name.casefold() in seen or stat.S_ISLNK(part.external_attr >> 16)
                or part.flag_bits & 1 or part.file_size > _MAX_FILE):
            raise _Problem("Недопустимая запись в архиве.")
        seen.add(name.casefold())


def _exists(path, *, directory=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if ((getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            or not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)):
        raise _Problem(f"Ссылка или неподходящий тип файла {path.name}.")
    return True


def _folder(create=False):
    path = _ROOT
    if create:
        for key in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
            system = os.environ.get(key)
            if system and path.is_relative_to(Path(system).resolve()):
                raise _Problem("Выберите копию проекта вне системного каталога.")
    for name in ("work", "roy-media"):
        path = path / name
        if not _exists(path, directory=True) and create:
            path.mkdir()
    return path


def _missing(folder):
    pins = {name: digest for name, (_, digest) in _DOWNLOADS.items()}
    for members in _MEMBERS.values():
        pins.update({Path(member).name: digest for member, digest in members.items()})
    missing = set()
    for name, expected in pins.items():
        path = folder / name
        if not _exists(path):
            if name not in _MEMBERS:
                missing.add(name)
            continue
        with path.open("rb") as f:
            if _digest(f) != expected:
                raise _Problem(f"SHA-256 не совпадает для {name}. Файл оставлен без изменений.")
        if path.suffix in (".zip", ".whl"):
            with ZipFile(path) as archive:
                _checked_names(archive)
    return missing


def _install(missing):
    folder = _folder(create=True)
    with tempfile.TemporaryDirectory(dir=folder, prefix=".roy-stage-") as temp:
        stage = Path(temp)
        for name, (url, digest) in _DOWNLOADS.items():
            members = _MEMBERS.get(name, {})
            needed = {src: expected for src, expected in members.items() if Path(src).name in missing}
            if name not in missing and not needed:
                continue
            path = folder / name
            if not _exists(path):
                path = stage / name
                with _download(url) as response:
                    if response.status != 200:
                        raise _Problem(f"Не удалось загрузить {name}.")
                    _save(response, path, digest)
            if members or name.endswith(".whl"):
                with ZipFile(path) as archive:
                    _checked_names(archive)
                    # Имя назначения только из списка разрешённых файлов, никогда из каталога ZIP.
                    for source, expected in needed.items():
                        with archive.open(source) as entry:
                            _save(entry, stage / Path(source).name, expected)
        # Публикуем только после проверки всего комплекта. Создание жёсткой ссылки
        # атомарно отклонит совпадение имён, даже если другой процесс успел первым.
        if _folder() != folder:
            raise _Problem("Изменилась папка назначения.")
        for path in stage.iterdir():
            os.link(path, folder / path.name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="проверить локальные файлы без сети")
    mode.add_argument("--install", action="store_true", help="добавить недостающие проверенные компоненты")
    args = parser.parse_args(argv)
    try:
        missing = _missing(_folder())
        if args.install and missing:
            _install(missing)
            missing = _missing(_folder())
        if missing:
            print("Отсутствуют " + ", ".join(sorted(missing)))
            return 1
        print("Все компоненты Роя прошли проверку SHA-256.")
        return 0
    except _Problem as exc:
        print(str(exc))
    except (HTTPException, OSError, ValueError, KeyError, BadZipFile, RuntimeError):
        print("Не удалось проверить компоненты Роя. Проверьте доступность файлов и источников.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
