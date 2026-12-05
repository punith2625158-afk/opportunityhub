"""Conservative extraction suggestions; unreviewed source text never becomes a match.

Recognizes a deliberately small grammar. Every other line remains unresolved,
including preferred qualifications, alternatives, and conditions. Reviewers must
read the complete original posting and confirm the resulting catalog record.
"""
import re
from datetime import date
from eligibility import catalog_record, normalize_rule
from opportunityhub import canonical_url

PATTERNS = [
    (r'(?:minimum|required) (?:cgpa|gpa)(?: of|:)?\s*(\d+(?:\.\d+)?)\s*(?:/|out of)\s*10', 'cgpa', 'min', float),
    (r'(?:cgpa|gpa) of at least (\d+(?:\.\d+)?)\s*(?:/|out of)\s*10', 'cgpa', 'min', float),
    (r'(?:minimum|at least) (\d+) months? (?:of )?(?:work )?experience(?: required)?', 'experience_months', 'min', int),
    (r'(?:minimum|at least) (\d+) years? (?:of )?(?:work )?experience(?: required)?', 'experience_months', 'min', lambda x:12*int(x)),
    (r'(?:minimum age|age at least)(?: of|:)?\s*(\d+)(?: years)?', 'age', 'min', int),
    (r'(?:maximum age|age at most)(?: of|:)?\s*(\d+)(?: years)?', 'age', 'max', int),
    (r'(?:graduation year|graduating in)(?::)?\s*(\d{4})', 'graduation_year', 'eq', int),
    (r'(?:minimum study year|study year at least)(?::)?\s*(\d+)', 'study_year', 'min', int),
    (r'(?:maximum annual family income|annual family income at most)(?: of|:)?\s*(?:inr|₹)\s*([\d,]+)', 'annual_income_inr', 'max', lambda x:int(x.replace(',',''))),
    (r'(?:must be currently enrolled|current enrollment required)', 'currently_enrolled', 'eq', lambda _:True),
]

def extract(description):
    if not isinstance(description,str) or len(description)>300_000:
        raise ValueError('Source description must be text under 300,000 characters')
    rules=[];unresolved=[];seen=set()
    for raw in description.splitlines():
        evidence=raw.strip()
        if not evidence:continue
        normalized=re.sub(r'^[•*\-]\s*','',evidence).strip().rstrip('.').strip()
        matched=False
        for pattern,field,op,convert in PATTERNS:
            m=re.fullmatch(pattern,normalized,re.I)
            if not m:continue
            try:
                value=convert(m.group(1) if m.lastindex else None)
                rule=normalize_rule(dict(field=field,op=op,value=value,evidence=evidence))
            except (ValueError,TypeError,OverflowError):
                break
            key=(field,op,value)
            if key not in seen:rules.append(rule);seen.add(key)
            matched=True;break
        if not matched:unresolved.append(evidence)
    return dict(rules=rules,unresolved=unresolved,review_required=True)

def draft(candidate,today=None):
    if not isinstance(candidate,dict):raise ValueError('Invalid candidate')
    source=candidate.get('description','')
    result=extract(source)
    # Title alone is insufficient to infer category, work mode, closing date or
    # work authorization. Reviewer explicitly confirms these fields.
    record=dict(title=candidate['title'],company=candidate['company'],
        url=canonical_url(candidate['url']),kind='other',mode='unknown',
        focus=[],any_of=[],source=candidate.get('source'),reviewed=False,checked_on=(today or date.today()).isoformat(),
        open=False,deadline=None,rules=result['rules'],
        source_evidence='Review required: verify eligibility, opening status and source details.')
    return dict(record=record,unresolved=result['unresolved'],source=source,
                review_required=True)

def approve(record,confirmed):
    if confirmed is not True:raise ValueError('Full official source review must be confirmed')
    if not isinstance(record,dict):raise ValueError('Invalid reviewed record')
    if record.get('open') is not True:raise ValueError('Confirm listing is currently open')
    if record.get('kind')=='other' or record.get('mode')=='unknown':
        raise ValueError('Confirm category and work mode before publishing')
    if not isinstance(record.get('source_evidence'),str) or record['source_evidence'].startswith('Review required:'):
        raise ValueError('Replace draft evidence with reviewed source evidence')
    # checked_on is the review date, not the fetch date. Existing evaluator
    # enforces freshness, explicit profile conditions and deadlines.
    return catalog_record({**record,'reviewed':True,'checked_on':date.today().isoformat()})
