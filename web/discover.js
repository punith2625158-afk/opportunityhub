const $=id=>document.getElementById(id);
let config;
const e=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
async function api(path,data){const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-OpportunityHub':config.token},body:JSON.stringify(data)});const j=await r.json();if(!r.ok)throw Error(j.error||'Request failed');return j;}
function notice(t){$('notice').textContent=t;}
async function refresh(){
  const result=await api('/api/matches');
  $('summary').textContent=result.profile_required?'Save your profile to begin.':result.matches.length+' eligible matches. '+(result.counts.ineligible+result.counts.unverified)+' listings hidden.';
  $('matches').replaceChildren();
  for(const r of result.matches){
    const article=e('article');article.className='panel';
    article.append(e('h2',r.title),e('p',r.company+' · '+r.kind+' · '+r.mode),e('p','Deadline: '+(r.deadline||'No fixed date in reviewed source')+' · reviewed '+r.checked_on),e('p',r.source_evidence));
    const list=e('ul');for(const rule of r.matched_rules)list.append(e('li',rule.field+' — '+rule.evidence));article.append(list);
    const a=e('a','Official source');a.href=r.url;a.target='_blank';a.rel='noopener noreferrer';article.append(a,document.createTextNode(' '));
    const save=e('button','Save to tracker');save.onclick=async()=>{try{await api('/api/opportunities',{company:r.company,title:r.title,url:r.url,deadline:r.deadline,kind:r.kind});notice('Saved to your tracker');}catch(err){notice(err.message);}};article.append(save);$('matches').append(article);
  }
  if(!result.matches.length)$('matches').append(e('p','No confirmed matches yet. Add profile details or import a freshly reviewed source catalog.'));
}
async function main(){
  config=await api('/api/config');const p=await api('/api/profile');
  const form=$('profile');
  if(p)for(const [k,v] of Object.entries(p)){const input=form.elements.namedItem(k);if(!input)continue;if(input.multiple){for(const opt of input.options)opt.selected=v.includes(opt.value);}else input.value=Array.isArray(v)?v.join(', '):String(v);}
  form.onsubmit=async ev=>{ev.preventDefault();try{
    const data={},fd=new FormData(form),nums=['age','study_year','graduation_year','cgpa','annual_income_inr','experience_months'],bools=['first_generation','currently_enrolled','work_authorized'];
    for(const [k,v] of fd){if(k==='kinds'||k==='modes'||!v.trim())continue;data[k]=nums.includes(k)?Number(v):bools.includes(k)?v==='true':['skills','authorized_countries','focus'].includes(k)?v.split(',').map(x=>x.trim()).filter(Boolean):v;}
    data.kinds=fd.getAll('kinds');data.modes=fd.getAll('modes');await api('/api/profile',data);notice('Profile saved locally');await refresh();
  }catch(err){notice(err.message);}};
  $('discover').onsubmit=async ev=>{ev.preventDefault();const b=ev.target.querySelector('button');b.disabled=true;try{const result=await api('/api/discover',{board:$('board').value});const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));const a=e('a');a.href=url;a.download='review-candidates.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);notice(result.length+' raw candidates downloaded for review; none automatically published.');}catch(err){notice(err.message);}finally{b.disabled=false;}};
  $('import').onclick=async()=>{try{const file=$('catalog').files[0];if(!file)throw Error('Select a JSON catalog');if(file.size>16000)throw Error('Use CLI import for files larger than 16 KB');const records=JSON.parse(await file.text());const r=await api('/api/catalog',{records});notice(r.imported+' reviewed-source records imported');await refresh();}catch(err){notice(err.message);}};
  await refresh();
}
main().catch(err=>notice(err.message));
