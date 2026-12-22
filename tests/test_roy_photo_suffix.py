"""Synthetic index and gallery responses. No network or project data."""
from html import escape
import json
from time import monotonic
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import scene_photo_index as index, scene_photos as photos


class PhotoSuffix(TestCase):
    def test_equivalent_signs_keep_the_exact_owner(self):
        for label in ("Луч+", "Луч＋", "Луч‑плюс"):
            target=dict(label=label)
            for name in ("Луч+", "Луч＋", "Луч‑плюс", "Луч‐Plus", "Луч плюс"):
                self.assertTrue(index.score(target,name),name)
                self.assertEqual(index.alternate(name),"Луч+")
            for name in ("Луч", "Луч и Ион‑плюс", "Луч＋309", "Луч＋+", "Луч+＋", "Лучший＋"):
                self.assertFalse(index.score(target,name),name)

    def test_index_and_gallery_do_not_lose_equivalent_short_names(self):
        target=dict(label="Луч+",alias="Луч плюс")
        page="https://gallery.org/article"
        image="https://cdn.org/gallery/right.jpg"
        other="https://cdn.org/gallery/left.jpg"
        cards=[]
        for i in range(7):
            title="Маяк СЦ. Луч‑плюс" if i==0 else "Маяк СЦ. Галерея"
            card=escape(json.dumps(dict(purl=page+str(i),murl=image,t=title)))
            cards.append(f'<a class="iusc" m="{card}"></a>')

        def fetch(url,*args):
            if url.startswith(index._ENGINES):
                return "text/html","".join(cards).encode()
            label="Луч＋" if url==page+"6" else "Ион＋"
            html="" if url==page+"0" else f'<img src="{other}" alt="{label}">'
            return "text/html",html.encode()

        stats,galleries={},{}
        with patch.object(photos,"_fetch",side_effect=fetch):
            hits=index.lookup(["Маяк СЦ Луч+ фото"],target,lambda:True,monotonic()+20,
                              lambda:None,stats=stats,galleries=galleries)
            pool=photos._pool([],hits,target,["Маяк","СЦ"],lambda:True,monotonic()+20,
                              lambda:None,articles=galleries.values(),stats=stats)
        self.assertEqual((stats["article_reads"],stats["matched_assets"]),(7,1))
        self.assertEqual([(row[2],row[3],row[5]) for row in pool],
                         [(other,"Луч＋","caption"),(image,"","index")])
