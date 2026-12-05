"""Local alerts derived only from currently eligible listings."""
from datetime import date,timedelta

def alerts(discovery,today=None):
    today=today or date.today()
    r=discovery.matches(today)
    with discovery.tracker.connection() as c:
        c.execute('CREATE TABLE IF NOT EXISTS discovery_seen(url TEXT PRIMARY KEY)')
        seen={x[0] for x in c.execute('SELECT url FROM discovery_seen')}
    return dict(new=[x for x in r['matches'] if x['url'] not in seen],due=[x for x in r['matches'] if x['deadline'] and today.isoformat()<=x['deadline']<=(today+timedelta(days=7)).isoformat()])

def acknowledge(discovery):
    current=discovery.matches()['matches']
    with discovery.tracker.connection() as c:
        c.execute('CREATE TABLE IF NOT EXISTS discovery_seen(url TEXT PRIMARY KEY)')
        c.executemany('INSERT OR IGNORE INTO discovery_seen VALUES(?)',[(r['url'],) for r in current])
    return len(current)
