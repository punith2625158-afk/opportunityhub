"""Single-user, loopback-only OpportunityHub dashboard."""
import argparse
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from opportunityhub import Tracker, KINDS, TRANSITIONS
from planner import plan, export_csv
from eligibility import Discovery, greenhouse
from extraction import draft, approve
from sources import fetch_board, refresh_sources
from ai_extract import suggest
from alerts import alerts, acknowledge
from subscriptions import Subscriptions
from urllib.error import URLError

STATIC = Path(__file__).resolve().parent / 'web'

def make_server(tracker, port=8765):
    secret=secrets.token_urlsafe(32)
    discovery=Discovery(tracker)
    subscriptions=Subscriptions(discovery)
    class Handler(BaseHTTPRequestHandler):
        def valid_host(self):
            return self.headers.get('Host') in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
        def send(self, status, body, mime='application/json; charset=utf-8'):
            if isinstance(body,bytes): data=body
            else: data=json.dumps(body).encode()
            self.send_response(status)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            if mime.startswith('text/csv'): self.send_header('Content-Disposition','attachment; filename="opportunities.csv"')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            self.end_headers();self.wfile.write(data)
        def do_GET(self):
            if not self.valid_host():return self.send(403,{'error':'Invalid Host'})
            p=urlsplit(self.path);q=parse_qs(p.query)
            try:
                if p.path=='/':return self.send(200,(STATIC/'discover.html').read_bytes(),'text/html; charset=utf-8')
                if p.path=='/tracker':return self.send(200,(STATIC/'index.html').read_bytes(),'text/html; charset=utf-8')
                if p.path=='/discover.js':return self.send(200,(STATIC/'discover.js').read_bytes(),'application/javascript; charset=utf-8')
                if p.path=='/api/profile':return self.send(200,discovery.get_profile())
                if p.path=='/api/matches':return self.send(200,discovery.matches())
                if p.path=='/api/alerts':return self.send(200,alerts(discovery))
                if p.path=='/api/boards':return self.send(200,subscriptions.list())
                if p.path=='/api/candidates':return self.send(200,subscriptions.candidates(q.get('provider',[''])[0],q.get('board',[''])[0]))
                if p.path=='/style.css':return self.send(200,(STATIC/'style.css').read_bytes(),'text/css; charset=utf-8')
                if p.path=='/app.js':return self.send(200,(STATIC/'app.js').read_bytes(),'application/javascript; charset=utf-8')
                if p.path=='/api/config':return self.send(200,{'token':secret,'kinds':KINDS,'transitions':{k:sorted(v) for k,v in TRANSITIONS.items()}})
                if p.path=='/api/opportunities':return self.send(200,tracker.list(q.get('status',[None])[0],q.get('kind',[None])[0],q.get('search',[None])[0]))
                if p.path=='/api/analytics':return self.send(200,tracker.analytics())
                if p.path=='/api/plan':
                    rows=tracker.list(status='saved',kind=q.get('kind',[None])[0])
                    return self.send(200,plan(rows,int(q.get('minutes',['60'])[0]),int(q.get('days',['7'])[0])))
                if p.path=='/api/export.csv':return self.send(200,export_csv(tracker.list()).encode('utf-8-sig'),'text/csv; charset=utf-8')
                if p.path.startswith('/api/history/'):return self.send(200,tracker.history(int(p.path.split('/')[-1])))
                return self.send(404,{'error':'Not found'})
            except (ValueError,TypeError) as e:return self.send(400,{'error':str(e)})
        def do_POST(self):
            if not self.valid_host() or self.headers.get('X-OpportunityHub')!=secret:
                return self.send(403,{'error':'Invalid local request token'})
            origin=self.headers.get('Origin')
            if origin and origin!=f"http://{self.headers['Host']}":return self.send(403,{'error':'Invalid origin'})
            if self.headers.get_content_type()!='application/json':return self.send(415,{'error':'JSON required'})
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=524288:return self.send(400,{'error':'Invalid body length'})
                b=json.loads(self.rfile.read(length))
                if not isinstance(b,dict):raise ValueError('JSON object required')
                if self.path=='/api/profile':return self.send(200,discovery.save_profile(b))
                if self.path=='/api/discover':
                    try:
                        candidates=fetch_board(b.get('provider','greenhouse'),b['board'])
                        return self.send(200,candidates)
                    except (URLError,TimeoutError,OSError):return self.send(502,{'error':'Employer board unavailable; retry or check the board token'})
                if self.path=='/api/extract':
                    if b.get('ai') is True:
                        try:return self.send(200,suggest(b['candidate']))
                        except (OSError,TimeoutError):return self.send(502,{'error':'Local Ollama unavailable; use rule extraction instead'})
                    return self.send(200,draft(b['candidate']))
                if self.path=='/api/subscribe':
                    subscriptions.add(b['provider'],b['board']);return self.send(200,{'saved':True})
                if self.path=='/api/unsubscribe':
                    subscriptions.remove(b['provider'],b['board']);return self.send(200,{'removed':True})
                if self.path=='/api/refresh':return self.send(200,subscriptions.scan())
                if self.path=='/api/acknowledge':return self.send(200,{'acknowledged':acknowledge(discovery)})
                if self.path=='/api/review':
                    record=approve(b['record'],b.get('confirmed'))
                    return self.send(200,{'imported':discovery.import_catalog([record])})
                if self.path=='/api/catalog':return self.send(200,{'imported':discovery.import_catalog(b['records'])})
                if self.path=='/api/opportunities':
                    oid,created=tracker.add(b['company'],b['title'],b['url'],b.get('deadline'),b.get('kind','other'))
                    return self.send(201 if created else 200,{'id':oid,'created':created})
                if self.path=='/api/priority':
                    tracker.set_priority(b['id'],b['effort'],b['importance'])
                    return self.send(200,{'updated':True})
                if self.path=='/api/move':
                    if type(b['id']) is not int or not isinstance(b['status'],str):raise ValueError('Invalid transition')
                    return self.send(200,{'changed':tracker.transition(b['id'],b['status'])})
                return self.send(404,{'error':'Not found'})
            except (KeyError,TypeError,ValueError,UnicodeError) as e:
                return self.send(400,{'error':str(e)})
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='data/opportunities.db');p.add_argument('--port',type=int,default=8765);a=p.parse_args()
    Path(a.db).parent.mkdir(parents=True,exist_ok=True)
    with make_server(Tracker(a.db),a.port) as server:
        print(f'OpportunityHub: http://127.0.0.1:{server.server_port}')
        try:server.serve_forever()
        except KeyboardInterrupt:pass

if __name__=='__main__':main()
