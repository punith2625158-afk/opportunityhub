import unittest
from datetime import date
from extraction import extract, draft, approve
from eligibility import evaluate, greenhouse

class ExtractionTests(unittest.TestCase):
    def test_explicit_numeric_requirements(self):
        r=extract('Minimum CGPA: 7.5/10\nAt least 2 years of work experience\nMust be currently enrolled')
        self.assertEqual([(x['field'],x['value']) for x in r['rules']],[('cgpa',7.5),('experience_months',24),('currently_enrolled',True)])
        self.assertTrue(r['review_required'])
    def test_ambiguity_never_silently_accepted(self):
        text='Minimum CGPA: 7/10 or equivalent experience\nPreferred: 3 years experience\nGPA of at least 3/4\nMinimum CGPA: 99/10'
        r=extract(text);self.assertEqual(r['rules'],[]);self.assertEqual(len(r['unresolved']),4)
    def test_source_line_preservation(self):
        r=greenhouse('example',lambda _: {'jobs':[{'title':'Intern','absolute_url':'https://example.com/1','content':'<p>Minimum CGPA: <b>7/10</b></p><li>At least 3 months experience</li>'}]})[0]
        self.assertEqual(len(extract(r['description'])['rules']),2)
    def test_draft_hidden_even_when_profile_qualifies(self):
        d=draft(dict(title='Intern',company='Example',url='https://example.com/1',description='Minimum CGPA: 7/10'),date(2027,1,10))
        self.assertFalse(d['record']['reviewed']);self.assertFalse(d['record']['open'])
        self.assertNotEqual(evaluate(d['record'],{'cgpa':9},date(2027,1,10))['status'],'eligible')
    def test_review_requires_confirmation_and_evidence(self):
        r=draft(dict(title='Intern',company='Example',url='https://example.com/1',description='Minimum CGPA: 7/10'))['record']
        with self.assertRaises(ValueError):approve(r,False)
        with self.assertRaises(ValueError):approve(r,True)
        r.update(kind='internship',mode='remote',open=True,source_evidence='Reviewed fixture: 7/10, remote internship.')
        self.assertTrue(approve(r,True)['reviewed'])
        self.assertEqual(evaluate(approve(r,True),{'cgpa':6})['status'],'ineligible')
        self.assertEqual(evaluate(approve(r,True),{'cgpa':7})['status'],'eligible')
