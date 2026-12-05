import json
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from opportunityhub import Tracker
from dashboard import make_server

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.tracker=Tracker(Path(self.temp.name)/'test.db')
        self.server=make_server(self.tracker,0);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.temp.cleanup()
    def req(self,path,data=None,headers=None):
        return urlopen(Request(self.base+path,data=None if data is None else json.dumps(data).encode(),headers=headers or {}),timeout=5)
    def test_page_and_token_protected_write(self):
        with self.req('/') as r:self.assertIn(b'OpportunityHub',r.read())
        with self.req('/api/config') as r:token=json.load(r)['token']
        data={'company':'Example','title':'Scholarship','url':'https://example.org/s','kind':'scholarship'}
        with self.assertRaises(HTTPError) as e:self.req('/api/opportunities',data,{'Content-Type':'application/json'})
        self.assertEqual(e.exception.code,403)
        with self.req('/api/opportunities',data,{'Content-Type':'application/json','X-OpportunityHub':token}) as r:self.assertEqual(r.status,201)
        with self.req('/api/opportunities?kind=scholarship') as r:self.assertEqual(len(json.load(r)),1)
    def test_cross_origin_rejected(self):
        with self.req('/api/config') as r:token=json.load(r)['token']
        with self.assertRaises(HTTPError) as e:self.req('/api/move',{'id':1,'status':'applied'},{'Content-Type':'application/json','X-OpportunityHub':token,'Origin':'https://example.org'})
        self.assertEqual(e.exception.code,403)
    def test_analytics_and_search(self):
        oid,_=self.tracker.add('Example','Internship','https://example.org/a','2027-01-03','internship')
        self.tracker.add('College','Competition','https://example.org/b','2026-12-20','competition')
        self.assertEqual(self.tracker.list(search='intern')[0]['id'],oid)
        a=self.tracker.analytics(date(2027,1,1));self.assertEqual(len(a['upcoming']),1);self.assertEqual(a['overdue'],1)
        self.tracker.transition(oid,'applied');self.tracker.transition(oid,'offer')
        a=self.tracker.analytics(date(2027,1,1));self.assertEqual(a['reached']['applied'],1);self.assertEqual(a['reached']['interview'],0);self.assertEqual(a['reached']['offer'],1)
