"""Fast, no-Blender tests for graceful manual shutdown. Run with Python's stdlib unittest."""
import sys, unittest, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'Face53_Studio'))
from manual_session import TabLifetime, Recovery, GRACE, STARTUP

class TabLifetimeTests(unittest.TestCase):
    def setUp(self):
        self.t=0.;self.life=TabLifetime(lambda:self.t)
    def test_no_tab(self):
        self.t=STARTUP-.01;self.assertFalse(self.life.expired())
        self.t=STARTUP;self.assertTrue(self.life.expired())
        with self.assertRaises(ValueError),self.life.hold():pass
    def test_reload_and_background(self):
        with self.life.hold(tab=True):
            self.t=999999.;self.assertFalse(self.life.expired())
        self.t+=GRACE-.1
        with self.life.hold(tab=True):
            self.assertFalse(self.life.expired())
        self.t+=GRACE+.01;self.assertTrue(self.life.expired())
    def test_a_sibling_survives(self):
        with self.life.hold(tab=True):
            with self.life.hold(tab=True):self.t+=2
            self.t+=STARTUP*3;self.assertFalse(self.life.expired())
        self.t+=GRACE;self.assertTrue(self.life.expired())
    def test_finish_pending_jobs_before_closing(self):
        with self.life.hold():
            with self.life.hold(tab=True):pass
            with self.life.hold():
                self.t+=2000;self.assertFalse(self.life.expired())
            self.t+=2000;self.assertFalse(self.life.expired())
        self.t+=GRACE-.001;self.assertFalse(self.life.expired())
        self.t+=.01;self.assertTrue(self.life.expired())

class RecoveryTests(unittest.TestCase):
    def test_live_sessions_not_offered_and_pending_draft_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Recovery(tmp),Recovery(tmp)
            try:
                a.draft(dict(page='1'*32,rev=2,data=dict(view='portrait',base={'a':1},draft={'height':179})))
                a.draft(dict(page='1'*32,rev=1,data=None))  # out-of-order post must not remove latest draft
                a.commit({'height':174})
                self.assertEqual(b.entries(),[])
                a.close()
                rows=b.entries()
                self.assertEqual(rows[0]['kind'],'draft')
                self.assertEqual(b.get(rows[0]['id'])['draft']['height'],179)
                b.dismiss([r['id'] for r in rows])
                self.assertEqual(b.entries(),[])
                self.assertTrue(any(b.root.glob('*.json')))  # ignoring is not deleting
                b.commit({'height':179})
                self.assertTrue(b.unsaved)
                b.saved();self.assertFalse(b.unsaved)
            finally:
                if not a.marker.closed:a.close()
                b.close()
            c=Recovery(tmp)
            try:self.assertEqual(c.entries(),[])
            finally:c.close()

if __name__=='__main__':unittest.main()
