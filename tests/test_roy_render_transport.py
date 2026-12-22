"""Delivery checks use a synthetic PNG and a mock Telegram connection only."""
from io import BytesIO
import json
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import transport


def image(w=1920, h=1080):
    return (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + w.to_bytes(4, 'big')
            + h.to_bytes(4, 'big') + b"\x00"*21 + b"IDAT" + b"\0\0\0\0IEND\xaeB\x60\x82")


class RenderTransport(TestCase):
    def setUp(self):
        self.conn = self.enterContext(patch.object(transport, 'HTTPSConnection')).return_value
        self.api = transport.Telegram("777:TEST_TOKEN")

    def send(self, **overrides):
        result = dict(chat={"id": -128, "type": "group"}, message_id=19,
                      photo=[dict(width=1280, height=720, file_id="a")], caption="Проверка")
        result["from"] = {"is_bot": True, "id": 777}
        result.update(overrides)
        response = BytesIO(json.dumps(dict(ok=True, result=result)).encode())
        response.status = 200
        self.conn.getresponse.return_value = response
        return self.api.send_render_photo(-128, image(), "Проверка")

    def test_scoped_post(self):
        self.assertEqual(self.send(), 19)
        self.conn.request.assert_called_once()
        method, url, data, headers = self.conn.request.call_args.args
        self.assertEqual((method, url), ("POST", "/bot777:TEST_TOKEN/sendPhoto"))
        self.assertIn(b'name="chat_id"\r\n\r\n-128\r\n', data)
        self.assertIn(b'filename="render.png"', data)
        self.assertIn(image(), data)
        self.assertEqual(headers["Content-Length"], str(len(data)))

    def test_no_retry_if_uncertain(self):
        for change in ({"photo": []}, {"caption": "wrong"}, {"message_id": True},
                       {"chat": {"id": -12, "type": "group"}}, {"from": {"is_bot": True, "id": 1}}):
            with self.assertRaises(transport.RenderDeliveryUnknown):
                self.send(**change)
        self.assertEqual(self.conn.request.call_count, 5)
        self.conn.request.side_effect = TimeoutError("777:TEST_TOKEN")
        with self.assertRaises(transport.RenderDeliveryUnknown) as caught:
            self.send()
        self.assertEqual(self.conn.request.call_count, 6)
        self.assertIsNone(caught.exception.__context__)

    def test_reject_unexpected_input_before_connect(self):
        for args in ((1, image(), "test"), (-128, b"PK", "test"), (-128, image(0), "test"),
                     (-128, image(10000), "test"), (-128, image(), "777:TEST_TOKEN")):
            with self.assertRaises(transport.TransportError):
                self.api.send_render_photo(*args)
        self.conn.request.assert_not_called()
