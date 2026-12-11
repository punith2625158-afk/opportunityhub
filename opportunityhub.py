"""Local-first opportunity tracker with transactional status history."""
import argparse
import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

KINDS = ('internship', 'job', 'scholarship', 'competition', 'training', 'other')
ACTIVE = ('saved', 'applied', 'interview', 'offer')
TRANSITIONS = {
    'saved': {'applied', 'withdrawn'},
    'applied': {'interview', 'rejected', 'withdrawn', 'offer'},
    'interview': {'offer', 'rejected', 'withdrawn'},
    'offer': {'accepted', 'rejected', 'withdrawn'},
    'accepted': set(), 'rejected': set(), 'withdrawn': set(),
}


def canonical_url(raw):
    if not isinstance(raw, str) or len(raw)>4096 or any(ord(c)<32 or ord(c)==127 for c in raw) or '\\' in raw or any(c.isspace() for c in raw.strip()):
        raise ValueError('URL must not contain whitespace, controls or backslashes')
    p = urlsplit(raw.strip())
    if p.scheme not in ('http', 'https') or not p.hostname or p.username is not None or p.password is not None:
        raise ValueError('Provide an HTTP(S) opportunity URL without credentials')
    host = p.hostname.lower()
    if ':' in host:
        host = '[' + host + ']'
    port = p.port
    if port is not None and port != {'http': 80, 'https': 443}[p.scheme]:
        host += ':' + str(port)
    # Query parameters may identify different vacancies; preserve them verbatim.
    return urlunsplit((p.scheme, host, p.path or '/', p.query, ''))


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


class Tracker:
    def __init__(self, path):
        self.path = str(path)
        with self.connection() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS opportunities (
                id INTEGER PRIMARY KEY, company TEXT NOT NULL, title TEXT NOT NULL,
                url TEXT NOT NULL UNIQUE, deadline TEXT, status TEXT NOT NULL,
                created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY, opportunity_id INTEGER NOT NULL REFERENCES opportunities(id),
                old_status TEXT, new_status TEXT NOT NULL, changed_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS status_deadline ON opportunities(status, deadline);
            CREATE INDEX IF NOT EXISTS history_opportunity ON history(opportunity_id,id);
            ''')
            c.execute('BEGIN IMMEDIATE')
            if 'kind' not in {r['name'] for r in c.execute('PRAGMA table_info(opportunities)')}:
                c.execute("ALTER TABLE opportunities ADD COLUMN kind TEXT NOT NULL DEFAULT 'other'")
            columns={r['name'] for r in c.execute('PRAGMA table_info(opportunities)')}
            if 'effort' not in columns:
                c.execute("ALTER TABLE opportunities ADD COLUMN effort INTEGER NOT NULL DEFAULT 30")
            if 'importance' not in columns:
                c.execute("ALTER TABLE opportunities ADD COLUMN importance INTEGER NOT NULL DEFAULT 3")
            c.execute('CREATE INDEX IF NOT EXISTS kind_status ON opportunities(kind,status)')

    @contextmanager
    def connection(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        try:
            with c:
                yield c
        finally:
            c.close()

    def add(self, company, title, url, deadline=None, kind='other'):
        if not isinstance(company,str) or not isinstance(title,str) or kind not in KINDS:
            raise ValueError('Invalid organization, title or opportunity type')
        company, title = company.strip(), title.strip()
        if not company or not title or len(company)>160 or len(title)>200:
            raise ValueError('Company and title are required')
        url = canonical_url(url)
        if deadline is not None and not isinstance(deadline,str): raise ValueError('Deadline must be an ISO date')
        deadline = date.fromisoformat(deadline).isoformat() if deadline else None
        with self.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            existing = c.execute('SELECT id FROM opportunities WHERE url=?', (url,)).fetchone()
            if existing:
                return existing['id'], False
            now = utc_now()
            result = c.execute('INSERT INTO opportunities(company,title,url,deadline,status,created_at,kind) VALUES(?,?,?,?,?,?,?)',
                               (company,title,url,deadline,'saved',now,kind))
            c.execute('INSERT INTO history(opportunity_id,old_status,new_status,changed_at) VALUES(?,?,?,?)',
                      (result.lastrowid,None,'saved',now))
            return result.lastrowid, True

    def set_priority(self, oid, effort, importance):
        if type(oid) is not int or type(effort) is not int or not 5<=effort<=480 or type(importance) is not int or not 1<=importance<=10:
            raise ValueError('Effort must be 5–480 minutes and importance 1–10')
        with self.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            result=c.execute('UPDATE opportunities SET effort=?,importance=? WHERE id=?',(effort,importance,oid))
            if result.rowcount!=1: raise ValueError('Unknown opportunity')

    def transition(self, oid, new_status):
        with self.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT status FROM opportunities WHERE id=?',(oid,)).fetchone()
            if not row:
                raise ValueError('Unknown opportunity')
            old = row['status']
            if new_status == old:
                return False
            if new_status not in TRANSITIONS[old]:
                raise ValueError(f'Invalid transition: {old} -> {new_status}')
            c.execute('UPDATE opportunities SET status=? WHERE id=?',(new_status,oid))
            c.execute('INSERT INTO history(opportunity_id,old_status,new_status,changed_at) VALUES(?,?,?,?)',
                      (oid,old,new_status,utc_now()))
            return True

    def list(self, status=None, kind=None, search=None):
        if status is not None and status not in TRANSITIONS:
            raise ValueError('Unknown status')
        if kind is not None and kind not in KINDS:
            raise ValueError('Unknown opportunity type')
        clauses, args = [], []
        if status:
            clauses.append('status=?'); args.append(status)
        if kind:
            clauses.append('kind=?'); args.append(kind)
        if search:
            if not isinstance(search,str) or len(search)>200: raise ValueError('Invalid search')
            clauses.append('(instr(lower(company),lower(?))>0 OR instr(lower(title),lower(?))>0)')
            args.extend([search,search])
        sql='SELECT * FROM opportunities'+(' WHERE '+' AND '.join(clauses) if clauses else '')+' ORDER BY deadline IS NULL, deadline, id'
        with self.connection() as c:
            return [dict(r) for r in c.execute(sql,args)]

    def analytics(self, today=None):
        today = today or date.today()
        if not isinstance(today,date): raise ValueError('today must be a date')
        with self.connection() as c:
            c.execute('BEGIN')
            states={k:0 for k in TRANSITIONS}
            states.update(dict(c.execute('SELECT status,count(*) FROM opportunities GROUP BY status').fetchall()))
            kinds={k:0 for k in KINDS}
            kinds.update(dict(c.execute('SELECT kind,count(*) FROM opportunities GROUP BY kind').fetchall()))
            # Each stage counts distinct opportunities that actually entered it.
            reached={k:0 for k in TRANSITIONS}
            reached.update(dict(c.execute('SELECT new_status,count(DISTINCT opportunity_id) FROM history GROUP BY new_status').fetchall()))
            upcoming=[dict(r) for r in c.execute("SELECT * FROM opportunities WHERE status='saved' AND deadline BETWEEN ? AND ? ORDER BY deadline,id",(today.isoformat(),(today+timedelta(days=7)).isoformat()))]
            overdue=c.execute("SELECT count(*) FROM opportunities WHERE status='saved' AND deadline<?",(today.isoformat(),)).fetchone()[0]
        return dict(total=sum(states.values()),states=states,kinds=kinds,reached=reached,upcoming=upcoming,overdue=overdue,as_of=today.isoformat())

    def history(self, oid):
        with self.connection() as c:
            return [dict(r) for r in c.execute('SELECT * FROM history WHERE opportunity_id=? ORDER BY id',(oid,))]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', default='data/opportunities.db')
    sub = p.add_subparsers(dest='command', required=True)
    add = sub.add_parser('add'); add.add_argument('company'); add.add_argument('title'); add.add_argument('url'); add.add_argument('--deadline'); add.add_argument('--kind',choices=KINDS,default='other')
    listing = sub.add_parser('list'); listing.add_argument('--status', choices=TRANSITIONS); listing.add_argument('--kind',choices=KINDS); listing.add_argument('--search')
    sub.add_parser('analytics')
    move = sub.add_parser('move'); move.add_argument('id',type=int); move.add_argument('status',choices=TRANSITIONS)
    hist = sub.add_parser('history'); hist.add_argument('id',type=int)
    a = p.parse_args(); Path(a.db).parent.mkdir(parents=True,exist_ok=True)
    tracker = Tracker(a.db)
    try:
        if a.command == 'add':
            oid, created = tracker.add(a.company,a.title,a.url,a.deadline,a.kind); result = {'id':oid,'created':created}
        elif a.command == 'list': result = tracker.list(a.status,a.kind,a.search)
        elif a.command == 'analytics': result = tracker.analytics()
        elif a.command == 'move': result = {'changed':tracker.transition(a.id,a.status)}
        else: result = tracker.history(a.id)
    except ValueError as e:
        p.error(str(e))
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
