"""Проверки действующего дочернего процесса на синтетических локальных файлах."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from streamxr.roy import file_worker as worker
from tests.test_roy_recordings import wav


def _pdf():
    commands = b"BT /F1 14 Tf 10 40 Td (Synthetic PDF 427) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 100] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(commands) + commands + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    data = b"%PDF-1.4\n"
    entries = b"0000000000 65535 f \n"
    for i, obj in enumerate(objects, 1):
        entries += b"%010d 00000 n \n" % len(data)
        data += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    return (data + b"xref\n0 6\n" + entries + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"
            + str(len(data)).encode() + b"\n%%EOF\n")


class FileWorkerTests(unittest.TestCase):
    def test_isolated_python_receives_bytes_only_on_stdin_and_cleans_up(self):
        marker = "Номер опыта 427"
        with patch.dict(os.environ, {"ROY_TEST_PRIVATE": "not-in-child"}), \
                patch.object(subprocess, "Popen", wraps=subprocess.Popen) as launch:
            result = worker.parse(marker.encode(), ".TXT")
        self.assertEqual(result, {"text": marker})
        launch.assert_called_once()
        args, kwargs = launch.call_args
        self.assertEqual(args[0][:3], [sys.executable, "-I", "-B"])
        self.assertNotIn(marker, str(args))
        self.assertNotIn("ROY_TEST_PRIVATE", kwargs["env"])
        self.assertNotIn("PATH", kwargs["env"])
        self.assertEqual(kwargs["stdin"], subprocess.PIPE)
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertFalse(Path(kwargs["cwd"]).exists())
        if os.name == "nt":
            self.assertTrue(kwargs["creationflags"] & subprocess.CREATE_NO_WINDOW)

    def test_document_extraction_and_errors_never_return_internal_data(self):
        buf = io.BytesIO()
        with ZipFile(buf, "w") as archive:
            archive.writestr("word/document.xml", "<document><body><p><r><t>Тест 427</t></r></p></body></document>")
        self.assertIn("Тест 427", worker.parse(buf.getvalue(), ".docx")["text"])
        for data, suffix in ((b"not an archive private", ".xlsx"), (b"password=private", ".txt"),
                             (b"%PDF-1.4 private", ".pdf")):
            with self.assertRaises(ValueError) as err:
                worker.parse(data, suffix)
            self.assertNotIn("private", str(err.exception))

    @unittest.skipUnless(worker._WHEEL.is_file(), "Нужен локальный комплект pypdf.")
    def test_pdf_from_bundled_wheel_without_site_packages(self):
        self.assertIn("Synthetic PDF 427", worker.parse(_pdf(), ".pdf")["text"])

    def test_invalid_input_rejected_before_launch(self):
        with patch.object(subprocess, "Popen") as launch:
            for data, suffix in ((b"", ".txt"), (b"a", "../../x.txt"), (b"a", ".exe"),
                                 (b"a", ".txt\n.mp3"), (bytes(worker.MAX_BYTES + 1), ".wav"), (None, ".txt")):
                with self.assertRaises(ValueError):
                    worker.parse(data, suffix)
            launch.assert_not_called()

    def test_invalid_worker_result_is_not_passed_on(self):
        recording = {"duration": 1.0, "frames": [], "truncated": False, "transcript": "тест"}
        for raw, suffix in ((b'{"text":"a","text":"b"}', ".txt"), (b"failure", ".pdf"),
                            (b'{"text":"x","extra":false}', ".docx"), (b" " * 330000, ".md"),
                            (json.dumps({**recording, "duration": float("nan")}).encode(), ".wav"),
                            (json.dumps({**recording, "frames": [[0, "not jpeg"]]}).encode(), ".mp4")):
            with patch.object(worker, "_exchange", return_value=raw), self.assertRaises(ValueError):
                worker.parse(b"data", suffix)

    def test_timeout_removes_temporary_workspace(self):
        with patch.object(worker, "_limits", return_value=(0.001, 512 * 1024**2, 320000)), \
                patch.object(subprocess, "Popen", wraps=subprocess.Popen) as launch:
            with self.assertRaises(ValueError):
                worker.parse(b"example", ".txt")
        self.assertFalse(Path(launch.call_args.kwargs["cwd"]).exists())

    @unittest.skipUnless(os.name == "nt", "Ограничение памяти Windows.")
    def test_no_data_sent_if_job_assignment_fails(self):
        with patch.object(worker, "_windows_job", side_effect=OSError("internal")), self.assertRaises(ValueError):
            worker.parse(b"example", ".txt")

    @unittest.skipUnless(all((worker.recordings._TOOLS / name).is_file()
                             for name in ("ffmpeg.exe", "ffprobe.exe")), "Нужен локальный комплект FFmpeg.")
    def test_audio_and_video_round_trip(self):
        audio = worker.parse(wav(), ".wav")
        self.assertEqual(audio, {"duration": 1.0, "transcript": "", "frames": [], "truncated": False})
        movie = subprocess.check_output(
            [worker.recordings._tool("ffmpeg.exe"), "-nostdin", "-v", "error", "-f", "lavfi",
             "-i", "testsrc2=size=480x320:rate=15", "-t", "3", "-c:v", "mpeg4",
             "-movflags", "frag_keyframe+empty_moov", "-f", "mp4", "pipe:1"],
            stderr=subprocess.DEVNULL, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        video = worker.parse(movie, ".mp4")
        self.assertEqual(len(video["frames"]), 4)
        for pair in video["frames"]:
            self.assertIsInstance(pair, tuple)
            self.assertTrue(pair[1].startswith(b"\xff\xd8\xff"))
