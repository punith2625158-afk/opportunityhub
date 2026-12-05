import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from opportunityhub import Tracker, canonical_url


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Tracker(Path(self.temp.name)/'test.db')

    def tearDown(self):
        self.temp.cleanup()

    def test_duplicate_and_url_normalization(self):
        a = self.db.add('Acme','Engineer','https://EXAMPLE.com:443/jobs/1#details')
        b = self.db.add('Acme','Engineer','https://example.com/jobs/1')
        self.assertEqual(a,(1,True)); self.assertEqual(b,(1,False))
        self.assertEqual(len(self.db.history(1)),1)

    def test_query_preserved(self):
        self.assertNotEqual(canonical_url('https://example.com/?job=1'),canonical_url('https://example.com/?job=2'))

    def test_invalid_url(self):
        for value in ('ftp://example.com','https://u:p@example.com','https://exa mple.com'):
            with self.assertRaises(ValueError): canonical_url(value)

    def test_state_machine_and_audit(self):
        self.db.add('Acme','Engineer','https://example.com/job')
        self.assertTrue(self.db.transition(1,'applied'))
        self.assertFalse(self.db.transition(1,'applied'))
        self.assertTrue(self.db.transition(1,'interview'))
        with self.assertRaises(ValueError): self.db.transition(1,'accepted')
        self.assertEqual([r['new_status'] for r in self.db.history(1)],['saved','applied','interview'])
        self.assertEqual(self.db.list('interview')[0]['id'],1)

    def test_concurrent_duplicate(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:self.db.add('Acme','Engineer','https://example.com/job'),range(20)))
        self.assertEqual(sum(created for _,created in results),1)
        self.assertEqual(len(self.db.history(1)),1)

    def test_deadline_order(self):
        self.db.add('A','One','https://example.com/1')
        self.db.add('B','Two','https://example.com/2','2027-01-01')
        self.assertEqual([r['id'] for r in self.db.list()],[2,1])
        with self.assertRaises(ValueError): self.db.add('C','Three','https://example.com/3','2027-02-30')

if __name__ == '__main__': unittest.main()
