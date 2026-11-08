import os
import shutil
import tempfile
import unittest


class IsolatedAppData(unittest.TestCase):
    """Каждый тест работает в своей пустой папке данных приложения."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="streamxr_test_")
        self._old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self._tmp
        self.addCleanup(self._restore)

    def _restore(self):
        if self._old is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self._old
        shutil.rmtree(self._tmp, ignore_errors=True)
