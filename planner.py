"""Exact finite-horizon application selection under a divisible daily time budget."""
from datetime import date,timedelta
import csv
import io

def plan(rows, daily_minutes=60, days=7, today=None):
    if type(daily_minutes) is not int or not 5<=daily_minutes<=480 or type(days) is not int or not 1<=days<=14:
        raise ValueError('Daily minutes must be 5–480 and horizon 1–14 days')
    today=today or date.today()
    candidates=[];overdue=[]
    for row in rows:
        if row['status']!='saved':continue
        deadline=date.fromisoformat(row['deadline']) if row['deadline'] else today+timedelta(days=days-1)
        offset=(deadline-today).days
        if offset<0:
            overdue.append(row['id']);continue
        candidates.append((min(offset+1,days)*daily_minutes,row))
    if len(candidates)>250: raise ValueError('Planner supports at most 250 saved opportunities; narrow the list first')
    candidates.sort(key=lambda x:(x[0],x[1]['id']))
    capacity=days*daily_minutes
    # DP maps total scheduled minutes to (value, selected indices).
    # Deadline order makes each prefix capacity constraint sufficient for
    # feasibility when work can be split across days and all tasks are ready.
    dp={0:(0,())}
    for i,(limit,row) in enumerate(candidates):
        effort,importance=row['effort'],row['importance']
        if type(effort) is not int or not 5<=effort<=480 or type(importance) is not int or not 1<=importance<=10:
            raise ValueError('Invalid stored priority')
        for used,(value,chosen) in list(dp.items()):
            total=used+effort
            if total>limit:continue
            score=value+importance
            if total not in dp or score>dp[total][0]:
                dp[total]=(score,chosen+(i,))
    used,(value,chosen)=max(dp.items(),key=lambda x:(x[1][0],-x[0]))
    schedule=[];cursor=0
    for i in chosen:
        _,row=candidates[i];remaining=row['effort']
        while remaining:
            day=cursor//daily_minutes
            chunk=min(remaining,daily_minutes-cursor%daily_minutes)
            schedule.append(dict(id=row['id'],title=row['title'],date=(today+timedelta(days=day)).isoformat(),minutes=chunk))
            cursor+=chunk;remaining-=chunk
    selected=[candidates[i][1]['id'] for i in chosen]
    selected_set=set(selected)
    return dict(selected=selected,not_selected=[r['id'] for _,r in candidates if r['id'] not in selected_set],overdue=overdue,total_minutes=used,total_importance=value,capacity=capacity,schedule=schedule,as_of=today.isoformat())

def export_csv(rows):
    """Escape spreadsheet formula prefixes, including leading whitespace/control chars."""
    def safe(v):
        s='' if v is None else str(v)
        return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r','\n')) else s
    out=io.StringIO(newline='')
    writer=csv.writer(out)
    keys=('id','company','title','kind','url','deadline','status','effort','importance','created_at')
    writer.writerow(keys)
    for row in rows:writer.writerow([safe(row.get(k)) for k in keys])
    return out.getvalue()
