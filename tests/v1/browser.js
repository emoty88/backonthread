const assert=require('node:assert/strict')
const {chromium}=require('playwright')
;(async()=>{
  const browser=await chromium.launch({headless:true})
  try {
    const page=await browser.newPage({viewport:{width:840,height:780}})
    const errors=[]
    page.on('pageerror',err=>errors.push(err.message))
    page.setDefaultTimeout(6000)
    const network=[]
    page.on('request',req=>{if(/^https?:/.test(req.url()))network.push(req.url())})
    await page.goto(process.argv[2])
    await page.waitForSelector('details')
    const rows=page.locator('details')
    assert.equal(await rows.count(),7)
    assert.equal(await page.locator('.links path').count(),8)
    assert(await page.evaluate(()=>{
      const lines=document.querySelectorAll('.links path')
      const fork=lines[6],previous=lines[7]
      const dashboard=previous.getPointAtLength(0)
      const point=fork.getPointAtLength(fork.getTotalLength()/2)
      return fork.dataset.parent===previous.dataset.parent && point.x>dashboard.x+12
    }))
    if(process.env.PREVIEW)await page.screenshot({path:process.env.PREVIEW})
    await page.locator('summary').first().focus()
    await page.keyboard.press('Enter')
    assert.match(await page.locator('details[open]').innerText(),/20 minutes/)
    await page.getByRole('button',{name:/sessions  *held/}).click()
    assert.equal(await page.locator('details[open]').count(),2)
    await page.setViewportSize({width:320,height:710})
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=320))
    await page.locator('select').selectOption('Z-QUEUE')
    assert.equal(await rows.count(),50)
    assert.match(await page.locator('body').innerText(),/Earlier history · graph --before [0-9]+/)
    assert.deepEqual(network,[])
    assert.deepEqual(errors,[])
    console.log('Branch graph, keyboard, narrow layout and offline history cursor passed')
  } finally { await browser.close() }
})().catch(e=>{console.error(e);process.exitCode=1})
