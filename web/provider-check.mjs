// Model calls are intercepted. Optional Codex login check never generates a reply.
import {chromium} from 'playwright-core'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import assert from 'node:assert/strict'
import {fileURLToPath} from 'node:url'
import {mkdtempSync,rmSync,existsSync} from 'node:fs'
import {join} from 'node:path'
import {tmpdir} from 'node:os'
import {createServer} from 'node:http'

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
const fixtureToken='fixture-connection-token'
const fixture=createServer(async(req,res)=>{
 const send=value=>{res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(value))}
 if(req.url==='/events' && req.method==='GET'){
   if(req.headers.authorization!=='Bearer '+fixtureToken){res.writeHead(401).end();return}
   send({events:[{event_id:'fixture',customer:'demo',invoice:'order',at:'2024-01-01',kind:'purchase',amount:35,currency:'TRY',available:''}],next:null})
 }else if(req.url==='/fastapi-events' && req.method==='GET'){
   if(req.headers['x-api-key']!==fixtureToken){res.writeHead(401).end();return}
   send({items:[{event_id:'fa1',customer:'demo',invoice:'order1',at:'2024-01-02',kind:'purchase',amount:42.5,currency:'TRY',extra_col:'ok'}]})
 }else if(req.url==='/mcp'&&req.method==='POST'){
   const chunks=[]
   for await (const chunk of req)chunks.push(chunk)
   const request=JSON.parse(Buffer.concat(chunks))
   const {id,method}=request
   const result=method==='server/discover'?{supportedVersions:['2026-07-28'],capabilities:{tools:{}}}:
      method==='tools/list'?{tools:[{name:'snapshot',inputSchema:{type:'object',properties:{},additionalProperties:false},annotations:{readOnlyHint:true}}]}:
      {structuredContent:{stock:[2,3,5,7]}}
   send({jsonrpc:'2.0',id,result})
 }else res.writeHead(404).end()
})
fixture.listen(0,'127.0.0.1')
await once(fixture,'listening')
const fixtureURL='http://127.0.0.1:'+fixture.address().port
let browser
try{
 browser=await chromium.launch({channel:'chrome',headless:true})
 const page=await browser.newPage()
 page.setDefaultTimeout(6500)
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 const click=name=>page.getByRole('button',{name,exact:true}).first().click()
 const shot=async name=>{if(process.env.CMI_SHOTS)await page.screenshot({path:join(root,'.local',name+'.png')})}
 const query=page.getByLabel('Ask the analyst')
 const settings=page.getByRole('dialog',{name:'AI settings'})
 const choose=name=>settings.getByRole('button',{name,exact:true}).click()
 const engine=page.locator('.engine strong')
 const key=settings.getByLabel('API key',{exact:true})
 const models=settings.getByLabel('Available models',{exact:true})
 const fakeKey='sk-'+'fakeTestOnly'.repeat(3)
 const lang=page.getByLabel('Language / Dil')
 await page.goto(await url)
 await page.getByRole('heading',{name:'Portfolio flow'}).waitFor()
 const barBoxes=await page.locator('.top .bar > button, .top .bar select').evaluateAll(els=>els.map(e=>e.getBoundingClientRect()))
 assert(barBoxes.length>=4)
 for(const box of barBoxes){
   assert(Math.abs(box.top-barBoxes[0].top)<=1,'Top bar controls misaligned vertically')
   assert(Math.abs(box.bottom-barBoxes[0].bottom)<=1,'Bottom edges of top bar controls misaligned')
 }
 assert.equal(await lang.inputValue(),'en')
 await click('Newly dormant calculation guide')
 const guide=page.getByRole('dialog',{name:'Newly dormant'})
 await guide.getByText(/already dormant/).waitFor()
 assert.match(await guide.locator('.equation').textContent(),/Highly active .*Active .*Cooling .* = \d+/)
 await shot('guide-en')
 await click('Close explanation')
 await click('First seen calculation guide')
 await page.getByText(/first recorded purchase falls/).waitFor()
 await click('Close explanation')
 for(const name of ['Transition matrix','Cohorts','Experiments','Settings','Data sources','Executive report','Activity log','Updates','Portfolio flow']){
   await click(name)
   await page.locator('main h1').filter({hasText:name}).waitFor()
   assert.doesNotMatch(await page.locator('main').innerText(),/[şŞğĞİıüÜçÇöÖ]/,name)
 }
 await click('Updates')
 await page.getByText('GitHub Releases · Pinned repository').waitFor()
 const live=process.env.CMI_CHECK_PRIVATE==='1'
 if(!live)await page.route('**/api/updates/check',route=>route.fulfill({json:{available:false,version:'1.7.0'}}))
 await click('Check for updates')
 await page.getByText('The app is up to date.').waitFor({timeout:25000})
 await click('Cohorts')
 await click('AI analysis')
 await click('Explain the rows and columns')
 await page.getByText(/A row groups/).waitFor()
 await click('Open chat settings')
 await settings.waitFor()
 await page.keyboard.press('Escape')
 assert(await page.locator('aside').isVisible())
 await page.keyboard.press('Escape')
 await click('AI settings')
 await settings.waitFor()
 assert.equal(await settings.getByLabel('Model',{exact:true}).inputValue(),'')
 assert.equal(await settings.getByLabel('Reasoning').inputValue(),'')
 if(process.env.CMI_LOGIN_CHECK==='1'){
   await choose('Check connection')
   await settings.getByText(/ChatGPT sign-in confirmed/).waitFor({timeout:12000})
 }else await page.route('**/api/models/codex',route=>route.fulfill({json:[{id:'example-choice',efforts:['low','high','max']}]}))
 await choose('List models')
 await models.waitFor({timeout:17000})
 assert(await models.locator('option').count()>2)
 const codexModel=process.env.CMI_LOGIN_CHECK==='1'?'gpt-6.2-sol':'example-choice'
 await models.selectOption(codexModel)
 assert.equal(await models.inputValue(),codexModel)
 await settings.getByLabel('Reasoning').selectOption('max')
 await settings.getByText('Chart suggestions and request limit',{exact:true}).click()
 await settings.getByLabel('Chart suggestions',{exact:true}).selectOption('gemini')
 if(process.env.CMI_LOGIN_CHECK!=='1'){
   await page.route('**/api/models/gemini',route=>route.fulfill({json:[{id:'test-gemini',name:'Test Gemini'}]}))
 }
 await choose('List Antigravity models')
 const antigravity=settings.getByLabel('Antigravity model',{exact:true})
 await antigravity.locator('option').nth(1).waitFor({state:'attached',timeout:17000})
 await antigravity.selectOption({index:1})
 const chartModel=await antigravity.inputValue()
 let sent=0,conversation='',chosen
 await page.route('**/api/ai/configure',async route=>{
   chosen=route.request().postDataJSON()
   if(chosen.provider==='codex'){
     return route.fulfill({json:{live:null,ai:{provider:'codex',revision:1,used:0,limit:null,ceiling:null,chart:chosen.chart,chart_model:chosen.chart_model,codex:{model:chosen.model,effort:chosen.effort}}}})
   }
   await route.continue()
 })
 await page.route('**/api/ask',async route=>{
   const body=route.request().postDataJSON()
   assert(body.codex&&body.api_consent&&!body.local_model&&body.context.view==='cohort'&&body.language==='en')
   assert(!body.history&&!body.data&&!body.key)
   if(sent)assert.equal(body.conversation,conversation)
   conversation=body.conversation
   sent++
   await route.fulfill({json:{action:'explain',router:'codex',live:sent===2?0:null,used:sent,message:'Computed fact',comment:'Example answer '+sent}})
 })
 await choose('Use in chat')
 await settings.waitFor({state:'hidden'})
 assert.equal(chosen.model,codexModel)
 assert.equal(chosen.effort,'max')
 assert.equal(chosen.chart_model,chartModel)
 assert.equal(chosen.limit,null)
 assert.equal(await engine.textContent(),'ChatGPT · Codex')
 assert.equal(await page.locator('aside select').count(),1)
 page.once('dialog',d=>d.dismiss())
 await click('What can we infer?')
 assert.equal(sent,0)
 page.once('dialog',d=>d.accept())
 await click('What can we infer?')
 await page.getByText('Example answer 1').waitFor()
 await query.fill('Please expand on that')
 page.once('dialog',d=>d.accept())
 await query.press('Enter')
 await page.getByText('Example answer 2').waitFor()
 await page.getByText(/Request limit reached/).waitFor()
 assert.equal(sent,2)
 assert.equal(await engine.textContent(),'ChatGPT · Codex')
 await page.getByText('AI chart suggestion',{exact:true}).click()

 assert(await page.getByRole('button',{name:'Get suggestion'}).isDisabled())
 await page.unroute('**/api/ask')
 await page.unroute('**/api/ai/configure')
 await page.reload()
 await click('AI settings')
 if(process.env.CMI_CATALOG_CHECK!=='1'){
   await page.route('**/api/models/go',route=>route.fulfill({json:[
     {id:'deepseek-v4.1-flash',name:'DeepSeek V4.1 Flash'},
     {id:'muse-ember-1.1',name:'Muse Ember 1.1'},
     {id:'test-new-provider-model',name:'New catalog entry'},
   ]}))
 }
 await choose('OpenCode Go')
 await models.waitFor({timeout:12000})
 assert((await models.locator('option').count())>3)
 await models.selectOption('deepseek-v4.1-flash')
 assert.equal(await models.inputValue(),'deepseek-v4.1-flash')
 await models.selectOption('muse-ember-1.1')
 assert.equal(await models.inputValue(),'muse-ember-1.1')
 assert.equal(await key.getAttribute('type'),'password')
 await shot('go-en')
 await key.fill(fakeKey)
 await choose('Use in chat')
 await settings.waitFor({state:'hidden'})
 assert.equal(await engine.textContent(),'OpenCode Go')
 assert.equal(await page.locator('dialog.connections input[type=password]').inputValue(),'')
 assert(!await page.evaluate(k=>document.body.innerText.includes(k)||JSON.stringify(localStorage).includes(k)||JSON.stringify(sessionStorage).includes(k),fakeKey))
 let goTurns=0
 await page.route('**/api/ask',async route=>{
    const body=route.request().postDataJSON()
    assert(body.go&&body.api_consent&&!body.openai&&!body.codex&&!body.key)
    await route.fulfill({json:{action:'explain',router:'go',message:'Evidence',comment:'Card '+(++goTurns)}})
 })
 for(const unsafe of [fakeKey,'C:\\Users\\example\\file.csv','/home/example/data','test@example.org']){
   await query.fill(unsafe)
   await query.press('Enter')
   await page.getByText(/Remove file paths/).waitFor()
   assert.equal(goTurns,0)
   assert(!await page.locator('aside').innerText().then(s=>s.includes(unsafe)))
 }
 for(const id of [1,2]){
   page.once('dialog',d=>d.accept())
   await click('Explain this analysis')
   await page.getByText('Card '+id).waitFor()
 }
 await click('Clear chat')
 await page.locator('aside article').first().waitFor({state:'hidden'})
 await page.unroute('**/api/ask')
 await click('Open chat settings')
 assert.match(await key.getAttribute('placeholder'),/current in-memory key|saved key/)
 await models.selectOption('deepseek-v4.1-flash')
 await choose('Use in chat')
 await settings.waitFor({state:'hidden'})
 await page.getByText('· deepseek-v4.1-flash',{exact:true}).waitFor()
 await click('Open chat settings')
 await choose('OpenAI API')
 await key.fill(fakeKey)
 await page.route('**/api/models/openai',route=>{
   assert.equal(route.request().postDataJSON().key,fakeKey)
   return route.fulfill({json:[{id:'example-model'}]})
 })
 await choose('List models')
 await models.selectOption('example-model')
 await page.setViewportSize({width:360,height:720})
 assert(await settings.evaluate(e=>e.scrollWidth<=e.clientWidth&&e.getBoundingClientRect().left>=0))
 await choose('Use in chat')
 await settings.waitFor({state:'hidden'})
 assert.equal(await engine.textContent(),'OpenAI API')
 let replies=0,complete
 const gate=new Promise(resolve=>complete=resolve)
 await page.route('**/api/ask',async route=>{
   const posted=route.request().postDataJSON()
   assert(posted.openai&&posted.api_consent&&!posted.codex&&!posted.local_model&&!posted.key)
   replies++
   await gate
   await route.fulfill({status:401,json:{detail:'API anahtarı reddedildi.'}})
 })
 await query.fill('Explain these columns')
 page.once('dialog',d=>d.dismiss())
 await query.press('Enter')
 assert.equal(replies,0)
 assert.equal(await query.inputValue(),'Explain these columns')
 page.once('dialog',d=>d.accept())
 await query.press('Enter')
 await page.getByText('OpenAI API is responding…').waitFor()
 complete()
 await page.getByText(/API key rejected/).waitFor()
 assert.equal(replies,1)
 await click('Restore question')
 assert.equal(await query.inputValue(),'Explain these columns')
 await click('Open chat settings')
 await choose('Forget saved key')
 await settings.waitFor({state:'hidden'})
 assert.equal(await engine.textContent(),'Built-in explanations')
 await click('Open chat settings')
 await choose('Local model')
 await page.route('**/api/models/local',route=>{
   assert.equal(route.request().postDataJSON().port,11434)
   return route.fulfill({json:[{id:'sample'}]})
 })
 await choose('List models')
 await models.selectOption('sample')
 await choose('Use in chat')
 await settings.waitFor({state:'hidden'})
 assert.equal(await engine.textContent(),'Local model')
 await page.keyboard.press('Escape')
 await lang.selectOption('tr')
 await page.getByRole('heading',{name:'Portföy akışı'}).waitFor()
 await page.reload()
 await page.getByRole('heading',{name:'Portföy akışı'}).waitFor()
 await click('AI Ayarları')
 await click('OpenCode Go')
 await page.getByRole('dialog',{name:'AI Ayarları'}).getByLabel('Mevcut modeller',{exact:true}).waitFor({timeout:12000})
 await shot('catalog-tr-mobile')
 await page.keyboard.press('Escape')
 await lang.selectOption('en')
 await page.getByRole('heading',{name:'Portfolio flow'}).waitFor()
 await page.setViewportSize({width:1180,height:850})
 await click('Settings')
 await page.getByRole('link',{name:'GitHub · @canyrtcn'}).waitFor()
 await page.getByRole('link',{name:'Apache-2.0 License'}).waitFor()
 await page.getByLabel('Response format',{exact:true}).selectOption('array')
 await page.getByLabel('Authentication',{exact:true}).selectOption('api_key')
 await page.getByLabel('Events endpoint',{exact:true}).fill(fixtureURL+'/fastapi-events')
 await page.getByLabel('JSON list path (optional)',{exact:true}).fill('items')
 await page.getByLabel('API key (X-API-Key)',{exact:true}).fill(fixtureToken)
 await click('Check connection')
 await page.getByText('Endpoint verified (1 events read).').waitFor()
 await click('Save for this session')
 await page.getByText('Connection saved for this session.').waitFor()
 assert(!await page.locator('main').innerText().then(s=>s.includes(fixtureURL)||s.includes(fixtureToken)))
 assert.equal(await page.getByLabel('API key (X-API-Key)',{exact:true}).inputValue(),'')
 await click('Go to import')
 await page.getByRole('heading',{name:'Data sources',exact:true}).waitFor()
 assert.equal(await page.locator('main .form select').first().inputValue(),'rest')
 await page.getByLabel('Start',{exact:true}).fill('2024-01-01')
 await page.getByLabel('End',{exact:true}).fill('2024-07-01')
 page.once('dialog',d=>d.accept())
 await click('Review quality')
 await page.getByRole('dialog').getByText(/1 rows read/).waitFor()
 await click('Cancel')
 await click('Manage connections')
 await page.getByRole('heading',{name:'Settings',exact:true}).waitFor()
 await page.getByLabel('Response format',{exact:true}).selectOption('paginated')
 await page.getByLabel('Authentication',{exact:true}).selectOption('bearer')
 await page.getByLabel('Events endpoint',{exact:true}).fill(fixtureURL+'/events')
 await page.getByLabel('Bearer token (optional)',{exact:true}).fill(fixtureToken)
 await click('Check connection')
 await page.getByText('First page received and event schema verified.').waitFor()
 await click('Save for this session')
 await page.getByText('Connection saved for this session.').waitFor()
 await click('MCP')
 await page.getByLabel('MCP server',{exact:true}).selectOption('http')
 await page.getByLabel('MCP endpoint',{exact:true}).fill(fixtureURL+'/mcp')
 assert(await page.getByRole('button',{name:'Save for this session',exact:true}).isDisabled())
 await click('Check connection')
 await page.getByText(/Read-only tool schema verified/).waitFor()
 await click('Save for this session')
 await page.getByText('Connection saved for this session.').waitFor()
 await click('Fetch counts from active MCP')
 await page.getByText('Snapshot received.').waitFor()
 assert.deepEqual(await page.locator('dl.counts dd').allTextContents(),['2','3','5','7'])
 await shot('integrations-en')
 await click('Reset to demo')
 await page.getByText('Connection cleared for this session.').waitFor()
 assert.deepEqual(errors,[])
 console.log('Provider catalogs, multi-turn chat, language and connection settings passed in Chrome')
}finally{
 fixture.close()
 if(browser)await browser.close()
 if(service.exitCode===null){const done=once(service,'exit');service.stdin.end();await done}
 rmSync(home,{recursive:true,force:true,maxRetries:5,retryDelay:120})
}
