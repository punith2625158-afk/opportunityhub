"""Local-first opportunity tracker with transactional status history."""
import argparse
import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

TRANSITIONS = {
    'saved': {'applied', 'withdrawn'},
    'applied': {'interview', 'rejected', 'withdrawn', 'offer'},
    'interview': {'offer', 'rejected', 'withdrawn'},
    'offer': {'accepted', 'rejected', 'withdrawn'},
    'accepted': set(), 'rejected': set(), 'withdrawn': set(),
}


def canonical_url(raw):
    if not isinstance(raw, str) or any(c.isspace() for c in raw.strip()):
        raise ValueError('URL must not contain whitespace')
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

    def add(self, company, title, url, deadline=None):
        company, title = company.strip(), title.strip()
        if not company or not title:
            raise ValueError('Company and title are required')
        url = canonical_url(url)
        deadline = date.fromisoformat(deadline).isoformat() if deadline else None
        with self.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            existing = c.execute('SELECT id FROM opportunities WHERE url=?', (url,)).fetchone()
            if existing:
                return existing['id'], False
            now = utc_now()
            result = c.execute('INSERT INTO opportunities(company,title,url,deadline,status,created_at) VALUES(?,?,?,?,?,?)',
                               (company,title,url,deadline,'saved',now))
            c.execute('INSERT INTO history(opportunity_id,old_status,new_status,changed_at) VALUES(?,?,?,?)',
                      (result.lastrowid,None,'saved',now))
            return result.lastrowid, True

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

    def list(self, status=None):
        if status is not None and status not in TRANSITIONS:
            raise ValueError('Unknown status')
        with self.connection() as c:
            sql = 'SELECT * FROM opportunities' + (' WHERE status=?' if status else '') + ' ORDER BY deadline IS NULL, deadline, id'
            return [dict(r) for r in c.execute(sql,(status,) if status else ())]

    def history(self, oid):
        with self.connection() as c:
            return [dict(r) for r in c.execute('SELECT * FROM history WHERE opportunity_id=? ORDER BY id',(oid,))]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', default='data/opportunities.db')
    sub = p.add_subparsers(dest='command', required=True)
    add = sub.add_parser('add'); add.add_argument('company'); add.add_argument('title'); add.add_argument('url'); add.add_argument('--deadline')
    listing = sub.add_parser('list'); listing.add_argument('--status', choices=TRANSITIONS)
    move = sub.add_parser('move'); move.add_argument('id',type=int); move.add_argument('status',choices=TRANSITIONS)
    hist = sub.add_parser('history'); hist.add_argument('id',type=int)
    a = p.parse_args(); Path(a.db).parent.mkdir(parents=True,exist_ok=True)
    tracker = Tracker(a.db)
    try:
        if a.command == 'add':
            oid, created = tracker.add(a.company,a.title,a.url,a.deadline); result = {'id':oid,'created':created}
        elif a.command == 'list': result = tracker.list(a.status)
        elif a.command == 'move': result = {'changed':tracker.transition(a.id,a.status)}
        else: result = tracker.history(a.id)
    except ValueError as e:
        p.error(str(e))
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
