import unittest

from streamxr.memory.redact import clean, redact


class RedactTests(unittest.TestCase):
    def test_plain_text_unchanged(self):
        text = "версия 3.15.2, 84 токена, порт 11434, max_tokens: 1000, token_count = 500"
        self.assertEqual(redact(text), (text, 0))

    def test_empty_values(self):
        self.assertEqual(redact(""), ("", 0))
        self.assertEqual(redact(None), ("", 0))

    def test_bearer_header(self):
        out = clean("Authorization: Bearer abcdefghijklmnop1234567890")
        self.assertNotIn("abcdefghijklmnop", out)
        self.assertIn("Bearer", out)

    def test_base64_authorization_key(self):
        key = "ZGVhZGJlZWZkZWFkYmVlZmRlYWRiZWVmZGVhZGJlZWY1MjM0NTY3ODkwYWJjZGVmZ2hpams9PQ=="
        self.assertNotIn(key[:30], clean("мой ключ " + key))

    def test_password_in_json(self):
        out = clean('{"password": "hunter22", "max_tokens": 1000}')
        self.assertNotIn("hunter22", out)
        self.assertIn("1000", out)

    def test_russian_password(self):
        self.assertNotIn("qwerty123", clean("пароль: qwerty123"))

    def test_key_with_known_prefix(self):
        out = clean("api_key=sk-ABCDEFGHIJKLMNOPQRSTUV123 готово")
        self.assertNotIn("ABCDEFGHIJKLMNOP", out)
        self.assertTrue(out.endswith("готово"))

    def test_email(self):
        self.assertNotIn("ivan.petrov", clean("пишите на ivan.petrov@example.com"))

    def test_card_uses_luhn(self):
        self.assertIn("[карта скрыта]", clean("карта 4111 1111 1111 1111"))
        self.assertIn("1234 5678 9012 3456", clean("номер 1234 5678 9012 3456"))

    def test_phone(self):
        self.assertNotIn("916", clean("тел +7 (916) 123-45-67"))
        self.assertNotIn("495", clean("тел 8 495 123 45 67"))

    def test_windows_user_path(self):
        self.assertEqual(clean(r"файл C:\Users\Ivan\Docs\a.txt"), r"файл C:\Users\<user>\Docs\a.txt")

    def test_commit_hash_is_kept(self):
        text = "коммит 6d902e4a1b2c3d4e5f60718293a4b5c6d7e8f901"
        self.assertEqual(clean(text), text)

    def test_private_key_block(self):
        pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIabc\ndef\n-----END RSA PRIVATE KEY-----"
        out = clean("вот\n" + pem + "\nконец")
        self.assertNotIn("MIIabc", out)
        self.assertIn("конец", out)

    def test_idempotent_and_counts_only_real_changes(self):
        once, n1 = redact("token: abc12345 и mail a@b.ru")
        twice, n2 = redact(once)
        self.assertEqual(once, twice)
        self.assertEqual(n1, 2)
        self.assertEqual(n2, 0)


if __name__ == "__main__":
    unittest.main()
