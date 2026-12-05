import tempfile,unittest
from pathlib import Path
from opportunityhub import Tracker
from eligibility import Discovery
from subscriptions import Subscriptions

class SubscriptionTests(unittest.TestCase):
    def test_saved_boards_discover_without_publishing(self):
        with tempfile.TemporaryDirectory() as t:
            d=Discovery(Tracker(Path(t)/'db'));d.save_profile({})
            s=Subscriptions(d);s.add('lever','example');s.add('lever','example')
            self.assertEqual(len(s.list()),1)
            candidate=dict(url='https://example.com/new',title='New job',source=dict(provider='lever',board='example',digest='a'*64))
            self.assertEqual(s.scan(lambda *_:[candidate])['candidates'],1)
            self.assertEqual(Subscriptions(d).candidates('lever','example'),[candidate])
            self.assertEqual(d.matches()['matches'],[])
            s.scan(lambda *_:[])
            self.assertEqual(s.candidates('lever','example'),[])
            s.remove('lever','example');self.assertEqual(s.list(),[])
    def test_failed_board_clears_candidate_cache(self):
        with tempfile.TemporaryDirectory() as t:
            s=Subscriptions(Discovery(Tracker(Path(t)/'db')));s.add('codeforces','public')
            s.scan(lambda *_:[{'url':'https://example.com/1'}])
            def unavailable(*args):raise OSError('offline')
            self.assertEqual(s.scan(unavailable)['errors'],['codeforces/public'])
            self.assertEqual(s.candidates('codeforces','public'),[])
