"""Синтетические записи и подмена локальных программ обработки медиа."""
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
import wave

from streamxr.roy import recordings as media


def wav():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        stream.writeframes(bytes(32000))
    return buf.getvalue()


VIDEO = {"index": 0, "codec_type": "video", "width": 640, "height": 360}
AUDIO = {"index": 1, "codec_type": "audio", "channels": 2, "sample_rate": "44100"}
MOV = b"\0\0\0\x14ftypisom" + bytes(8)
JPEG = b"\xff\xd8\xff" + bytes(64) + b"\xff\xd9"


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.meta = {"format": {"duration": "360"}, "streams": [VIDEO, AUDIO]}
        self.folders = set()
        self.enterContext(patch.object(media, "_tool", side_effect=lambda name: name))
        self.run = self.enterContext(patch.object(media, "_run", side_effect=self.local))

    def tearDown(self):
        self.assertFalse(any(folder.exists() for folder in self.folders))

    def local(self, folder, exe, args, deadline, timeout, limit):
        self.folders.add(folder)
        self.assertTrue((folder / "input.bin").is_file())
        self.assertLessEqual(timeout, 180)
        self.assertLessEqual(deadline - time.monotonic(), 180)
        if exe == "whisper-cli.exe":
            with wave.open(str(folder / "speech.wav"), "rb") as stream:
                self.assertEqual(stream.getparams()[:3], (1, 2, 16000))
            self.assertIn("-ng", args)
            # Suppressing timestamps forces one segment even in the SRT file.
            self.assertNotIn("-nt", args)
            self.assertIn("-osrt", args)
            self.assertEqual(args[args.index("-of")+1],"speech")
            return "  Первый фрагмент.\nВторой фрагмент.\x00".encode()
        self.assertEqual(args[args.index("-protocol_whitelist")+1], "fd")
        self.assertEqual(args[args.index("-i")+1], "fd:")
        self.assertLess(args.index("-f"), args.index("-i"))
        self.assertNotIn("file", args)
        if exe == "ffprobe.exe":
            if "csv=p=0" in args:
                return b"0.000,0.5\n9.200,0.8\n"
            return json.dumps(self.meta).encode()
        self.assertEqual(exe, "ffmpeg.exe")
        self.assertEqual(args[-1], "pipe:1")
        if "-vn" in args:
            self.assertEqual(args[args.index("-t")+1], "300")
            self.assertEqual(limit, 9600000)
            return b"\x01\x04" * 16000
        self.assertEqual(args[args.index("-frames:v")+1], "1")
        return JPEG

    def test_non_speech_markers_do_not_become_a_transcript(self):
        for text, expected in (("[BLANK_AUDIO] [Music]", ""),
                               ("[noise] Раз два [тишина] три [канал]", "Раз два три [канал]")):
            def with_noise(folder, exe, *args):
                if exe == "whisper-cli.exe":
                    return text.encode()
                return self.local(folder, exe, *args)

            self.run.side_effect = with_noise
            self.assertEqual(media.analyze(MOV, ".mp4")["transcript"], expected)

    def test_worker_reads_verified_srt_timestamps_and_deletes_sidecar(self):
        def with_srt(folder, exe, *args):
            if exe=="whisper-cli.exe":
                (folder/"speech.srt").write_text(
                    "1\n00:00:00,100 --> 00:00:00,800\nНомер один.\n",encoding="utf-8")
            return self.local(folder, exe, *args)
        self.run.side_effect = with_srt
        self.assertEqual(media.analyze(MOV,".mp4")["transcript"],"00:00.1 · Номер один.")

    def test_video_uses_full_range_but_speech_has_its_own_limit(self):
        result = media.analyze(MOV, ".mp4")
        self.assertEqual(result["duration"], 360.0)
        self.assertTrue(result["truncated"])
        self.assertEqual(result["transcript"], "Первый фрагмент. Второй фрагмент.")
        times = [stamp for stamp, frame in result["frames"] if frame == JPEG]
        self.assertEqual(times, sorted(set(times)))
        self.assertEqual(len(times), 4)
        self.assertGreater(times[-1], 300)
        for call in self.run.call_args_list[:-1]:
            args = call.args[2]
            self.assertEqual(args[args.index("-enable_drefs")+1], "0")
            self.assertEqual(args[args.index("-use_absolute_path")+1], "0")

    def test_accepted_containers_are_forced_and_cover_is_not_a_video(self):
        self.meta = {"format": {"duration": "2.5"}, "streams": [
            AUDIO, {**VIDEO, "disposition": {"attached_pic": 1}}]}
        for suffix, data, fmt in ((".oga", b"OggS\0", "ogg"), (".ogg", b"OggS\0", "ogg"),
                                  (".mp3", b"ID3", "mp3"), (".aac", b"\xff\xf1", "aac"),
                                  (".WAV", wav(), "wav"), (".flac", b"fLaC", "flac"),
                                  (".mov", MOV, "mov"), (".m4a", MOV, "mov"),
                                  (".webm", b"\x1a\x45\xdf\xa3", "matroska"),
                                  (".mkv", b"\x1a\x45\xdf\xa3", "matroska")):
            with self.subTest(suffix=suffix):
                self.run.reset_mock()
                record = media.analyze(data + bytes(16), suffix)
                self.assertFalse(record["truncated"])
                self.assertEqual(record["frames"], [])
                args = self.run.call_args_list[0].args[2]
                self.assertEqual(args[args.index("-f")+1], fmt)

    def test_playlist_url_external_filename_and_oversize_never_launch_decoder(self):
        for data, suffix in ((b"#EXTM3U\nhttps://example.test/x", ".mp4"),
                             (b"ffconcat version 1.0\nfile other.wav", ".wav"),
                             (b"https://example.test/a.ogg", ".ogg"), (wav(), "../../demo.wav"),
                             (MOV, ".m3u8"), (wav(), ".mp3"), (b"", ".mp4"),
                             (MOV + bytes(media.MAX_BYTES), ".mov")):
            with self.assertRaises(ValueError):
                media.analyze(data, suffix)
        self.run.assert_not_called()

    def test_missing_webm_duration_uses_packet_timestamps(self):
        self.meta = {"streams": [VIDEO]}
        result = media.analyze(b"\x1a\x45\xdf\xa3" + bytes(12), ".webm")
        self.assertEqual(result["duration"], 10.0)
        self.assertEqual(len(result["frames"]), 4)
        self.assertEqual(result["transcript"], "")

    def test_failed_or_unbounded_probe_cleans_up_without_exposing_diagnostics(self):
        for meta in ({"format": {"duration": "NaN"}, "streams": [AUDIO]},
                     {"streams": [{**VIDEO, "width": 100000}]}, {"streams": []},
                     {"streams": [{**AUDIO, "channels": 999}]}):
            self.meta = meta
            with self.assertRaises(ValueError):
                media.analyze(MOV, ".mov")
        self.run.side_effect = subprocess.TimeoutExpired("private", 5)
        with self.assertRaises(ValueError) as error:
            media.analyze(wav(), ".wav")
        self.assertNotIn("private", str(error.exception))

    def test_video_keeps_frames_when_recognizer_is_unavailable(self):
        with patch.object(media, "_speech", side_effect=ValueError("private")):
            result = media.analyze(MOV, ".mp4")
            self.assertTrue(result["frames"])
            self.assertTrue(result["truncated"])
            self.assertFalse(result["transcript"])
            self.meta["streams"] = [AUDIO]
            with self.assertRaises(ValueError):
                media.analyze(wav(), ".wav")


@unittest.skipUnless(all((media._TOOLS / name).is_file() for name in ("ffmpeg.exe", "ffprobe.exe")),
                     "Нужны локальные FFmpeg и FFprobe.")
class LocalDecoderTests(unittest.TestCase):
    def test_real_silent_wav_without_loading_a_model(self):
        result = media.analyze(wav(), ".wav")
        self.assertEqual(result, {"transcript": "", "duration": 1.0, "frames": [], "truncated": False})

    def test_long_silent_recording_limits_pcm_and_retains_original_length(self):
        pcm_source = subprocess.check_output(
            [media._tool("ffmpeg.exe"), "-nostdin", "-v", "error", "-f", "lavfi",
             "-i", "anullsrc=r=16000:cl=mono", "-t", "301", "-c:a", "flac", "-f", "flac", "pipe:1"],
            timeout=15, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        result = media.analyze(pcm_source, ".flac")
        self.assertTrue(result["truncated"])
        self.assertAlmostEqual(result["duration"], 301, places=1)
        self.assertEqual(result["transcript"], "")

    def test_real_mp4_with_trailing_index_can_seek_all_four_frames(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "sample.mp4"
            subprocess.run([media._tool("ffmpeg.exe"), "-nostdin", "-v", "error", "-f", "lavfi",
                            "-i", "testsrc2=size=480x320:rate=15", "-t", "4", "-c:v", "mpeg4", str(path)],
                           check=True, timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            data = path.read_bytes()
        self.assertGreater(data.index(b"moov"), data.index(b"mdat"))
        result = media.analyze(data, ".mp4")
        self.assertEqual(len(result["frames"]), 4)
        self.assertEqual(len({frame for _, frame in result["frames"]}), 4)
        self.assertAlmostEqual(result["duration"], 4, places=1)
