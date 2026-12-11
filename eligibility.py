"""Fail-closed discovery with source-reviewed rules, not inferred eligibility."""
import argparse
import json
import math
import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from opportunityhub import Tracker, KINDS, canonical_url

NUMERIC={'age':(0,120),'study_year':(1,12),'graduation_year':(1900,2200),'cgpa':(0,10),'annual_income_inr':(0,10**10),'experience_months':(0,1200)}
TEXT={'country','state','degree','field','category'}
BOOLEAN={'first_generation','currently_enrolled','work_authorized'}
LIST={'skills','authorized_countries'}
FIELDS=set(NUMERIC)|TEXT|BOOLEAN|LIST
MODES={'remote','hybrid','onsite'}
MAX_AGE_DAYS=7

def clean(s):
    if not isinstance(s,str) or not s.strip() or len(s)>200:raise ValueError('Nonempty text required')
    return s.strip().casefold()

def day(s):
    if not isinstance(s,str):raise ValueError('ISO date required')
    d=date.fromisoformat(s)
    if d.isoformat()!=s:raise ValueError('ISO date required')
    return d

def field_value(field,value):
    if field in NUMERIC:
        low,high=NUMERIC[field]
        if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:raise ValueError('Invalid '+field)
        if field!='cgpa' and value!=int(value):raise ValueError('Integer required for '+field)
        return value
    if field in TEXT:return clean(value)
    if field in BOOLEAN:
        if type(value) is not bool:raise ValueError('Boolean required')
        return value
    if field in LIST:
        if not isinstance(value,list) or len(value)>100:raise ValueError('Invalid '+field)
        return sorted(set(clean(x) for x in value))
    raise ValueError('Unknown field')

def profile(data):
    if not isinstance(data,dict) or set(data)-FIELDS-{'kinds','modes','focus'}:raise ValueError('Unknown profile fields')
    p={k:field_value(k,v) for k,v in data.items() if k in FIELDS and v is not None}
    for key,allowed in [('kinds',set(KINDS)),('modes',MODES)]:
        values=data.get(key,[])
        if not isinstance(values,list) or any(not isinstance(v,str) or v not in allowed for v in values):raise ValueError('Invalid '+key)
        p[key]=sorted(set(values))
    focus=data.get('focus',[])
    if not isinstance(focus,list) or len(focus)>50:raise ValueError('Invalid focus preferences')
    p['focus']=sorted(set(clean(x) for x in focus))
    return p

def normalize_rule(r):
    if not isinstance(r,dict) or set(r)!={'field','op','value','evidence'}:raise ValueError('Rule requires field, op, value and evidence')
    field,op,value=r['field'],r['op'],r['value']
    if not isinstance(field,str) or field not in FIELDS:raise ValueError('Unsupported field')
    evidence=r['evidence']
    if not isinstance(evidence,str) or not evidence.strip() or len(evidence)>2000:raise ValueError('Source excerpt required')
    if op in ('min','max') and field in NUMERIC:value=field_value(field,value)
    elif op=='eq' and field not in LIST:value=field_value(field,value)
    elif op=='in' and field in TEXT and isinstance(value,list) and value and len(value)<=100:value=[field_value(field,v) for v in value]
    elif op=='has_all' and field in LIST:value=field_value(field,value)
    else:raise ValueError('Unsupported rule operator')
    return dict(field=field,op=op,value=value,evidence=evidence.strip())

def catalog_record(r):
    if not isinstance(r,dict):raise ValueError('Catalog record must be an object')
    required={'title','company','kind','url','mode','reviewed','checked_on','open','deadline','rules','source_evidence'}
    if not required<=set(r):raise ValueError('Incomplete catalog record')
    if r['kind'] not in KINDS or r['mode'] not in MODES|{'unknown','not_applicable'}:raise ValueError('Invalid kind or mode')
    if r['kind'] in ('job','internship') and r['mode']=='not_applicable':raise ValueError('Work mode required for jobs and internships (use unknown when not stated)')
    focus=r.get('focus',[])
    if not isinstance(focus,list) or len(focus)>50:raise ValueError('Invalid listing focus')
    focus=sorted(set(clean(x) for x in focus))
    if type(r['reviewed']) is not bool or type(r['open']) is not bool:raise ValueError('Review and open status must be boolean')
    if not isinstance(r['source_evidence'],str) or not r['source_evidence'].strip() or len(r['source_evidence'])>4000:raise ValueError('Source evidence required')
    if not isinstance(r['rules'],list) or len(r['rules'])>100:raise ValueError('Invalid rules')
    rules=[normalize_rule(x) for x in r['rules']]
    groups=r.get('any_of',[])
    if not isinstance(groups,list) or len(groups)>20:raise ValueError('Invalid alternative groups')
    if any(not isinstance(g,list) or not 1<=len(g)<=20 for g in groups):raise ValueError('Invalid alternative group')
    groups=[[normalize_rule(x) for x in g] for g in groups]
    source=r.get('source')
    if source is not None:
        if not isinstance(source,dict) or set(source)!={'provider','board','digest'} or source['provider'] not in ('greenhouse','lever','codeforces') or not isinstance(source['board'],str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',source['board']) or not isinstance(source['digest'],str) or not re.fullmatch(r'[a-f0-9]{64}',source['digest']):raise ValueError('Invalid source identity')
    for key in ('title','company'):clean(r[key])
    return dict(title=r['title'].strip(),company=r['company'].strip(),kind=r['kind'],url=canonical_url(r['url']),mode=r['mode'],focus=focus,reviewed=r['reviewed'],checked_on=day(r['checked_on']).isoformat(),open=r['open'],deadline=day(r['deadline']).isoformat() if r['deadline'] is not None else None,rules=rules,any_of=groups,source=source,source_evidence=r['source_evidence'].strip())

def evaluate(raw,p,today=None):
    r=catalog_record(raw);p=profile(p);today=today or date.today()
    fail=[];unknown=[];passed=[]
    age=(today-day(r['checked_on'])).days
    if not r['reviewed']:unknown.append('requirements not reviewed')
    if age<0 or age>MAX_AGE_DAYS:unknown.append('source review stale or future dated')
    if not r['open'] or (r['deadline'] and day(r['deadline'])<today):fail.append('closed or expired')
    if p['kinds'] and r['kind'] not in p['kinds']:fail.append('outside selected categories')
    if p['focus']:
        if not r['focus']:unknown.append('listing field not confirmed')
        elif not set(p['focus'])&set(r['focus']):fail.append('outside selected fields')
    if p['modes'] and r['mode']!='not_applicable':
        if r['mode']=='unknown':unknown.append('work mode not confirmed')
        elif r['mode'] not in p['modes']:fail.append('outside selected work modes')
    def check(rule):
        f,op,v=rule['field'],rule['op'],rule['value']
        if f=='work_authorized' or f not in p:return None
        x=p[f]
        return {'eq':lambda:x==v,'min':lambda:x>=v,'max':lambda:x<=v,'in':lambda:x in v,'has_all':lambda:set(v)<=set(x)}[op]()
    for rule in r['rules']:
        result=check(rule)
        if result is True:passed.append(rule)
        elif result is False:fail.append('requirement not met: '+rule['field'])
        else:unknown.append('missing or ambiguous profile: '+rule['field'])
    for group in r['any_of']:
        results=[check(rule) for rule in group]
        if True in results:passed.extend(rule for rule,result in zip(group,results) if result is True)
        elif all(result is False for result in results):fail.append('no alternative requirement met')
        else:unknown.append('alternative eligibility unresolved')
    status='ineligible' if fail else 'unverified' if unknown else 'eligible'
    return dict(status=status,failed=fail,unknown=unknown,passed=passed)

class Discovery:
    def __init__(self,tracker):
        self.tracker=tracker
        with tracker.connection() as c:
            c.executescript("CREATE TABLE IF NOT EXISTS discovery_profile(id INTEGER PRIMARY KEY CHECK(id=1),payload TEXT NOT NULL); CREATE TABLE IF NOT EXISTS discovery_catalog(url TEXT PRIMARY KEY,payload TEXT NOT NULL);")
    def save_profile(self,data):
        p=profile(data)
        with self.tracker.connection() as c:c.execute('INSERT OR REPLACE INTO discovery_profile VALUES(1,?)',(json.dumps(p),))
        return p
    def get_profile(self):
        with self.tracker.connection() as c:r=c.execute('SELECT payload FROM discovery_profile WHERE id=1').fetchone()
        return json.loads(r[0]) if r else None
    def import_catalog(self,records):
        if not isinstance(records,list) or len(records)>5000:raise ValueError('Expected up to 5000 records')
        validated=[catalog_record(r) for r in records]
        if len({r['url'] for r in validated})!=len(validated):raise ValueError('Duplicate catalog URLs')
        with self.tracker.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            c.executemany('INSERT OR REPLACE INTO discovery_catalog VALUES(?,?)',[(r['url'],json.dumps(r)) for r in validated])
        return len(validated)
    def matches(self,today=None):
        with self.tracker.connection() as c:
            c.execute('BEGIN')
            p=c.execute('SELECT payload FROM discovery_profile WHERE id=1').fetchone()
            records=[json.loads(r[0]) for r in c.execute('SELECT payload FROM discovery_catalog')]
        counts=dict(eligible=0,ineligible=0,unverified=0);results=[]
        if p is None:return dict(profile_required=True,matches=[],counts=counts)
        p=json.loads(p[0])
        today=today or date.today()
        for r in records:
            result=evaluate(r,p,today)
            counts[result['status']]+=1
            if result['status']=='eligible':results.append({**r,'matched_rules':result['passed']})
        results.sort(key=lambda r:(r['deadline'] is None,r['deadline'] or '',r['title'].casefold(),r['url']))
        return dict(profile_required=False,matches=results,counts=counts)

class NoSourceRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ValueError('Source redirects are not allowed')

def source_json(url):
    # Adapters construct fixed HTTPS endpoints; reject redirects rather than
    # trusting an unexpected destination or treating a partial response as current.
    opener=build_opener(ProxyHandler({}),NoSourceRedirect())
    with opener.open(Request(url,headers={'Accept':'application/json','User-Agent':'OpportunityHub/2.1'}),timeout=15) as response:
        body=response.read(12_000_001)
    if len(body)>12_000_000:raise ValueError('Source response too large')
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('Duplicate source JSON key')
            result[key]=value
        return result
    def invalid(value):raise ValueError('Invalid source JSON number')
    def finite(value):
        number=float(value)
        if not math.isfinite(number):raise ValueError('Invalid source JSON number')
        return number
    return json.loads(body,object_pairs_hook=pairs,parse_constant=invalid,parse_float=finite)

class PlainText(HTMLParser):
    BLOCKS={'p','div','li','br','h1','h2','h3','h4','tr','section','ul','ol'}
    def __init__(self):
        super().__init__(convert_charrefs=True);self.parts=[];self.hidden=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','template'):
            self.hidden.append(tag);return
        if not self.hidden and tag in self.BLOCKS:self.parts.append('\n')
    def handle_endtag(self,tag):
        if self.hidden:
            if tag==self.hidden[-1]:self.hidden.pop()
            return
        if tag in self.BLOCKS:self.parts.append('\n')
    def handle_data(self,data):
        if not self.hidden:self.parts.append(data)
    def text(self):
        return '\n'.join(' '.join(line.split()) for line in ''.join(self.parts).splitlines() if line.strip())

def greenhouse(board,fetch=None):
    """Retrieve public employer postings as review candidates, never as eligible matches."""
    if not isinstance(board,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',board):raise ValueError('Invalid Greenhouse board token')
    url='https://boards-api.greenhouse.io/v1/boards/'+board+'/jobs?content=true'
    payload=(fetch or source_json)(url)
    if not isinstance(payload,dict):raise ValueError('Invalid board response')
    jobs=payload.get('jobs')
    if not isinstance(jobs,list):raise ValueError('Invalid board response')
    if len(jobs)>5000:raise ValueError('Board exceeds supported size; no partial snapshot accepted')
    result=[]
    for j in jobs:
        if not isinstance(j,dict) or not j.get('title') or not j.get('absolute_url'):raise ValueError('Incomplete Greenhouse posting')
        content=j.get('content') or ''
        location=j.get('location') or {}
        if not isinstance(j['title'],str) or not isinstance(content,str) or not isinstance(location,dict):raise ValueError('Invalid Greenhouse posting fields')
        parser=PlainText();parser.feed(content)
        result.append(dict(title=j['title'],company=board,url=canonical_url(j['absolute_url']),location=location.get('name'),description=parser.text(),source_api=url,reviewed=False))
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='data/opportunities.db');sub=p.add_subparsers(dest='cmd',required=True)
    for name in ('profile','import'):
        cmd=sub.add_parser(name);cmd.add_argument('file')
    sub.add_parser('matches')
    g=sub.add_parser('discover');g.add_argument('board');g.add_argument('--output',required=True)
    a=p.parse_args()
    if a.cmd=='discover':
        candidates=greenhouse(a.board);output=Path(a.output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(candidates,indent=2),encoding='utf-8');print(json.dumps({'review_candidates':len(candidates),'published_matches':0}));return
    Path(a.db).parent.mkdir(parents=True,exist_ok=True)
    d=Discovery(Tracker(a.db))
    if a.cmd=='profile':result=d.save_profile(json.loads(Path(a.file).read_text(encoding='utf-8')))
    elif a.cmd=='import':result={'imported':d.import_catalog(json.loads(Path(a.file).read_text(encoding='utf-8')))}
    else:result=d.matches()
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
