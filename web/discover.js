const $=id=>document.getElementById(id);
let config, candidates=[], boards=[];
const e=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
async function api(path,data){const r=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-OpportunityHub':config.token},body:JSON.stringify(data)});const j=await r.json();if(!r.ok)throw Error(j.error||'Request failed');return j;}
function notice(t){$('notice').textContent=t;}
async function refresh(){
  const [result,notices]=await Promise.all([api('/api/matches'),api('/api/alerts')]);
  $('alerts').textContent=notices.new.length+' new eligible matches · '+notices.due.length+' deadlines within 7 days';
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
  $('discover').onsubmit=async ev=>{
    ev.preventDefault();const b=ev.target.querySelector('button');b.disabled=true;
    try{
      candidates=await api('/api/discover',{provider:$('provider').value,board:$('board').value});$('reviewPanel').hidden=true;
      $('candidate').replaceChildren(e('option','Select a posting'));$('candidate').firstChild.value='';
      candidates.forEach((r,i)=>{const opt=e('option',r.title+' · '+(r.location||'Unknown location'));opt.value=String(i);$('candidate').append(opt);});
      $('candidateCount').textContent=candidates.length+' source candidates, not verified matches.';
      notice('Source candidates fetched. Choose a posting to review.');
    }catch(err){notice(err.message);}finally{b.disabled=false;}
  };
  async function showDraft(c){
    const d=await api('/api/extract',{candidate:c,ai:$('useAI').checked});
    $('reviewText').textContent=d.source;$('unresolved').textContent=d.unresolved.join('\n');
    $('reviewRecord').value=JSON.stringify(d.record,null,2);$('reviewSource').href=d.record.url;
    $('confirmed').checked=false;$('reviewPanel').hidden=false;
    notice(d.record.rules.length+' suggested rules; full review required.');
  }
  $('manualDraft').onclick=async()=>{try{await showDraft({title:$('manualTitle').value,company:$('manualCompany').value,url:$('manualUrl').value,description:$('manualText').value});}catch(err){notice(err.message);}};
  async function loadBoards(){
    boards=await api('/api/boards');
    $('savedBoards').replaceChildren(e('option','Select a saved source'));$('savedBoards').firstChild.value='';
    boards.forEach((b,i)=>{const opt=e('option',b.provider+' / '+b.board);opt.value=String(i);$('savedBoards').append(opt);});
  }
  function selectedBoard(){if($('savedBoards').value==='')throw Error('Select a saved source');return boards[Number($('savedBoards').value)];}
  $('subscribe').onclick=async()=>{try{await api('/api/subscribe',{provider:$('provider').value,board:$('board').value});await loadBoards();notice('Source saved. Refresh to scan it.');}catch(err){notice(err.message);}};
  $('removeBoard').onclick=async()=>{try{await api('/api/unsubscribe',selectedBoard());await loadBoards();notice('Subscription removed');}catch(err){notice(err.message);}};
  $('loadCandidates').onclick=async()=>{try{
    candidates=await api('/api/candidates?'+new URLSearchParams(selectedBoard()));
    $('reviewPanel').hidden=true;$('candidate').replaceChildren(e('option','Select a posting'));$('candidate').firstChild.value='';
    candidates.forEach((r,i)=>{const opt=e('option',r.title+' · '+(r.location||'Unknown location'));opt.value=String(i);$('candidate').append(opt);});
    $('candidateCount').textContent=candidates.length+' scanned candidates for review';
  }catch(err){notice(err.message);}};
  $('refreshSources').onclick=async()=>{const b=$('refreshSources');b.disabled=true;try{const r=await api('/api/refresh',{});notice(r.candidates+' review candidates · '+(r.refresh.changed+r.refresh.missing+r.refresh.unavailable)+' reviewed records withheld · '+r.errors.length+' source failures');await refresh();}catch(err){notice(err.message);}finally{b.disabled=false;}};
  $('ack').onclick=async()=>{try{await api('/api/acknowledge',{});await refresh();}catch(err){notice(err.message);}};
  $('extract').onclick=async()=>{
    try{
      if($('candidate').value==='')throw Error('Choose a posting');
      const c=candidates[Number($('candidate').value)];
      // Send only fields used by extractor, not the user's personal profile.
      await showDraft(c);
    }catch(err){notice(err.message);}
  };
  $('publish').onclick=async()=>{
    try{
      if(!$('confirmed').checked)throw Error('Confirm full source review first');
      await api('/api/review',{record:JSON.parse($('reviewRecord').value),confirmed:true});
      $('reviewPanel').hidden=true;notice('Reviewed listing saved; only eligible profiles will see it.');await refresh();
    }catch(err){notice(err.message);}
  };
  $('import').onclick=async()=>{try{const file=$('catalog').files[0];if(!file)throw Error('Select a JSON catalog');if(file.size>500000)throw Error('Use CLI import for files larger than 500 KB');const records=JSON.parse(await file.text());const r=await api('/api/catalog',{records});notice(r.imported+' reviewed-source records imported');await refresh();}catch(err){notice(err.message);}};
  await loadBoards();await refresh();
}
main().catch(err=>notice(err.message));
