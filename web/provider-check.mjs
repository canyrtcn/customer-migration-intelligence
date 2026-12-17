// Model calls are intercepted. Optional Codex login check never generates a reply.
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
 cwd:root,env:{...env,CMI_HOME:home},windowsHide:true,stdio:['pipe','pipe','inherit']})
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
 if(!live)await page.route('**/api/updates/check',route=>route.fulfill({json:{available:false,version:'1.2.1'}}))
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
 await page.getByText(/Uygulamanın istek sınırı doldu/).waitFor()
 await source.locator('option[value="codex"][disabled]').waitFor({state:'attached'})
 assert.equal(sent,1)
 assert.equal(await source.inputValue(),'rules')
 await page.unroute('**/api/state')
 await page.unroute('**/api/ask')
 await page.reload()
 const query=page.getByLabel('Analiste sor')
 const settings=page.getByRole('dialog',{name:'AI Ayarları'})
 const choose=(name)=>settings.getByRole('button',{name,exact:true}).click()
 const shot=async name=>{if(process.env.CMI_SHOTS)await page.screenshot({path:join(root,'.local',name+'.png')})}
 await click('Analist')
 await query.fill('merhaba')
 await query.press('Enter')
 await page.getByText(/Buradayım/).waitFor()
 await click('Sohbet ayarlarını aç')
 await settings.waitFor()
 await page.keyboard.press('Escape')
 assert(await page.locator('aside').isVisible())
 await page.keyboard.press('Escape')
 await click('AI Ayarları')
 await settings.waitFor()
 // No provider prompt is allowed through this test server.
 let replies=0
 let complete
 const gate=new Promise(resolve=>complete=resolve)
 await page.route('**/api/ask',async route=>{
   const posted=route.request().postDataJSON()
   assert(posted.openai&&posted.api_consent&&!posted.codex&&!posted.local_model)
   assert(!posted.key)
   replies++
   await gate
   await route.fulfill({status:401,json:{detail:'API anahtarı reddedildi.'}})
 })
 if(process.env.CMI_LOGIN_CHECK==='1'){
   await choose('Bağlantıyı kontrol et')
   await settings.getByText(/ChatGPT oturumu açık/).waitFor({timeout:12000})
   await shot('ai-settings')
   await choose('Sohbette kullan')
   await settings.waitFor({state:'hidden'})
   assert.equal(await source.inputValue(),'codex')
   await click('Sohbet ayarlarını aç')
   console.log('ChatGPT CLI session detected without inference')
 }
 await choose('OpenAI API')
 const key=settings.getByLabel('API anahtarı',{exact:true})
 await key.fill('sk-'+'fakeTestOnly'.repeat(3))
 await settings.getByLabel('Model kimliği',{exact:true}).fill('example-model')
 await page.setViewportSize({width:360,height:720})
 assert(await settings.evaluate(e=>e.scrollWidth<=e.clientWidth&&e.getBoundingClientRect().left>=0))
 await choose('Sohbette kullan')
 await settings.waitFor({state:'hidden'})
 assert.equal(await page.locator('dialog.connections input[type=password]').inputValue(),'')
 assert.equal(await source.inputValue(),'openai')
 await query.fill('Sütunları açıkla')
 page.once('dialog',d=>d.dismiss())
 await query.press('Enter')
 assert.equal(replies,0)
 assert.equal(await query.inputValue(),'Sütunları açıkla')
 page.once('dialog',d=>d.accept())
 await query.press('Enter')
 await page.getByText('OpenAI API yanıtı bekleniyor…').waitFor()
 await page.locator('.bubble').filter({hasText:'Sütunları açıkla'}).waitFor()
 complete()
 await page.getByText('API anahtarı reddedildi.').waitFor()
 assert.equal(replies,1)
 await click('Soruyu geri getir')
 assert.equal(await query.inputValue(),'Sütunları açıkla')
 await click('Sohbet ayarlarını aç')
 assert.match(await key.getAttribute('placeholder'),/Mevcut anahtar/)
 await choose('Kayıtlı anahtarı bellekten sil')
 await settings.waitFor({state:'hidden'})
 assert.equal(await source.inputValue(),'rules')
 await click('Sohbet ayarlarını aç')
 await choose('Yerel model')
 await settings.getByLabel('Yerel model kimliği').fill('sample')
 await choose('Sohbette kullan')
 await settings.waitFor({state:'hidden'})
 assert.equal(await source.inputValue(),'local')
 console.log('Chat, provider selection, pending and error states, API consent and key removal OK')
 assert.deepEqual(errors,[])
 console.log('Chrome release UI: Ember selectable, no automatic live or resume, Claude disabled')
}finally{
 if(browser)await browser.close()
 if(service.exitCode===null){const done=once(service,'exit');service.stdin.end();await done}
 rmSync(home,{recursive:true,force:true,maxRetries:5,retryDelay:120})
}
