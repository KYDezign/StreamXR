import sqlite3
import unittest
from streamxr.runtime import figma_course_refresh as refresh
from streamxr.runtime import figma_course_intake as intake
from streamxr.runtime import figma_course_sources as author


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""create table sources(url text primary key,kind text,state text,title text,diagnostic text);
          create table notes(source text primary key,skill text,evidence text,exercise text,criterion text,level text);
          create table practice_targets(source text primary key,reference_source text,technique text);""")
        for url,technique in intake.SEEDS.items():
            self.db.execute("insert into notes values(?,?,?,?,?,?)",(url,technique,"study","original","original criterion","awaiting_practice"))

    def test_bounded_retries_and_index_recrawl_after_cooldown_and_restart(self):
        now=1_793_000_000
        self.db.executemany("insert into sources values(?,?,?,?,?)",[
            ("https://www.figma.com/community","index","read","Community",""),
            ("http-503","community","unavailable","unknown","HTTP 503"),
            ("gone","community","unavailable","unknown","HTTP 404")])
        refresh.initialize(self.db,now)
        self.assertIsNone(refresh.reserve(self.db,now))
        self.assertEqual(refresh.reserve(self.db,now+refresh.HOUR),("http-503","community","retry"))
        refresh.checked(self.db,"http-503","community",now+refresh.HOUR,"HTTP 503")
        refresh.initialize(self.db,now+refresh.HOUR+1)
        self.assertIsNone(refresh.reserve(self.db,now+refresh.HOUR+60))
        when=now+6*refresh.HOUR
        self.assertEqual(refresh.reserve(self.db,when),("https://www.figma.com/community","index","index"))
        refresh.checked(self.db,"https://www.figma.com/community","index",when)
        self.assertIsNone(refresh.reserve(self.db,when+10))
        self.assertEqual(refresh.reserve(self.db,when+46)[0],"http-503")
        self.db.executemany("insert into course_refresh_runs(source,reason,at) values('test','index',?)",
                            [(when+i,) for i in range(46,58)])
        self.assertIsNone(refresh.reserve(self.db,when+200))

    def test_old_study_reroutes_once_preserving_unexamined_note(self):
        url="https://help.figma.com/hc/en-us/articles/42";title="Use horizontal flows in auto layout"
        now=1_793_000_000
        self.db.execute("insert into sources values(?,?,?,?,?)",(url,"article","read",title,""))
        self.db.execute("insert into notes values(?,?,?,?,?,?)",(url,"Wrap","A wrap flow","Explore wrap","Wrap visible","awaiting_practice"))
        refresh.initialize(self.db,now)
        self.assertEqual(refresh.reserve(self.db,now),(url,"article","route"))
        text="Padding controls the empty space between the boundary of an auto layout frame and its child objects."
        page=author.PublishedBlocks();page.feed("<main><p>"+text+"</p></main>")
        self.assertEqual(intake.route_source(self.db,url,text,page,title),intake.PADDING)
        key=self.db.execute("select source from practice_targets").fetchone()[0]
        self.assertTrue(key.startswith(url+"#:~:text="))
        self.assertEqual(self.db.execute("select level from notes where source=?",(url,)).fetchone()[0],"awaiting_practice")
        refresh.checked(self.db,url,"article",now)
        self.assertIsNone(refresh.reserve(self.db,now+200))
        intake.route_source(self.db,url,text,page,title)
        self.assertEqual(self.db.execute("select count(*) from practice_targets").fetchone()[0],1)

    def test_number_to_fill_is_not_the_scope_of_a_color_exam(self):
        row={"source":intake.variables.SOURCE,"skill":"Переменная","evidence":"Exact quote","exercise":"Создать Number и применить к Fill",
             "criterion":"Изменение числового значения меняет заливку"}
        assessed=intake.source_note(self.db,row,row["source"],intake.variables.TECHNIQUE)
        self.assertEqual(assessed["originalExercise"],row["exercise"])
        self.assertEqual(assessed["originalCriterion"],row["criterion"])
        self.assertIn("COLOR",assessed["criterion"])
        self.assertNotIn("Number",assessed["exercise"])
        self.assertEqual(assessed["assessmentScope"],"shared_color_to_fill")


    def test_legacy_number_note_keeps_evidence_and_its_separate_color_pass(self):
        from streamxr.runtime.figma_course_progress import assessed_source_notes
        src=intake.variables.SOURCE
        self.db.execute("create table practice_attempts(source text,technique text,state text)")
        self.db.execute("insert into practice_attempts values(?,?,'passed')",(src,intake.variables.TECHNIQUE))
        self.db.execute("update notes set level='practice_verified',exercise='Создать Number для Fill' where source=?",(src,))
        original=dict(self.db.execute("select * from notes where source=?",(src,)).fetchone())
        scoped=assessed_source_notes(self.db,{"practice_attempts"},[original])[0]
        self.assertEqual((scoped["level"],scoped["recordedLevel"]),("awaiting_practice","practice_verified"))
        self.assertEqual(scoped["assessmentScope"],"original_unverified")
        self.assertEqual(self.db.execute("select level from notes where source=?",(src,)).fetchone()[0],"practice_verified")
        self.assertEqual(self.db.execute("select state from practice_attempts").fetchone()[0],"passed")
        matching={**original,"exercise":"Создать цветовую переменную для Fill","criterion":"Заливки обновились"}
        self.assertEqual(assessed_source_notes(self.db,{"practice_attempts"},[matching]),[matching])
