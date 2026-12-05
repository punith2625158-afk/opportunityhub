"""Public source adapters; retrieval is not eligibility verification."""
import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from eligibility import greenhouse, PlainText
from opportunityhub import canonical_url

PROVIDERS=('greenhouse','lever','codeforces')
def get_json(url):
    with urlopen(Request(url,headers={'Accept':'application/json','User-Agent':'OpportunityHub/2.0'}),timeout=15) as response:
        data=response.read(12_000_001)
    if len(data)>12_000_000:raise ValueError('Source response too large')
    return json.loads(data)

def plain(html):
    parser=PlainText();parser.feed(html or '');return parser.text()

def fetch_board(provider,board,fetch=None):
    if provider not in PROVIDERS or not isinstance(board,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',board):raise ValueError('Invalid source')
    fetch=fetch or get_json
    if provider=='greenhouse':
        rows=greenhouse(board,fetch)
    elif provider=='lever':
        url='https://api.lever.co/v0/postings/'+board+'?mode=json'
        data=fetch(url)
        if not isinstance(data,list):raise ValueError('Invalid Lever response')
        rows=[]
        for j in data:
            if not isinstance(j,dict) or not j.get('text') or not j.get('hostedUrl'):raise ValueError('Incomplete Lever posting')
            parts=[j.get('descriptionPlain') or plain(j.get('description'))]
            for section in j.get('lists',[]):parts.extend([section.get('text',''),plain(section.get('content'))])
            parts.append(j.get('additionalPlain') or plain(j.get('additional')))
            rows.append(dict(title=j['text'],company=board,url=canonical_url(j['hostedUrl']),location=(j.get('categories') or {}).get('location'),description='\n'.join(parts),source_api=url,reviewed=False))
    else:
        if board!='public':raise ValueError('Codeforces board must be public')
        url='https://codeforces.com/api/contest.list?gym=false'
        data=fetch(url)
        if not isinstance(data,dict) or data.get('status')!='OK' or not isinstance(data.get('result'),list):raise ValueError('Invalid Codeforces response')
        rows=[]
        for j in data['result']:
            if j.get('phase')!='BEFORE':continue
            start=datetime.fromtimestamp(j['startTimeSeconds'],timezone.utc).isoformat()
            rows.append(dict(title=j['name'],company='Codeforces',url='https://codeforces.com/contest/'+str(int(j['id'])),location='Online',description='Scheduled start (UTC): '+start+'\nVerify registration status and contest-specific eligibility on the official page.',source_api=url,reviewed=False))
    if len(rows)>5000:raise ValueError('Board exceeds supported size; no partial snapshot accepted')
    if len({r['url'] for r in rows})!=len(rows):raise ValueError('Duplicate source URLs')
    for r in rows:
        snapshot={k:r.get(k) for k in ('title','company','url','location','description')}
        r['source']=dict(provider=provider,board=board,digest=hashlib.sha256(json.dumps(snapshot,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
    return rows

def refresh_sources(discovery,fetcher=fetch_board):
    """Never extend human-review freshness; invalidate changed or missing source records.

    A failed fetch withholds linked records rather than silently treating the
    cached listing as current. No external network calls inside transactions.
    """
    with discovery.tracker.connection() as c:
        original=[(r[0],r[1],json.loads(r[1])) for r in c.execute('SELECT url,payload FROM discovery_catalog')]
    keys={(r['source']['provider'],r['source']['board']) for _,_,r in original if r.get('source')}
    if len(keys)>20:raise ValueError('Refresh supports up to 20 distinct boards')
    snapshots={};errors=[]
    for key in sorted(keys):
        try:snapshots[key]={r['url']:r['source']['digest'] for r in fetcher(*key)}
        except (OSError,ValueError,TypeError,KeyError,OverflowError):snapshots[key]=None;errors.append('/'.join(key))
    result=dict(boards=len(keys),unchanged=0,changed=0,missing=0,unavailable=0,concurrent_skipped=0,errors=errors)
    with discovery.tracker.connection() as c:
        c.execute('BEGIN IMMEDIATE')
        for url,old,r in original:
            s=r.get('source')
            if not s:continue
            snapshot=snapshots[(s['provider'],s['board'])]
            if snapshot is None:reason='unavailable'
            elif url not in snapshot:reason='missing'
            elif snapshot[url]!=s['digest']:reason='changed'
            else:result['unchanged']+=1;continue
            r['reviewed']=False
            if reason=='missing':r['open']=False
            updated=c.execute('UPDATE discovery_catalog SET payload=? WHERE url=? AND payload=?',(json.dumps(r),url,old))
            result[reason if updated.rowcount else 'concurrent_skipped']+=1
    return result
