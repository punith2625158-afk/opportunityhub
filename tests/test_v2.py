import unittest,tempfile
from pathlib import Path
from datetime import date
from opportunityhub import Tracker
from eligibility import Discovery,evaluate
from sources import fetch_board,refresh_sources
from extraction import draft
from ai_extract import suggest
from alerts import alerts

TODAY=date(2027,1,10)
def rule(field,op,value):return dict(field=field,op=op,value=value,evidence='Fixture')
def record(**kw):
    return dict(title='Intern',company='Example',kind='internship',url='https://example.com/1',mode='remote',reviewed=True,checked_on='2027-01-10',open=True,deadline='2027-01-12',rules=[],source_evidence='Synthetic test')|kw

class V2Tests(unittest.TestCase):
    def test_or_three_valued(self):
        r=record(any_of=[[rule('cgpa','min',8),rule('experience_months','min',12)]])
        for p,expected in [({'cgpa':8},'eligible'),({'cgpa':7},'unverified'),({'cgpa':7,'experience_months':0},'ineligible'),({'experience_months':12},'eligible')]:
            self.assertEqual(evaluate(r,p,TODAY)['status'],expected)
    def test_lever_and_codeforces(self):
        jobs=fetch_board('lever','example',lambda _:[{'text':'Intern','hostedUrl':'https://example.com/1','descriptionPlain':'Minimum CGPA: 7/10','lists':[{'text':'Requirements','content':'<li>Minimum age: 18</li>'}]}])
        self.assertIn('Minimum age',jobs[0]['description']);self.assertFalse(jobs[0]['reviewed'])
        contests=fetch_board('codeforces','public',lambda _:{'status':'OK','result':[{'id':123,'name':'Round','phase':'BEFORE','startTimeSeconds':1800000000},{'id':124,'phase':'FINISHED'}]})
        self.assertEqual(len(contests),1);self.assertFalse(contests[0]['reviewed'])
    def test_ai_evidence_and_no_publication(self):
        candidate=dict(title='Intern',company='Example',url='https://example.com/1',description='Minimum CGPA: 7/10')
        d=suggest(candidate,model='test',chat=lambda _:{'rules':[dict(field='cgpa',op='min',value=7,evidence='Minimum CGPA: 7/10'),dict(field='age',op='min',value=18,evidence='Invented')],'unresolved':[]})
        self.assertEqual(len(d['record']['rules']),1);self.assertEqual(d['ai_rejected'],1);self.assertFalse(d['record']['reviewed'])
        self.assertNotEqual(evaluate(d['record'],{'cgpa':9})['status'],'eligible')
    def test_refresh_change_removal_and_alerts(self):
        with tempfile.TemporaryDirectory() as t:
            d=Discovery(Tracker(Path(t)/'db'));d.save_profile({})
            source=dict(provider='lever',board='example',digest='a'*64)
            d.import_catalog([record(source=source)])
            self.assertEqual(len(alerts(d,TODAY)['due']),1)
            r=refresh_sources(d,lambda *args:[dict(url='https://example.com/1',source=source)])
            self.assertEqual(r['unchanged'],1);self.assertEqual(len(d.matches(TODAY)['matches']),1)
            r=refresh_sources(d,lambda *args:[dict(url='https://example.com/1',source=source|{'digest':'b'*64})])
            self.assertEqual(r['changed'],1);self.assertEqual(d.matches(TODAY)['matches'],[])
            d.import_catalog([record(source=source)])
            self.assertEqual(refresh_sources(d,lambda *args:[])['missing'],1)
            self.assertEqual(d.matches(TODAY)['matches'],[])
    def test_source_error_withholds(self):
        with tempfile.TemporaryDirectory() as t:
            d=Discovery(Tracker(Path(t)/'db'));d.save_profile({})
            d.import_catalog([record(source=dict(provider='greenhouse',board='example',digest='a'*64))])
            def bad(*args):raise OSError('offline')
            self.assertEqual(refresh_sources(d,bad)['unavailable'],1)
            self.assertEqual(d.matches(TODAY)['matches'],[])
