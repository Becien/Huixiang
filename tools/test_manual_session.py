"""Fast, no-Blender tests for graceful manual shutdown. Run with Python's stdlib unittest."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'Face53_Studio'))
from manual_session import TabLifetime, GRACE, STARTUP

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

if __name__=='__main__':unittest.main()
