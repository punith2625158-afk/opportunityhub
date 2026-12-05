"""Persist source subscriptions and review candidates, never publish raw listings."""
import json,re
from sources import PROVIDERS,fetch_board,refresh_sources

class Subscriptions:
    def __init__(self,discovery):
        self.discovery=discovery
        with discovery.tracker.connection() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS discovery_boards(provider TEXT,board TEXT,PRIMARY KEY(provider,board));
            CREATE TABLE IF NOT EXISTS discovery_candidates(provider TEXT,board TEXT,url TEXT,payload TEXT,PRIMARY KEY(provider,board,url));
            """)
    def add(self,provider,board):
        if provider not in PROVIDERS or not isinstance(board,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',board) or (provider=='codeforces' and board!='public'):
            raise ValueError('Invalid source subscription')
        with self.discovery.tracker.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT count(*) FROM discovery_boards').fetchone()[0]>=20 and not c.execute('SELECT 1 FROM discovery_boards WHERE provider=? AND board=?',(provider,board)).fetchone():raise ValueError('Maximum 20 subscribed boards')
            c.execute('INSERT OR IGNORE INTO discovery_boards VALUES(?,?)',(provider,board))
    def list(self):
        with self.discovery.tracker.connection() as c:return [dict(r) for r in c.execute('SELECT provider,board FROM discovery_boards ORDER BY provider,board')]
    def remove(self,provider,board):
        with self.discovery.tracker.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM discovery_boards WHERE provider=? AND board=?',(provider,board))
            c.execute('DELETE FROM discovery_candidates WHERE provider=? AND board=?',(provider,board))
    def candidates(self,provider,board):
        with self.discovery.tracker.connection() as c:
            return [json.loads(r[0]) for r in c.execute('SELECT payload FROM discovery_candidates WHERE provider=? AND board=? ORDER BY url',(provider,board))]
    def scan(self,fetcher=fetch_board):
        cache={};errors=[]
        def cached(provider,board):
            key=(provider,board)
            if key not in cache:
                try:cache[key]=fetcher(provider,board)
                except (OSError,ValueError,TypeError,KeyError,OverflowError) as e:cache[key]=e
            if isinstance(cache[key],Exception):raise cache[key]
            return cache[key]
        count=0
        for entry in self.list():
            provider,board=entry['provider'],entry['board']
            try:rows=cached(provider,board)
            except (OSError,ValueError,TypeError,KeyError,OverflowError):rows=[];errors.append(provider+'/'+board)
            with self.discovery.tracker.connection() as c:
                c.execute('BEGIN IMMEDIATE')
                if not c.execute('SELECT 1 FROM discovery_boards WHERE provider=? AND board=?',(provider,board)).fetchone():continue
                c.execute('DELETE FROM discovery_candidates WHERE provider=? AND board=?',(provider,board))
                c.executemany('INSERT INTO discovery_candidates VALUES(?,?,?,?)',[(provider,board,r['url'],json.dumps(r)) for r in rows])
                count+=len(rows)
        return dict(candidates=count,errors=errors,refresh=refresh_sources(self.discovery,cached))
