"""Только подменённый HTTPSConnection и синтетический ZIP в памяти."""
from email import policy
from email.parser import BytesParser
from io import BytesIO
import json
import traceback
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from streamxr.roy import transport


CHAT = -100900
NAME = "Roy-0.55.6-ae93a85.zip"
CAPTION = "@R2D2_V20_bot, проверь с Аксиомой.\nТестовая версия."
KEY = "777:TEST_TOKEN"
ARCHIVE = BytesIO()
with ZipFile(ARCHIVE,"w") as archive:
    archive.writestr("review.txt", "Синтетическая проверка")
DATA = ARCHIVE.getvalue()
RESULT = {"chat":{"id":CHAT,"type":"supergroup"}, "message_id":51,
          "document":{"file_name":NAME,"file_size":len(DATA)}}


class ReviewTransport(TestCase):
    def setUp(self):
        self.factory = self.enterContext(patch.object(transport,"HTTPSConnection"))
        self.conn = self.factory.return_value
        self.bot = transport.Telegram(KEY)

    def prepare(self, result=RESULT, status=200):
        raw = result if isinstance(result,bytes) else json.dumps({"ok":True,"result":result}).encode()
        response = BytesIO(raw)
        response.status = status
        self.conn.getresponse.return_value = response

    def send(self, **kw):
        return self.bot.send_review_document(CHAT, NAME, DATA, CAPTION, **kw)

    def test_one_multipart_post_to_original_group(self):
        self.prepare({**RESULT, "reply_to_message":{"message_id":37,"chat":{"id":CHAT}}})
        self.assertEqual(self.send(reply_to=37),51)
        self.factory.assert_called_once_with("api.telegram.org",timeout=40,context=self.bot._tls)
        self.conn.request.assert_called_once()
        self.conn.set_debuglevel.assert_called_once_with(0)
        self.conn.close.assert_called_once()
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual((method,path),("POST",f"/bot{KEY}/sendDocument"))
        self.assertEqual(int(headers["Content-Length"]),len(body))
        raw = ("Content-Type: "+headers["Content-Type"]+"\r\n\r\n").encode()+body
        parts = list(BytesParser(policy=policy.default).parsebytes(raw).iter_parts())
        self.assertEqual(len(parts),4)
        values = {part.get_param("name",header="Content-Disposition"):part.get_payload(decode=True)
                  for part in parts}
        self.assertEqual(values["chat_id"],str(CHAT).encode())
        self.assertEqual(values["document"],DATA)
        self.assertEqual(values["caption"].decode(),CAPTION)
        self.assertEqual(json.loads(values["reply_parameters"]),
                         {"message_id":37,"allow_sending_without_reply":False})
        self.assertEqual(parts[-1].get_filename(),NAME)
        self.assertEqual(parts[-1].get_content_type(),"application/zip")
        self.assertNotIn(KEY.encode(),body)

    def test_plain_group_and_optional_telegram_reply_metadata(self):
        self.prepare({**RESULT,"chat":{"id":CHAT,"type":"group"}})
        self.assertEqual(self.send(reply_to=37),51)
        self.prepare()
        self.assertEqual(self.send(),51)
        payload = self.conn.request.call_args.args[2]
        for field in (b"protect_content",b"reply_parameters",b"parse_mode"):
            self.assertNotIn(field,payload)

    def test_input_rejection_happens_before_connection(self):
        for key,bad in (("chat_id",[0,True,10,"-55",-(2**52)]),
                        ("filename",["../"+NAME,NAME+"\r\nX",NAME+'"',NAME+".exe",NAME.replace("ae93a85","a")]),
                        ("caption",["\x00",KEY,"abc\r\nX","😀"*513]),
                        ("data",[b"plain",bytearray(DATA),b"PK\x03\x04"+b"x"*18_000_000]),
                        ("reply_to",[True,0,-1,"1",2**31])):
            for value in bad:
                args = dict(chat_id=CHAT,filename=NAME,data=DATA,caption=CAPTION)
                args[key]=value
                with self.assertRaises(transport.TransportError) as err:
                    self.bot.send_review_document(**args)
                self.assertEqual(err.exception.code,400)
        self.factory.assert_not_called()

    def test_mismatched_destination_or_receipt_is_unknown(self):
        for fields in ({"chat":{"id":CHAT,"type":"channel"}}, {"chat":{"id":CHAT,"type":"private"}},
                       {"chat":{"id":CHAT-1,"type":"group"}},{"message_id":True},{"message_id":0},
                       {"document":{"file_name":"other.zip","file_size":len(DATA)}},
                       {"document":{"file_name":NAME,"file_size":len(DATA)+1}},
                       {"reply_to_message":{"message_id":38}},
                       {"reply_to_message":{"message_id":37,"chat":{"id":CHAT-1}}}):
            self.prepare({**RESULT,**fields})
            with self.assertRaises(transport.ReviewDeliveryUnknown):
                self.send(reply_to=37)
            self.conn.request.assert_called_once()
            self.conn.request.reset_mock()

    def test_no_retry_or_diagnostics_after_ambiguous_response(self):
        for status,body in ((200,b'{"ok":false,"error_code":400}'),(200,b'{"ok":true,"ok":true}'),
                            (200,b"x"*70000),(204,b""),(302,b"redirect"),(500,b"error")):
            self.prepare(body,status)
            with self.assertRaises(transport.ReviewDeliveryUnknown) as err:
                self.send()
            self.assertEqual(err.exception.retry_after,0)
            self.conn.request.assert_called_once()
            self.conn.request.reset_mock()
        self.prepare(b"rejected",403)
        with self.assertRaises(transport.TransportError) as err:
            self.send()
        self.assertEqual(err.exception.code,403)
        self.conn.request.assert_called_once()

    def test_timeout_redaction(self):
        self.conn.request.side_effect=TimeoutError(KEY+CAPTION+NAME)
        try:
            self.send()
        except transport.ReviewDeliveryUnknown as err:
            self.assertIsNone(err.__context__)
            rendered=traceback.format_exc()
            for item in (KEY,CAPTION,NAME):
                self.assertNotIn(item,rendered)
        else:
            self.fail("Ожидался неопределённый результат")
        self.conn.request.assert_called_once()
