"""Synthetic fixtures. No project names, credentials, network queries or paid calls."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from streamxr.roy import scene_part_video as v


def picture(direction=0, quality=91, size=(320, 180)):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, "#303030")
    draw = ImageDraw.Draw(im)
    for n in range(0, size[0], 38):
        draw.line((n, 0, n + (50 if direction else -15), size[1]), fill="#EEEEEE", width=17)
    target = BytesIO()
    im.save(target, "JPEG", quality=quality)
    return target.getvalue()


class VideoEvidence(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()/"StreamXR_Projects"/"Test"
        self.refs = self.root/"Референсы"
        self.refs.mkdir(parents=True)
        self.cfg = dict(title="Test", root=str(self.root), directory="Result", id="study",
                        atlas=2, public_cache=True, public_qwen_xhigh=True, query="Прага Чехия")
        self.z = dict(id="part_001", label="Карлов мост", alias="Карлов мост")
        self.z2 = dict(id="part_002", label="Каменная башня", alias="Каменная башня")
        self.data = dict(catalog=[self.z, self.z2], cursor=0)
        scope = v.plan._active.set((v.plan.selection(self.cfg), lambda:None))
        self.addCleanup(v.plan._active.reset, scope)
        self.dest = v.scene_run.folder(self.cfg, "a"*32)
        self.dest.mkdir()

    def pin(self):
        path = self.refs/"clip.mp4"
        path.write_bytes(b"a"*50)
        self.data['clips'] = [v.scene_movies.pin(self.cfg, path.name)]
        return path

    def test_pinned_index_uses_visual_sheets_and_binds_to_catalog(self):
        path = self.pin()
        grid = dict(sheets=[(0, picture(size=(1280,720)))], cell_seconds=1.5, duration=24.0)
        result = dict(rows="part_001|2|вид сбоку\npart_002|2|дубль\npart_001|17|за пределами\npart_004|7|?" )
        with patch.object(v.file_worker, 'parse_local_video', return_value=grid), \
                patch.object(v.plan, 'request', return_value=result) as ask:
            self.assertTrue(v.index(self.cfg, self.data, lambda:None))
            self.assertTrue(v.index(self.cfg, self.data, lambda:None))
            self.assertEqual(ask.call_count, 1)
            sheets = ask.call_args.kwargs['images']
            self.assertEqual(sheets[0].labels, ('F1-16',))
            self.assertNotIn(str(path), str(ask.call_args[0]))
            only = next(iter(self.data['clip_index'].values()))
            self.assertEqual(only['receipts'][0]['sha256'], sheets[0].sha256)
            self.assertEqual(only['matches'], [dict(id="part_001", t=2.25, cell=2, clue="вид сбоку")])
            self.z['alias'] = 'Другой мост'
            self.assertTrue(v.index(self.cfg, self.data, lambda:None))
            self.assertEqual(ask.call_count, 2)

    def test_clip_change_rejected_before_provider(self):
        path = self.pin()
        path.write_bytes(b"b"*50)
        with patch.object(v.plan, 'request') as ask, self.assertRaises(ValueError):
            v.index(self.cfg, self.data, lambda:None)
        ask.assert_not_called()

    def test_owner_clip_only_matched_time_not_the_other_worker_suggestions(self):
        self.pin()
        digest = self.data['clips'][0]['sha256']
        self.data['clip_index'] = {
            digest:dict(binding=v._binding(self.cfg, self.data),
                        matches=[dict(t=2.25, id="part_001", clue="силуэт")])
        }
        pairs = [(2.25, picture()), (6, picture(1))]
        with patch.object(v, '_discovery', return_value=[]), \
                patch.object(v.file_worker, 'parse_local_video', return_value=dict(frames=pairs)) as read:
            batch = v.collect(self.cfg, self.data, self.z, [], lambda:True, self.dest)
        self.assertEqual(read.call_args.kwargs['options']['at'], [2.25])
        self.assertEqual([(r["source"], r["t"], r["clip_sha256"]) for r in batch['frames']],
                         [('C1',2.25,digest)])
        self.assertNotIn(str(self.refs), str(batch))

    def test_catalogue_links_are_never_passed_off_as_frames(self):
        base = dict(id='f'*32, title='Карлов мост (Прага)', video_url="https://rutube.ru/video/"+'f'*32+'/')
        flags = ('is_hidden', 'is_locked', 'is_adult', 'is_audio', 'is_paid', 'is_deleted', 'is_livestream')
        base.update(dict.fromkeys(flags, False))
        cards = [dict(base, is_paid=True), dict(base, is_hidden=True), dict(base, video_url='http://local'),
                 dict(base, id='invalid'), base]
        with patch.object(v, '_rutube', return_value=cards), \
                patch.object(v.scene_publications, '_read', return_value=[]), \
                patch.object(v.public_search, 'lookup', return_value=[]), \
                patch.object(v, '_download') as fetch:
            batch = v.collect(self.cfg, self.data, self.z, [], lambda:True, self.dest)
        self.assertEqual(len(batch['links']), 1)
        self.assertEqual(batch['links'][0]['kind'], 'listing')
        self.assertEqual(batch['frames'], [])
        self.assertTrue(batch['gaps'])
        fetch.assert_not_called()

    def test_query_filter_and_object_match(self):
        queries = ["Прага пароль", "Прага Карлов мост секрет", "Прага Карлов мост обзор",
                   "https://local/Карлов", "Прага Карлов мост 1798000"]
        projected = v._queries(self.cfg, self.z, queries)
        self.assertEqual(projected[0], queries[2])
        self.assertTrue(set(projected).isdisjoint(set(queries)-{queries[2]}))
        self.assertTrue(v._specific(self.cfg, self.z, 'Прага. Карлов мост'))
        self.assertFalse(v._specific(self.cfg, self.z, 'Прага. Другой мост'))
        self.assertFalse(v._specific(self.cfg, self.z, 'Карлов мост на другом объекте'))
        self.assertFalse(v._specific(self.cfg, dict(alias='Павильон 8',label='Павильон 8'),
                                     'Прага Павильон 9'))

    def test_public_page_keeps_direct_video_no_secrets_or_embeds(self):
        body = (b'<video src="/a.mp4"><source src="https://localhost/a.mp4"></video>'
                b'<a href="https://media.example.org/clip.mp4?token=abc"></a>'
                b'<iframe src="https://media.example.org/player"></iframe>'
                b'<a href="http://media.example.org/download.mp4"></a>'
                b'<meta property="og:video" content="/a.mp4">')
        self.assertEqual(v._page("https://media.example.org/page", ("text/html", body)),
                         ["https://media.example.org/a.mp4"])

    def test_two_different_frames_with_time_and_provenance_near_duplicates_removed(self):
        video = b'x'*500
        url = 'https://media.example.org/b.webm'
        row = dict(id='S2', url=url, title='Прага. Карлов мост')
        pairs = [(1, picture()), (2, picture(quality=87)), (4, picture(1))]
        with patch.object(v, '_queries', return_value=[]), \
                patch.object(v, '_download', return_value=(video, '.webm')), \
                patch.object(v, '_silent_frames', return_value=dict(frames=pairs)):
            batch = v.collect(self.cfg, self.data, self.z, [row], lambda:True, self.dest)
            self.assertEqual([r['t'] for r in batch['frames']], [1,4])
            for frame in batch['frames']:
                self.assertEqual(frame['clip_sha256'], sha256(video).hexdigest())
                self.assertEqual(frame['url'], url)
                self.assertEqual(frame['source'], 'S2')
                self.assertEqual(frame['sha256'], v.order.sha(self.dest/frame['filename']))
            self.data['cursor'] = 1
            row['title'] = 'Прага. Каменная башня'
            other = v.collect(self.cfg, self.data, self.z2, [row], lambda:True, self.dest)
            self.assertEqual(other['frames'], [])

    def test_audio_only_does_not_invoke_transcriber(self):
        with patch.object(v.file_worker, 'parse_local_video', side_effect=ValueError("no video")), \
                patch.object(v.file_worker, 'parse') as parse, self.assertRaises(ValueError):
            v._silent_frames(b'x'*50, '.mp4', lambda:None)
        parse.assert_not_called()

    def test_scope_and_cancellation(self):
        with patch.object(v, '_rutube') as lookup:
            for opts, folder, auth in [
                    (dict(self.cfg, public_cache=False), self.dest, True),
                    (self.cfg, self.refs, True), (self.cfg, self.dest, False)]:
                with self.assertRaises((ValueError, PermissionError)):
                    v.collect(opts, self.data, self.z, [], lambda:auth, folder)
            with self.assertRaisesRegex(RuntimeError,'cancel'):
                v.collect(self.cfg, self.data, self.z, [], lambda:True, self.dest,
                          check=lambda: (_ for _ in ()).throw(RuntimeError('cancel')))
            lookup.assert_not_called()
