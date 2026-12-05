const $=id=>document.getElementById(id);
let config, selected=null, sequence=0, displayed=new Map();
const el=(tag,txt,cls)=>{const x=document.createElement(tag);if(txt!==undefined)x.textContent=txt;if(cls)x.className=cls;return x;};
const title=s=>s[0].toUpperCase()+s.slice(1);
function option(value,label=title(value)){const e=el('option',label);e.value=value;return e;}
async function api(path,data){
  const opts=data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-OpportunityHub':config.token},body:JSON.stringify(data)};
  const res=await fetch(path,opts),json=await res.json();if(!res.ok)throw Error(json.error||'Request failed');return json;
}
function message(s){$('notice').textContent=s;}
async function history(id,name){
  selected=id;$('historyTitle').textContent=name;
  const row=displayed.get(id);$('priority').hidden=!row;if(row){$('effort').value=row.effort;$('importance').value=row.importance;}
  const rows=await api('/api/history/'+id);
  if(selected!==id)return;
  $('history').replaceChildren(...rows.map(r=>el('li',title(r.new_status)+' · '+new Date(r.changed_at).toLocaleString())));
}
async function refresh(){
  const run=++sequence,q=new URLSearchParams();
  for(const [key,id] of [['search','search'],['kind','kindFilter'],['status','statusFilter']])if($(id).value)q.set(key,$(id).value);
  const [rows,a]=await Promise.all([api('/api/opportunities?'+q),api('/api/analytics')]);if(run!==sequence)return;
  $('metrics').replaceChildren(...[['Total tracked',a.total],['In progress',a.states.applied+a.states.interview+a.states.offer],['Accepted',a.states.accepted],['Overdue saved',a.overdue]].map(([label,n])=>{const d=el('div',undefined,'metric');d.append(el('span',label),el('b',String(n)));return d;}));
  displayed=new Map(rows.map(r=>[r.id,r]));
  $('count').textContent=rows.length+' opportunities';
  $('rows').replaceChildren(...rows.map(r=>{
    const tr=el('tr'),name=el('td'),btn=el('button',r.title,'history-button');btn.onclick=()=>history(r.id,r.title).catch(e=>message(e.message));name.append(btn,el('small',r.company+' · '+title(r.kind)));
    const source=el('a','Source');source.href=r.url;source.target='_blank';source.rel='noopener noreferrer';name.append(source);
    const status=el('td');status.append(el('span',title(r.status),'status '+r.status));const next=el('td'),allowed=config.transitions[r.status]||[];
    if(allowed.length){const wrap=el('div',undefined,'next'),select=el('select');select.setAttribute('aria-label','Next status for '+r.title);select.append(...allowed.map(s=>option(s)));const save=el('button','Move');save.onclick=async()=>{save.disabled=true;try{await api('/api/move',{id:r.id,status:select.value});message('Status updated');await refresh();await history(r.id,r.title);}catch(e){message(e.message);}finally{save.disabled=false;}};wrap.append(select,save);next.append(wrap);}else next.textContent='Complete';
    tr.append(name,el('td',r.deadline||'—'),status,next);return tr;
  }));
  if(!rows.length){const tr=el('tr'),td=el('td','No matching opportunities.');td.colSpan=4;tr.append(td);$('rows').append(tr);}
  $('upcoming').replaceChildren(...(a.upcoming.length?a.upcoming.map(r=>el('li',r.title+' · '+r.deadline)):[el('li','No upcoming saved deadlines.')]));
  $('funnel').replaceChildren(...['saved','applied','interview','offer','accepted'].map(s=>{const d=el('div'),line=el('div',undefined,'stage');line.append(el('span',title(s)),el('b',String(a.reached[s])));const bar=el('progress');bar.max=Math.max(1,a.total);bar.value=a.reached[s];bar.setAttribute('aria-label',title(s)+' stage');d.append(line,bar);return d;}));
}
async function main(){
  config=await api('/api/config');$('kindFilter').append(...config.kinds.map(s=>option(s)));$('kindInput').append(...config.kinds.map(s=>option(s)));$('statusFilter').append(...Object.keys(config.transitions).map(s=>option(s)));
  for(const id of ['search','kindFilter','statusFilter'])$(id).addEventListener(id==='search'?'input':'change',()=>refresh().catch(e=>message(e.message)));
  $('create').onsubmit=async e=>{e.preventDefault();const b=e.target.querySelector('button');b.disabled=true;try{const data=Object.fromEntries(new FormData(e.target));const r=await api('/api/opportunities',data);message(r.created?'Opportunity saved':'Already saved — existing record retained');if(r.created)e.target.reset();await refresh();}catch(err){message(err.message);}finally{b.disabled=false;}};
  $('priority').onsubmit=async e=>{e.preventDefault();if(selected===null)return;try{await api('/api/priority',{id:selected,effort:Number($('effort').value),importance:Number($('importance').value)});message('Planning settings saved');await refresh();}catch(err){message(err.message);}};
  $('plan').onsubmit=async e=>{e.preventDefault();try{const p=await api('/api/plan?'+new URLSearchParams({minutes:$('minutes').value,days:$('days').value}));$('planSummary').textContent=p.selected.length+' applications · '+p.total_minutes+'/'+p.capacity+' minutes · importance '+p.total_importance+' · '+p.overdue.length+' overdue excluded · '+p.not_selected.length+' not selected';$('planRows').replaceChildren(...p.schedule.map(r=>el('li',r.date+' · '+r.title+' · '+r.minutes+' min')));}catch(err){message(err.message);}};
  await refresh();
}
main().catch(e=>message(e.message));
