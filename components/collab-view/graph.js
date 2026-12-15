(()=>{
const data=@@GRAPH@@
const root=document.getElementById('collab-work'),q=s=>root.querySelector(s)
const selector=q('select'), flow=q('.flow'), foot=q('footer span'), info=q('[role=status]')
const palette=matchMedia('(prefers-color-scheme:dark)').matches?
['#60ddbe','#80baff','#c8a4ff','#ffbd79','#ff8fa4']:['#087864','#2458b6','#8154ba','#ac5e1b','#c4406c']
function el(host,tag,text,cls){
 const node=document.createElement(tag)
 if(text!=null)node.textContent=text
 if(cls)node.className=cls
 host.append(node)
 return node
}
function svg(host,tag,attrs){
 const node=document.createElementNS('http://www.w3.org/2000/svg',tag)
 for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v)
 host.append(node)
 return node
}
function describe(value){
 if(value && typeof value==='object')return Object.entries(value).map(([k,v])=>k+' · '+describe(v)).join('\n')
 return String(value??'')
}
let draw=()=>{}
function display(project){
 for(const target of [q('.strip'),q('.queue'),flow,foot,info])target.replaceChildren()
 if(!project){info.textContent='No registered projects.';return}
 const {branches,commits,queues,tags,before}=project
 const lookup=new Map(branches.map((b,i)=>[b.id,{...b,index:i}]))
 const lane=id=>lookup.get(id).index
 const color=id=>palette[lane(id)%palette.length]
 const rows=new Map()
 q('main').scrollTop=0
 function focus(id){
   const row=rows.get(id)
   if(!row){info.textContent='Earlier page · '+id;return}
   info.textContent=''
   row.open=true
   row.querySelector('summary').focus()
 }
 for(const b of branches){
   const btn=el(q('.strip'),'button',b.name+'  ')
   if(['idle','stale','dormant','long inactive'].includes(b.activity)){
     btn.classList.add('inactive')
     btn.title=b.activity
   }
   if(b.access==='mine')btn.setAttribute('aria-current','true')
   btn.style.setProperty('--tone',color(b.id))
   const owner=b.access==='mine'?'this chat':b.access==='other'?'held':b.access
   el(btn,'small',[owner,b.lifecycle!==owner&&b.lifecycle!=='active'&&b.lifecycle].filter(Boolean).join(' · '))
   btn.addEventListener('click',()=>focus(b.tip))
 }
 for(const item of queues)el(q('.queue'),'div',item.name+' · '+item.state+' · '+item.done+' of '+item.total+' verified')
 const links=svg(flow,'svg',{class:'links','aria-hidden':'true'})
 for(const c of commits){
   const b=lookup.get(c.branch)
   const row=el(flow,'details'),s=el(row,'summary')
   rows.set(c.id,row)
   const tips=branches.filter(t=>t.tip===c.id).map(t=>t.name)
   const marks=tags.filter(t=>t.target===c.id).map(t=>t.name)
   const forks=branches.filter(t=>t.fork===c.id).map(t=>'Forked '+t.name)
   el(s,'span',c.message,'title')
   el(s,'small',[b.name,c.kind,...tips.map(t=>t===b.name?'tip':t+' tip'),...marks,...forks].join(' · '))
   const dl=el(row,'dl')
   function field(key,value){
     if(value==null || !describe(value))return
     el(dl,'dt',key);el(dl,'dd',describe(value))
   }
   field('Recorded',[c.author,c.agent,new Date(c.created).toLocaleString()].join(' · '))
   field('Commit',c.id)
   for(const [name,id] of [['First parent',c.p1],['Second parent',c.p2],['Source',c.source!==c.p2?c.source:null]]){
     if(!id)continue
     el(dl,'dt',name)
     const dd=el(dl,'dd')
     if(commits.some(x=>x.id===id))el(dd,'button',id.slice(0,12)).onclick=()=>focus(id)
     else dd.textContent=id+' · earlier page'
   }
   for(const [k,v] of Object.entries(c.snapshot))field(k.charAt(0).toUpperCase()+k.slice(1),v)
   row.ontoggle=()=>requestAnimationFrame(draw)
 }
 if(!commits.length)info.textContent='No commits on this page.'
 draw=()=>{
   const gap=Math.min(26,Math.max(4,(flow.clientWidth*.36-26)/Math.max(1,branches.length-1)))
   const gutter=Math.min(flow.clientWidth*.4,36+gap*(branches.length-1))
   flow.style.setProperty('--gutter',gutter+'px')
   links.replaceChildren()
   links.setAttribute('width',gutter);links.setAttribute('height',flow.offsetHeight)
   const pt=new Map()
   for(const c of commits){
     const s=rows.get(c.id).querySelector('summary')
     pt.set(c.id,{x:14+(branches.length===1?0:(gutter-32)*lane(c.branch)/(branches.length-1)),y:s.offsetTop+s.offsetHeight/2,b:c.branch})
   }
   for(const c of commits){
     const {x,y}=pt.get(c.id)
     for(const id of [c.p1,c.p2,c.kind==='cherry-pick'?c.source:null]){
       if(!id)continue
       const dest=pt.get(id)||{x,y:flow.offsetHeight,b:c.branch}
       const turn=Math.min(38,Math.abs(dest.y-y)*.48)*Math.sign(dest.y-y)
       // Draw a fork along the child's lane until it reaches the actual base.
       const bend=id===c.p1 ? dest.y-turn : y+turn
       const d='M '+x+' '+y+' V '+(bend-turn)+' C '+x+' '+bend+' '+dest.x+' '+bend+' '+dest.x+' '+(bend+turn)+' V '+dest.y
       svg(links,'path',{d,'data-parent':id,fill:'none',stroke:color(id===c.p2?dest.b:c.branch),'stroke-width':2,
         'stroke-dasharray':id===c.source&&c.kind==='cherry-pick'?'3 4':'none'})
     }
   }
   for(const [id,{x,y,b}] of pt){
     svg(links,'circle',{cx:x,cy:y,r:6,fill:color(b),stroke:'var(--paper)','stroke-width':2})
     if(branches.some(r=>r.tip===id))svg(links,'circle',{cx:x,cy:y,r:9,fill:'none',stroke:color(b),'stroke-width':2})
   }
 }
 draw()
 if(before){
   foot.textContent='Earlier history · graph --before '+before
 }else foot.textContent=commits.length+(commits.length===1?' commit':' commits')
}
for(const p of data.projects)el(selector,'option',p.project)
selector.disabled=data.projects.length<2
selector.onchange=()=>display(data.projects[selector.selectedIndex])
new ResizeObserver(()=>draw()).observe(flow)
display(data.projects[0])
})()
