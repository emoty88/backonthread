const q=s=>document.querySelector(s)
const list=s=>[...document.querySelectorAll(s)]
const states=()=>{
 if(q('#stack-demo'))return list('#stack-inspect option').map(o=>o.textContent)
 if(q('#stack-tree'))return list('[data-k]:not([hidden])').map(b=>b.title)
 if(q('#project-map'))return list('.stacks section').map(s=>s.textContent)
 return list('.items summary').map(s=>s.textContent)
}
for(const label of ['Active','Completed','Archived','All','Active']){
 const button=q('.lifecycle button[value="'+label+'"]')
 button.click()
 const count=label==='All'?3:1
 if(!button.textContent.endsWith('· '+count)||states().length!==count)throw Error(label)
 if(count===1&&!states()[0].includes(label.toLowerCase()))throw Error(states()[0])
}
document.body.dataset.result='passed'
