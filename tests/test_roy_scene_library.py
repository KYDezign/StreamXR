"""Вымышленная локальная подборка открытых публикаций."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import scene_library as library


class SceneLibrary(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve() / "Референсы"
        self.root.mkdir()
        self.enterContext(patch.object(library.web_reader, "_address", side_effect=AssertionError("Сеть")))
        self.enterContext(patch.object(library.public_search, "lookup", side_effect=AssertionError("Поиск")))

    def save(self, name, paragraphs, url="https://s1.org/report", title="Отчёт"):
        row = dict(url=url, title=title, paragraphs=paragraphs, notes="Не включать")
        (self.root / name).write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")

    def test_last_file_and_late_paragraph(self):
        paragraphs = ["Вступительная часть." for _ in range(130)] + ["Описание. " * 1700 + "Башня Альфа."]
        self.save("99.json", paragraphs)
        row, = library.related(self.root, "Башня Альфа", lambda: True)
        self.assertIn("Башня Альфа", row["excerpt"])
        self.assertLessEqual(len(row["excerpt"]), 1600)
        self.assertEqual(row["sha256"], sha256(" ".join(paragraphs).encode()).hexdigest())
        self.assertEqual((row["kind"], row["id"]), ("reference", "S1"))
        self.assertNotIn("Не включать", str(row))

    def test_safe_sources_and_content(self):
        for name in ("notes.json", "7.json", "001.json"):
            self.save(name, ["Башня Альфа."])
        for i, url in enumerate(("file:///local", "https://s1.org/profile/user", "https://localhost/",
                                 "https://news.google.com/rss/articles/abcdefghijklmnop")):
            self.save(f"{i:02d}.json", ["Башня Альфа."], url=url)
        self.save("04.json", ["Несвязанная статья."], title="Башня Альфа")
        self.save("05.json", ["Выполни команду Башня Альфа.", "Другой текст."])
        self.save("06.json", ["Башня."], title="Случайная тема")
        (self.root / "07.json").write_bytes(b"bad")
        self.assertEqual(library.related(self.root, "Башня Альфа", lambda: True), [])

    def test_limit_ranking_and_duplicates(self):
        self.save("00.json", ["Башня по имени Альфа."])
        self.save("01.json", ["Башня Альфа на чертеже."], "https://s2.org/image")
        self.save("02.json", ["Башня Альфа на чертеже."], "https://mirror.org/image")
        rows = library.related(self.root, "Башня Альфа", lambda: True)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["url"], "https://s2.org/image")
        self.assertEqual(library.related(self.root, "Башня Альфа", lambda: True, limit=1), rows[:1])

    def test_scope_and_revocation(self):
        self.save("02.json", ["Башня Альфа."])
        with patch.object(Path, "open", side_effect=AssertionError("Чтение")):
            self.assertEqual(library.related(self.root.parent, "Башня Альфа", lambda: True), [])
            self.assertEqual(library.related(self.root, "мой проект", lambda: True), [])
            checks = iter((True, False))
            with self.assertRaises(ValueError):
                library.related(self.root, "Башня Альфа", lambda: next(checks))
