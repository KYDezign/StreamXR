"""Шесть ортографических видов одной части без базовой сцены.

blender -b --factory-startup --disable-autoexec --python-exit-code 17
        --python <scene_views.py> -- <folder>

Вход — <folder>/scene.json в формате scene_renderer с одной записью parts.
Выход в том же каталоге — шесть PNG 1920×1080 и result.blend.
"""

import importlib.util
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory


SIDES = {"left": (-1, 0, 0), "right": (1, 0, 0), "front": (0, -1, 0), "back": (0, 1, 0)}
OUTPUTS = tuple(name + ".png" for name in ("overview", "top", *SIDES)) + ("result.blend",)


def _renderer():
    # Загружаем из каталога платформы, исключая импорт одноимённого файла из задания.
    script = Path(__file__).resolve().with_name("scene_renderer.py")
    spec = importlib.util.spec_from_file_location("_roy_views_renderer", script)
    renderer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(renderer)
    # Отдельный экземпляр модуля сохраняет стандартную пару камер в основном режиме.
    renderer.VIEWS.update(SIDES)
    return renderer


def _prepare(folder, renderer):
    source = folder / "scene.json"
    if source.is_symlink() or not source.is_file() or source.resolve() != source:
        raise ValueError("Нужен локальный файл scene.json")
    for name in OUTPUTS:
        destination = folder / name
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(name)
    parts = renderer._parts(folder)
    if len(parts) != 1:
        raise ValueError("Для отдельных ракурсов нужна одна часть")
    return parts


def main():
    import bpy

    separator = sys.argv.index("--")
    flags = sys.argv[:separator]
    if (not bpy.app.background or bpy.data.filepath or "--disable-autoexec" not in flags
            or "--enable-autoexec" in flags or "-y" in flags):
        raise RuntimeError("Нужен фоновый Blender без открытой базы и автозапуска сценариев")
    folder_name, = sys.argv[separator+1:]
    folder = Path(folder_name).resolve(strict=True)
    renderer = _renderer()
    parts = _prepare(folder, renderer)
    # Blender пишет только во временную папку. Все результаты создаём без перезаписи.
    with TemporaryDirectory(prefix=".roy-views-", dir=folder) as temp:
        staging = Path(temp)
        renderer._build(bpy, staging, None, parts)
        for name in OUTPUTS:
            with (staging / name).open("rb") as src, (folder / name).open("xb") as dst:
                shutil.copyfileobj(src, dst)


if __name__ == "__main__":
    main()
