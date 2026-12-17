// Focused release check. No live model credentials or external provider are used.
import {chromium} from 'playwright-core'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import assert from 'node:assert/strict'
import {fileURLToPath} from 'node:url'
import {mkdtempSync,rmSync,existsSync} from 'node:fs'
import {join} from 'node:path'
import {tmpdir} from 'node:os'

const root=fileURLToPath(new URL('../',import.meta.url))
const home=mkdtempSync(join(tmpdir(),'cmi-ember-'))
const exe=join(root,'.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python')
const env=Object.fromEntries(Object.entries(process.env).filter(([k])=>!k.startsWith('CMI_')))
const service=spawn(existsSync(exe)?exe:'python',['-m','cmi.server','--no-browser','--watch-stdin'],{
 cwd:root,env:{...env,CMI_HOME:home,CMI_LIVE_REQUESTS:'0'},windowsHide:true,stdio:['pipe','pipe','inherit']})
const url=new Promise((resolve,reject)=>{
 service.stdout.once('data',s=>resolve(s.toString().trim()))
 service.once('exit',()=>reject(Error('Service unavailable')))
})
let browser
try{
 browser=await chromium.launch({channel:'chrome',headless:true})
 const page=await browser.newPage()
 page.setDefaultTimeout(6500)
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 await page.goto(await url)
 await page.getByRole('button',{name:'Analist',exact:true}).click()
 await page.getByText('Model ile grafik önerisi',{exact:true}).click()
 const select=page.getByLabel('Model',{exact:true})
 assert.deepEqual(await select.locator('option').evaluateAll(o=>o.map(v=>v.value)),['codex','gemini','deepseek','ember','claude'])
 await select.selectOption('codex')
 assert.equal(await select.locator('option:checked').textContent(),'gpt-6.2-sol · medium')
 await select.selectOption('ember')
 assert.equal(await select.locator('option:checked').textContent(),'opencode-go/muse-ember-1.1')
 assert(await page.getByLabel('Mevcut Go konuşmasına devam et').isDisabled())
 assert(await page.getByRole('button',{name:'Öneri al'}).isDisabled())
 assert(await select.locator('option[value="claude"]').isDisabled())
 await page.keyboard.press('Escape')
 await page.getByRole('button',{name:'Güncellemeler',exact:true}).click()
 assert(await page.getByText('GitHub Releases · Özel depo').isVisible())
 const live=process.env.CMI_CHECK_PRIVATE==='1'
 if(!live)await page.route('**/api/updates/check',route=>route.fulfill({json:{available:false,version:'1.2.0'}}))
 await page.getByRole('button',{name:'Güncellemeleri denetle'}).click()
 await page.getByText('Uygulama güncel.').waitFor({timeout:25000})
 console.log('Codex medium, private updates check',live?'live':'mock')
 // UI-only stub. Keep the actual server's external request budget at zero.
 let sent=0
 await page.route('**/api/state',async route=>{
   const response=await route.fetch()
   const state=await response.json()
   await route.fulfill({json:{...state,live:sent?0:1}})
 })
 await page.route('**/api/ask',async route=>{
   const body=route.request().postDataJSON()
   assert(body.codex&&!body.local_model&&body.context.view==='cohort')
   assert(!body.history&&!body.data)
   sent++
   await route.fulfill({json:{action:'explain',message:'Örnek bulgu',comment:'Örnek yorum'}})
 })
 await page.reload()
 const click=name=>page.getByRole('button',{name,exact:true}).click()
 await click('Kohortlar')
 await click('AI Analiz')
 const source=page.getByLabel('Yanıt kaynağı')
 await source.selectOption('codex')
 page.once('dialog',d=>d.dismiss())
 await click('Çıkarım yap')
 assert.equal(sent,0)
 page.once('dialog',d=>d.accept())
 await click('Çıkarım yap')
 await page.getByText('Örnek yorum').waitFor()
 await page.getByText('ChatGPT nasıl açılır?',{exact:true}).waitFor()
 await source.locator('option[value="codex"][disabled]').waitFor({state:'attached'})
 assert.equal(sent,1)
 assert.equal(await source.inputValue(),'rules')
 assert.deepEqual(errors,[])
 console.log('Chrome release UI: Ember selectable, no automatic live or resume, Claude disabled')
}finally{
 if(browser)await browser.close()
 if(service.exitCode===null){const done=once(service,'exit');service.stdin.end();await done}
 rmSync(home,{recursive:true,force:true,maxRetries:5,retryDelay:120})
}
