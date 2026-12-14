const $=id=>document.getElementById(id)
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const date=v=>v?new Date(v).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}):'—'
const label={active:'Active',open:'Open',done:'Completed',completed:'Completed',parked:'Parked',unavailable:'Unavailable',focus:'Focus'}
const badge=s=>`<span class="badge ${Object.hasOwn(label,s)?s:''}">${esc(Object.hasOwn(label,s)?label[s]:s)}</span>`
let data=[],selected,task,activity=false,previous,monitoring=false,report
function timeline(items){
 return items.sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at)||b.revision-a.revision).map(c=>`
 <article><time>${date(c.created_at)}</time><b>${esc(c.key)} ${esc(c.event)} · #${esc(c.revision)}</b>
 <div>${esc(c.summary)}</div>${c.next_action?`<small>Next · ${esc(c.next_action)}</small>`:''}</article>`).join('')||'No checkpoints yet.'
}
function detail(p){
 if(!p.frames)return '<p>Check the registered folder, project root and state file.</p>'
 const get=id=>p.frames.find(f=>f.id===id)
 const f=get(task)||get(p.head)
 const children=id=>p.frames.filter(x=>x.parent_frame_id===id).map(x=>`
 <li><button data-task="${esc(x.id)}" aria-pressed="${x===f}">${esc(x.goal)}
 ${badge(x.id===p.head&&p.status==='active'?'focus':x.status)}</button>
 <ul>${children(x.id)}</ul></li>`).join('')
 const parents=[]
 for(let a=get(f.parent_frame_id);a;a=get(a.parent_frame_id))parents.push(a)
 const files=p.files.filter(a=>a.frame_id===f.id)
 const history=p.history.filter(c=>c.frame_id===f.id)
 const field=(title,value)=>value?`<h3>${title}</h3><div>${esc(value)}</div>`:''
 return `<section><aside><h2>Task tree</h2><ul>${children(null)}</ul></aside>
 <div class="detail"><h2>${esc(f.goal)}</h2>
 ${field('Completion criteria',f.done_when)}
 ${field('Result',f.result)}
 ${['completed','done'].includes(f.status)?'':`<div class="next">${field(f.status==='parked'?'Resume here':'Next action',f.resume_at)}</div>`}
 ${parents.map(a=>field('Return to '+a.goal,a.resume_at)).join('')}
 <details><summary>Artifacts (${files.length})</summary>${files.map(a=>`<p>${esc(a.actual_uri||a.target_uri)} · ${esc(a.status)}</p>`).join('')||'No artifacts recorded for this task.'}</details>
 <details><summary>Checkpoints (${history.length})</summary>${timeline(history)}</details></div></section>`
}
function render(reset=false){
 $('projects').setAttribute('aria-pressed',!activity&&!monitoring)
 $('monitor').setAttribute('aria-pressed',monitoring)
 $('activity').setAttribute('aria-pressed',activity)
 const focus=document.activeElement
 const opened=[...document.querySelectorAll('details')].map(d=>d.open)
 $('view').innerHTML=monitoring?monitorView():activity?
 '<h1>Checkpoint history</h1>'+timeline(data.flatMap(p=>(p.history||[]).map(c=>({...c,key:p.key})))) :
 `<h1>Projects <span>${data.length}</span></h1><div class="grid labels"><span>Project</span><span>Status</span><span>Current focus</span><span>Last checkpoint</span></div>`+
 (data.map((p,i)=>{
 const open=selected===p.key
 return `<button class="grid row" data-index="${i}" aria-expanded="${open}"><strong>${open?'▾':'▸'}  ${esc(p.key)}</strong>
 ${badge(p.status)}<span>${esc(p.frames?.find(f=>f.id===p.head)?.goal||'—')}</span><time>${date(p.last)}</time></button>${open?detail(p):''}`
 }).join('')||'No registered projects.')
 if(!reset){
 document.querySelectorAll('details').forEach((d,i)=>d.open=opened[i]||false)
 }
 if(!focus.closest("#view"))return
 const match=[...document.querySelectorAll('#view button,summary')].find(x=>x.dataset.task===focus.dataset.task&&x.dataset.index===focus.dataset.index&&x.textContent===focus.textContent)
 match?.focus({preventScroll:true})
}
$('projects').onclick=()=>{monitoring=false;activity=false;render()}
$('activity').onclick=()=>{monitoring=false;activity=true;render()}
$('monitor').onclick=()=>{monitoring=true;activity=false;render();refreshMonitor()}
function monitorView(){
 const title='<h1>Local monitor</h1>'
 if(!report)return title+'Checking service…'
 if(!report.running)return title+'<p>Monitoring is off or unavailable in this view. Navigation and checkpoint history remain available.</p>'
 const {scan,events}=report
 const warn=report.error?'<p class="unavailable">'+esc(report.error)+'</p>':''
 const skipped=scan.skipped?.length?'<p class="unavailable">Skipped incomplete scans · '+esc(scan.skipped.join(', '))+'</p>':''
 return title+warn+skipped+'<div class="next"><b>Running</b> · '+esc(report.uptime_s)+'s uptime · '+
 esc(report.cpu_s)+'s CPU · '+esc(report.peak_memory_mib)+' MiB peak memory<br>File monitoring · '+
 esc(scan.state)+(scan.files!==undefined?' · '+esc(scan.files)+' files · '+date(scan.at*1000):'')+'</div>'+
 '<h2>Recent activity</h2><small>Overlap indicates another session targeted the same file. File scans have no author.</small>'+
 (events.map(e=>`<article><time>${date(e.at*1000)}</time><b>${esc(e.project)}</b> · ${esc(e.client)} · <strong class="${e.kind==='overlap'?'unavailable':''}">${esc(e.kind)}</strong><div>${esc(e.path)}</div></article>`).join('')||'<p>No recorded activity yet.</p>')
}
async function refreshMonitor(){
 try{
  const r=await fetch('/monitor',{signal:AbortSignal.timeout(2000)})
  if(!r.ok)throw Error()
  report=await r.json()
 }catch{report={running:false}}
 if(monitoring)render()
}
$('view').onclick=e=>{
 const b=e.target.closest('button')
 if(!b)return
 if(b.dataset.index!==undefined){
 const k=data[b.dataset.index].key
 selected=k===selected?null:k
 task=undefined
 }else task=Number(b.dataset.task)
 render(true)
}
async function refresh(){
 if(monitoring)refreshMonitor()
 try{
 const r=await fetch('/data',{signal:AbortSignal.timeout(4500)})
 if(!r.ok)throw Error()
 const raw=await r.text()
 if(raw!==previous){
 data=JSON.parse(raw)
 if(selected!==null&&!data.some(p=>p.key===selected))selected=data[0]?.key
 render(false)
 previous=raw
 }
 $('live').textContent='Live · 5s refresh'
 }catch{
 $('live').textContent=previous?'Offline · Last saved view':'Cannot load project registry'
 }finally{setTimeout(refresh,5000)}
}
refresh()
