import unittest
from datetime import date
from itertools import combinations
from random import Random
from planner import plan, export_csv
from opportunityhub import Tracker
from pathlib import Path
import tempfile

TODAY=date(2027,1,1)
def row(i,effort,importance,deadline,status='saved'):
    return dict(id=i,title=f'Application {i}',effort=effort,importance=importance,deadline=deadline,status=status)

class PlannerTests(unittest.TestCase):
    def test_optimal_vs_greedy(self):
        rows=[row(1,60,9,'2027-01-01'),row(2,30,6,'2027-01-01'),row(3,30,6,'2027-01-01')]
        p=plan(rows,60,1,TODAY)
        self.assertEqual(p['selected'],[2,3]);self.assertEqual(p['total_importance'],12)
    def test_deadline_and_split(self):
        rows=[row(1,45,5,'2027-01-01'),row(2,75,9,'2027-01-02'),row(3,20,10,'2026-12-31'),row(4,10,10,None,'applied')]
        p=plan(rows,60,2,TODAY)
        self.assertEqual(p['selected'],[1,2]);self.assertEqual(p['overdue'],[3])
        self.assertEqual([r['minutes'] for r in p['schedule']],[45,15,60])
    def test_exhaustive_oracle(self):
        rng=Random(20)
        for _ in range(20):
            rows=[row(i,rng.randrange(1,7)*10,rng.randrange(1,11),f'2027-01-0{rng.randrange(1,4)}') for i in range(8)]
            best=0
            for k in range(9):
                for subset in combinations(rows,k):
                    if all(sum(r['effort'] for r in subset if r['deadline']<=f'2027-01-0{d}')<=d*40 for d in (1,2,3)):
                        best=max(best,sum(r['importance'] for r in subset))
            self.assertEqual(plan(rows,40,3,TODAY)['total_importance'],best)
    def test_migration_and_settings(self):
        with tempfile.TemporaryDirectory() as d:
            t=Tracker(Path(d)/'data.db');oid,_=t.add('Example','Test','https://example.com/1')
            self.assertEqual(t.list()[0]['effort'],30)
            t.set_priority(oid,90,8);self.assertEqual(Tracker(t.path).list()[0]['importance'],8)
            with self.assertRaises(ValueError):t.set_priority(oid,0,8)
    def test_csv_formula_protection(self):
        s=export_csv([dict(id=1,company=' =1+1',title='@SUM(A1)',effort=30,importance=3)])
        self.assertIn("' =1+1",s);self.assertIn("'@SUM(A1)",s)
    def test_limits(self):
        with self.assertRaises(ValueError):plan([],0,7,TODAY)
        with self.assertRaises(ValueError):plan([],60,15,TODAY)
