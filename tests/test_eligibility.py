import tempfile, unittest
from datetime import date
from pathlib import Path
from opportunityhub import Tracker
from eligibility import evaluate, Discovery, greenhouse

TODAY=date(2027,1,10)
def item(**changes):
    return dict(title='Example internship',company='Example',kind='internship',url='https://example.com/job',mode='remote',reviewed=True,checked_on='2027-01-10',open=True,deadline='2027-01-20',source_evidence='Synthetic fixture only',rules=[dict(field='cgpa',op='min',value=7,evidence='Minimum CGPA 7')],**{})|changes

class EligibilityTests(unittest.TestCase):
    def test_threshold_and_unknown(self):
        self.assertEqual(evaluate(item(),{'cgpa':7},TODAY)['status'],'eligible')
        self.assertEqual(evaluate(item(),{'cgpa':6.99},TODAY)['status'],'ineligible')
        self.assertEqual(evaluate(item(),{},TODAY)['status'],'unverified')
    def test_freshness_and_review(self):
        for changes in [dict(reviewed=False),dict(checked_on='2027-01-01'),dict(checked_on='2027-01-11')]:
            self.assertEqual(evaluate(item(**changes),{'cgpa':8},TODAY)['status'],'unverified')
    def test_expired_and_preferences(self):
        self.assertEqual(evaluate(item(deadline='2027-01-09'),{'cgpa':8},TODAY)['status'],'ineligible')
        self.assertEqual(evaluate(item(),{'cgpa':8,'modes':['onsite']},TODAY)['status'],'ineligible')
        self.assertEqual(evaluate(item(mode='unknown'),{'cgpa':8,'modes':['remote']},TODAY)['status'],'unverified')
    def test_all_rules_required(self):
        r=item(rules=[dict(field='skills',op='has_all',value=['Python','SQL'],evidence='Both required'),dict(field='study_year',op='min',value=3,evidence='Third year or later')])
        self.assertEqual(evaluate(r,{'skills':['python','sql'],'study_year':3},TODAY)['status'],'eligible')
        self.assertEqual(evaluate(r,{'skills':['python'],'study_year':3},TODAY)['status'],'ineligible')
    def test_catalog_hides_failed_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            s=Discovery(Tracker(Path(d)/'a.db'));s.import_catalog([item(),item(url='https://example.com/2',reviewed=False),item(url='https://example.com/3',open=False)])
            self.assertTrue(s.matches(TODAY)['profile_required'])
            s.save_profile({'cgpa':8});r=s.matches(TODAY)
            self.assertEqual(len(r['matches']),1);self.assertEqual(r['counts'],dict(eligible=1,ineligible=1,unverified=1))
    def test_invalid_import_is_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            s=Discovery(Tracker(Path(d)/'a.db'));s.save_profile({'cgpa':8})
            with self.assertRaises(ValueError):s.import_catalog([item(),item(url='https://example.com/2',rules=[dict(field='cgpa',op='min',value=99,evidence='bad')])])
            self.assertEqual(s.matches(TODAY)['matches'],[])
    def test_greenhouse_mocked_feed_is_unreviewed(self):
        rows=greenhouse('example',lambda url:{'jobs':[{'title':'Intern','absolute_url':'https://example.com/1','content':'<p>Python</p>','location':{'name':'Remote'}}]})
        self.assertFalse(rows[0]['reviewed']);self.assertIn('Python',rows[0]['description'])
        with self.assertRaises(ValueError):greenhouse('../bad',lambda url:{})

    def test_focus_and_work_authorization(self):
        r=item(focus=['Data Science'],rules=[dict(field='authorized_countries',op='has_all',value=['India'],evidence='Authorized to work in India')])
        self.assertEqual(evaluate(r,{'focus':['data science'],'authorized_countries':['India']},TODAY)['status'],'eligible')
        self.assertEqual(evaluate(r,{'focus':['software engineering'],'authorized_countries':['India']},TODAY)['status'],'ineligible')
        self.assertEqual(evaluate(r,{'focus':['data science']},TODAY)['status'],'unverified')
        self.assertEqual(evaluate(item(),{'cgpa':8,'focus':['data science']},TODAY)['status'],'unverified')
        with self.assertRaises(ValueError):evaluate(item(mode='not_applicable'),{'cgpa':8},TODAY)
