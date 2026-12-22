from unittest import TestCase
from unittest.mock import patch, Mock

from streamxr.roy import service
from streamxr.roy.core import CoreError


class Login(TestCase):
    def test_waits_for_desktop_but_does_not_duplicate_a_receiver(self):
        delay=Mock()
        with patch.object(service,"snapshot",return_value=None), patch.object(service,"start_saved",side_effect=[CoreError("wait"),"one"]) as start:
            self.assertTrue(service.on_login(wait=delay,attempts=2))
            self.assertEqual(start.call_count,2)
            delay.assert_called_once_with(3)
        with patch.object(service,"snapshot",return_value={"kind":"linked"}), patch.object(service,"start_saved") as start:
            self.assertTrue(service.on_login(wait=delay))
            start.assert_not_called()

    def test_no_retry_if_saved_profile_is_unavailable(self):
        delay=Mock()
        with patch.object(service,"snapshot",return_value=None), patch.object(service,"start_saved",side_effect=OSError):
            self.assertFalse(service.on_login(wait=delay))
            delay.assert_not_called()
