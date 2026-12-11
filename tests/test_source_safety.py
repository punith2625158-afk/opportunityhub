import unittest
from unittest.mock import patch, MagicMock
from eligibility import greenhouse, source_json, NoSourceRedirect
from sources import fetch_board
from opportunityhub import canonical_url

class SourceSafetyTests(unittest.TestCase):
    def test_url_rejects_ambiguous_controls(self):
        for value in ('https://example.com/a\\b','https://example.com/a\nb','https://example.com/\x00'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                canonical_url(value)

    def test_redirect_is_rejected(self):
        with self.assertRaises(ValueError):
            NoSourceRedirect().redirect_request(None,None,302,'redirect',{},'http://127.0.0.1')

    def test_json_strict(self):
        for raw in (b'{"jobs":[],"jobs":[]}', b'{"x":1e999}', b'{"x":NaN}'):
            with self.subTest(raw=raw), patch('eligibility.build_opener') as factory:
                factory.return_value.open.return_value.__enter__.return_value.read.return_value=raw
                with self.assertRaises(ValueError):
                    source_json('https://boards-api.greenhouse.io/example')

    def test_hidden_html_is_not_source_evidence(self):
        rows=greenhouse('example',lambda url:{'jobs':[{'title':'Intern','absolute_url':'https://example.com/job','content':'<p>Python required</p><script>CGPA 10</script><style>fake</style><template>hidden</template><p>SQL</p>'}]})
        self.assertIn('Python required',rows[0]['description'])
        self.assertIn('SQL',rows[0]['description'])
        for hidden in ('CGPA','fake','hidden'):
            self.assertNotIn(hidden,rows[0]['description'])

    def test_malformed_snapshots(self):
        for provider,board,payload in [('greenhouse','example',[]),('lever','example',[{'text':'Intern','hostedUrl':'https://example.com/job','lists':[42]}]),('codeforces','public',{'status':'OK','result':[None]})]:
            with self.subTest(provider=provider), self.assertRaises(ValueError):
                fetch_board(provider,board,lambda url:payload)
