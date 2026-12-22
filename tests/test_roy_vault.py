"""Проверки хранилища Роя подменяют Win32 и не обращаются к записям пользователя."""
import ctypes
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import vault


def example():
    return "123456789:" + "xY-0_" * 7


class VaultTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        replacement = patch.object(vault, "_api", return_value=self.api)
        self.factory = replacement.start()
        self.addCleanup(replacement.stop)

    def fake_read(self, data, target="StreamXR.Roy.Telegram.v1", size=None):
        def read(name, kind, flags, destination):
            self.assertEqual((name, kind, flags), ("StreamXR.Roy.Telegram.v1", 1, 0))
            self.blob = ctypes.create_string_buffer(data)
            self.row = vault._Credential(Type=1, TargetName=target, CredentialBlob=ctypes.addressof(self.blob),
                                         CredentialBlobSize=len(data) if size is None else size)
            ctypes.cast(destination, ctypes.POINTER(ctypes.POINTER(vault._Credential)))[0] = ctypes.pointer(self.row)
            return True

        self.api.CredReadW.side_effect = read

    def test_strips_outer_space_and_rejects_malformed_input_before_storage(self):
        self.assertTrue(vault.validate_token("\t" + example() + "\n") == example())
        for data in [None, "", 42, "short:abc", "5:" + "x" * 19, "5:" + "x" * 129,
                     "①:" + "x" * 32, example() + "/", example() + "\0", example() + "\nextra"]:
            with self.assertRaises(ValueError) as caught:
                vault.save_token(data)
            self.assertNotIn(example(), str(caught.exception))
        self.factory.assert_not_called()

    def test_write_only_uses_roy_local_generic_credential(self):
        def write(pointer, flags):
            row = ctypes.cast(pointer, ctypes.POINTER(vault._Credential)).contents
            self.assertEqual((row.TargetName, row.Type, row.Persist, flags),
                             ("StreamXR.Roy.Telegram.v1", 1, 2, 0))
            self.assertTrue(ctypes.string_at(row.CredentialBlob, row.CredentialBlobSize) == example().encode())
            return True

        self.api.CredWriteW.side_effect = write
        vault.save_token(" " + example() + " ")
        self.api.CredWriteW.assert_called_once()
        self.api.CredReadW.assert_not_called()

    def test_read_validates_and_releases_native_buffer(self):
        self.fake_read(example().encode())
        self.assertTrue(vault.load_token() == example())
        self.assertEqual(self.blob.raw.strip(b"\0"), b"")
        self.assertTrue(vault.has_token())
        self.assertEqual(self.api.CredFree.call_count, 2)

    def test_invalid_or_unrelated_rows_do_not_count_as_configured(self):
        for data, target, size in [
            (b"\xff" * 32, vault._TARGET, None),
            (b"!" * 32, vault._TARGET, None),
            (example().encode(), "other", None),
            (b"x", vault._TARGET, 65535),
        ]:
            self.fake_read(data, target, size)
            self.assertFalse(vault.has_token())
        self.assertEqual(self.api.CredFree.call_count, 4)

    def test_storage_errors_do_not_include_input_or_native_messages(self):
        self.api.CredReadW.return_value = False
        self.api.CredWriteW.return_value = False
        self.assertFalse(vault.has_token())
        self.api.CredFree.assert_not_called()
        for failure in (None, OSError(example())):
            self.api.CredReadW.side_effect = self.api.CredWriteW.side_effect = failure
            for operation in (vault.load_token, lambda: vault.save_token(example())):
                with self.assertRaises(OSError) as caught:
                    operation()
                self.assertNotIn(example(), str(caught.exception))


class ExclusiveRunTests(unittest.TestCase):
    def test_competing_runner_fails_and_lock_is_reusable(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "roy" / "worker.lock"
            with vault.exclusive_run(path):
                with self.assertRaises(OSError):
                    with vault.exclusive_run(path):
                        self.fail("Получена вторая блокировка")
            with vault.exclusive_run(path):
                self.assertTrue(path.is_file())
            self.assertEqual(path.read_bytes(), b"")

    def test_error_inside_worker_releases_lock_and_remains_visible(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "worker.lock"
            with self.assertRaisesRegex(OSError, "ошибка работника"):
                with vault.exclusive_run(path):
                    raise OSError("ошибка работника")
            with vault.exclusive_run(path):
                self.assertTrue(path.is_file())


if __name__ == "__main__":
    unittest.main()
