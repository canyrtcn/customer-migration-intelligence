import {chromium} from 'playwright-core'
import {spawn} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {once} from 'node:events'
import {resolve,join} from 'node:path'
import {mkdtempSync,rmSync,existsSync} from 'node:fs'
import {tmpdir,cpus} from 'node:os'
import assert from 'node:assert/strict'

const repo=fileURLToPath(new URL('../',import.meta.url))
const home=mkdtempSync(join(tmpdir(),'cmi-test-'))
const exe=resolve(repo,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python')
const server=spawn(existsSync(exe)?exe:'python',['-m','cmi.server','--no-browser','--watch-stdin'],{
 cwd:repo,env:{...process.env,CMI_HOME:home,CMI_LIVE_REQUESTS:'0',CMI_MCP_COMMAND:'',OPENBLAS_NUM_THREADS:'1'},
 stdio:['pipe','pipe','inherit'],windowsHide:true})
const urls=new Promise((ok,fail)=>{
 server.stdout.once('data',s=>ok(s.toString().trim()))
 server.once('exit',()=>fail(Error('Sunucu başlatılamadı')))
})
let browser
const ms=()=>performance.now()
const quantile=(a,p)=>a.toSorted((x,y)=>x-y)[Math.ceil(a.length*p)-1].toFixed(1)
const errors=[]
try{
 const url=await urls
 browser=await chromium.launch({channel:'chrome',headless:true})
 console.log(cpus()[0].model,browser.version())
 const ctx=await browser.newContext({viewport:{width:1440,height:920}})
 const page=await ctx.newPage()
 page.setDefaultTimeout(6500)
 page.on('pageerror',e=>{errors.push(e.message);console.error(e.message.slice(0,180))})
 const cdp=await ctx.newCDPSession(page)
 await cdp.send('Network.enable')
 await cdp.send('Network.setCacheDisabled',{cacheDisabled:true})
 const click=(name)=>page.getByRole('button',{name,exact:true}).first().click()
 const label=(name)=>page.getByLabel(name,{exact:true})
 const wait=()=>page.locator('.sankey svg path').first().waitFor()
 const shot=async name=>{if(process.env.CMI_SHOTS)await page.screenshot({path:join(repo,'.local',name+'.png')})}
 const starts=[]
 for(let i=0;i<5;i++){
   const t=ms()
   await page.goto(i?url.split('#')[0]:url)
   await wait()
   starts.push(ms()-t)
 }
 console.log('Open ms',starts.map(Math.round),quantile(starts,.5))
 await page.waitForTimeout(350)
 await shot('dashboard')
 const latency=[],finish=[]
 for(let i=0;i<30;i++){
  const t=ms()
  const old=await page.locator('.dates').innerText()
  await label('Kesit tarihi').selectOption({index:5+i%12})
  await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>r(0))))
  latency.push(ms()-t)
  assert.notEqual(await page.locator('.dates').innerText(),old)
  await page.evaluate(async()=>{
    await Promise.all(document.querySelector('main').getAnimations({subtree:true}).map(x=>x.finished.catch(()=>{})))
    const frame=()=>new Promise(r=>requestAnimationFrame(r))
    const stamp=()=>document.querySelector('.sankey').innerHTML+document.querySelector('tbody').innerHTML
    for(let i=0;i<25;i++){
      const key=stamp()
      await frame();await frame()
      if(stamp()===key)return
    }
    throw Error('Görünüm kararlı değil')
  })
  finish.push(ms()-t)
 }
 console.log('p95 ms',quantile(latency,.95),quantile(finish,.95))
 assert(+quantile(starts,.5)<=2500&&+quantile(latency,.95)<=200&&+quantile(finish,.95)<=500)
 await page.reload()
 await wait()
 const listeners=[]
 for(let i=0;i<25;i++){
   await click('Matris')
   assert.equal(await page.locator('.sankey').count(),0)
   await click('Akış')
   await wait()
   assert.equal(await page.locator('.sankey svg').count(),1)
   if(i%6===0){
     await cdp.send('HeapProfiler.collectGarbage')
     listeners.push((await cdp.send('Memory.getDOMCounters')).jsEventListeners)
   }
 }
 console.log('50 switches / JS listeners',listeners)
 assert(listeners.at(-1)<=listeners[0]+5)
 const done=async()=>{await click('Onayla ve uygula');await page.locator('.progress').filter({hasText:/açıldı|kaydedildi/}).waitFor({timeout:30000})}
 for(const width of [1440,768,360]){
   await page.setViewportSize({width,height:860})
   await page.emulateMedia({reducedMotion:'reduce'})
   await page.waitForTimeout(200)
   if(width===360){await page.evaluate(()=>window.scrollTo(0,0));await shot('mobile')}
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   await click('Matris')
   await page.locator('.heat button').nth(1).press('Enter')
   assert.equal(await page.locator('tbody tr').count(),1)
   await click('Analist')
   await click('Hangi grup arttı?')
   await page.locator('aside article').filter({hasText:'En büyük artış'}).waitFor()
   if(width===1440)await shot('analyst')
   await page.keyboard.press('Escape')
   assert.equal(await page.locator('tbody tr').count(),1)
   await click('Tümü')
   await click('Akış')
   await label('Segment ara').fill('CD')
   assert.equal(await page.locator('tbody tr').count(),1)
   await label('Segment ara').fill('')
 }
 await page.setViewportSize({width:1440,height:900})
 await click('Analist')
 await label('Analiste sor').fill('40 gün yap')
 await click('Gönder')
 await click('Planı incele')
 await page.locator('dialog[open]').waitFor()
 assert((await page.locator('dialog').innerText()).includes('45 → 40'))
 await click('Vazgeç')
 await page.keyboard.press('Escape')
 await click('Görünümü kaydet')
 await done()
 await click('İşlem geçmişi')
 await click('Aç')
 await click('Kohortlar')
 await click('Deneyler')
 await click('Yönetici raporu')
 await label('Tablo').uncheck()
 assert.equal(await page.locator('tbody').count(),0)
 await label('Tablo').check()
 await click('Veri kaynakları')
 await click('Stok getir')
 await page.getByText(/H \/ A \/ C \/ D · \d/).waitFor()
 await page.locator('input[type=file]').setInputFiles({name:'sample.csv',mimeType:'text/csv',buffer:Buffer.from('event_id,customer,invoice,at,kind,amount,currency,available\n1,001,10,2023-01-01,purchase,15,TRY,\n2,002,11,2023-05-03,purchase,50,TRY,\n')})
 await label('Başlangıç').fill('2023-01-01')
 await label('Bitiş').fill('2023-06-01')
 await click('Kaliteyi incele');await click('Vazgeç')
 await click('Kaliteyi incele');await done()
 await click('Deneyler')
 await page.locator('input[type=number]').fill('40')
 await click('Önizle');await done()
 await label('Veri sürümü').selectOption('uci')
 await done()
 await page.getByText('2.991',{exact:true}).first().waitFor()
 await page.waitForTimeout(250)
 await shot('uci-flow')
 await click('Analist')
 await label('Analiste sor').fill('D → A geçiş matrisi')
 await click('Gönder')
 await click('İşleme git')
 assert.equal(await page.locator('tbody tr').count(),1)
 assert((await page.locator('tbody tr').innerText()).includes('402'))
 await page.waitForTimeout(250)
 await shot('uci-matrix')
 page.once('dialog',d=>d.accept())
 const file=page.waitForEvent('download')
 await click('BI')
 assert.equal((await file).suggestedFilename(),'CMI-uci.zip')
 assert.deepEqual(errors,[])
 console.log('OK')
}finally{
 if(browser)await browser.close()
 if(server.exitCode===null){const exited=once(server,'exit');server.stdin.end();await exited}
 rmSync(home,{recursive:true,force:true,maxRetries:8,retryDelay:120})
}
